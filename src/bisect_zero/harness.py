from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from bisect_zero.manifest import Manifest, ManifestRow, load_manifest, primary_rows, reserve_rows
from bisect_zero.model import ArmName, Case, CaseError, load_case_file
from bisect_zero.packer import corpus_needles, manifest_leakage, pack_case, pack_manifest_row
from bisect_zero.rag_baseline import (
    RERANKER_MODEL,
    Chunk,
    FastEmbedReranker,
    LexicalReranker,
    Reranker,
    drop_leaking_chunks,
    prediction_from_ranking,
    provenance_records,
    rank_chunks,
    rank_prepared,
)
from bisect_zero.scorer import (
    Aggregate,
    Prediction,
    QuoteCourt,
    TrialScore,
    aggregate_trials,
    mcnemar_exact,
    score_sha,
    score_trial,
)
from bisect_zero.subq import SubQClient, SubQError, message_tokens, parse_prediction_text

FULL_SYSTEM = (
    "Name the commit that introduced the bug. "
    "Reply with one JSON object and no other text. "
    "The object has ranked_shas, a list of commit SHAs from best to worst, "
    "and citations, a list of objects with quote and declared_source. "
    "Copy each quote from a commit message or file in the history. "
    "declared_source is the commit SHA or the file path."
)


class LeakageError(RuntimeError):
    pass


def court_dict(court: QuoteCourt) -> dict[str, float | int]:
    return {
        "citation_count": court.citation_count,
        "declared_source_hits": court.declared_source_hits,
        "any_source_hits": court.any_source_hits,
        "null_count": court.null_count,
        "declared_source_rate": court.declared_source_rate(),
        "any_source_rate": court.any_source_rate(),
        "null_rate": court.null_rate(),
    }


def aggregate_dict(summary: Aggregate) -> dict[str, Any]:
    low, high = summary.clopper_pearson_95
    return {
        "trial_count": summary.trial_count,
        "top1_hits": summary.top1_hits,
        "top1_rate": summary.top1_rate,
        "top3_rate": summary.top3_rate,
        "mrr": summary.mrr,
        "clopper_pearson_95": {"low": low, "high": high},
        "quote_court": court_dict(summary.quote_court),
    }


def trial_dict(trial: TrialScore, run_index: int) -> dict[str, Any]:
    return {
        "run_index": run_index,
        "top1": trial.top1,
        "top3": trial.top3,
        "mrr": trial.mrr,
        "ranked_shas": list(trial.ranked_shas),
        "quote_court": court_dict(trial.quote_court),
    }


def site_document(
    full: dict[str, Any] | None,
    fair_rag: dict[str, Any] | None,
    paired: dict[str, Any] | None,
    dataset_id: str | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "dataset_id": dataset_id,
        "arms": {"full": full, "fair_rag": fair_rag},
        "paired": paired,
    }


def empty_site_document() -> dict[str, Any]:
    return site_document(None, None, None, None)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain an object")
    return payload


def _top1_by_case(summary: dict[str, Any]) -> dict[str, list[bool]]:
    cases = summary.get("cases")
    if not isinstance(cases, list):
        raise ValueError("summary cases must be a list")
    found: dict[str, list[bool]] = {}
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("summary case must be an object")
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or case_id == "":
            raise ValueError("summary case_id must be a string")
        if case_id in found:
            raise ValueError("summary case_id must be unique")
        runs = case.get("runs")
        if not isinstance(runs, list):
            raise ValueError("summary runs must be a list")
        flags: list[bool] = []
        for run in runs:
            if not isinstance(run, dict) or not isinstance(run.get("top1"), bool):
                raise ValueError("summary run top1 must be a boolean")
            flags.append(run["top1"])
        found[case_id] = flags
    return found


def write_paired(output: Path) -> dict[str, Any] | None:
    full = _read_json(output / "summary-full.json")
    fair = _read_json(output / "summary-fair_rag.json")
    if full is None or fair is None:
        return None
    full_cases = _top1_by_case(full)
    fair_cases = _top1_by_case(fair)
    if set(full_cases) != set(fair_cases):
        raise ValueError("paired summaries name different cases")
    full_flags: list[bool] = []
    fair_flags: list[bool] = []
    for case_id, left in full_cases.items():
        right = fair_cases[case_id]
        if len(left) != len(right):
            raise ValueError("paired runs differ in length")
        full_flags.extend(left)
        fair_flags.extend(right)
    result = mcnemar_exact(full_flags, fair_flags)
    payload = {
        "schema_version": 1,
        "runs": full["runs"],
        "full_top1": full_flags,
        "fair_rag_top1": fair_flags,
        "mcnemar_p": result.p_value,
        "discordant_full_only": result.discordant_full_only,
        "discordant_fair_rag_only": result.discordant_fair_rag_only,
    }
    _write_json(output / "paired.json", payload)
    return payload


def refresh_site(output: Path, dataset_id: str | None = None) -> dict[str, Any]:
    document = site_document(
        _read_json(output / "summary-full.json"),
        _read_json(output / "summary-fair_rag.json"),
        write_paired(output),
        dataset_id,
    )
    _write_json(output / "site.json", document)
    return document


def _prediction_payload(prediction: Prediction, raw_text: str | None) -> dict[str, Any]:
    return {
        "ranked_shas": list(prediction.ranked_shas),
        "citations": [
            {"quote": citation.quote, "declared_source": citation.declared_source}
            for citation in prediction.citations
        ],
        "raw_text": raw_text,
    }


def run_benchmark(
    cases: tuple[Case, ...] | list[Case],
    arm: ArmName,
    runs: int,
    output: Path,
    *,
    reranker: str = "fastembed",
    client: SubQClient | None = None,
    dataset_id: str | None = None,
) -> dict[str, Any]:
    if runs < 1:
        raise ValueError("runs must be positive")
    if arm not in ("full", "fair_rag"):
        raise ValueError("unknown arm")
    output.mkdir(parents=True, exist_ok=True)
    ranker: Reranker | None
    if arm == "fair_rag":
        if reranker == "fastembed":
            ranker = FastEmbedReranker()
            model_name = RERANKER_MODEL
        elif reranker == "lexical":
            ranker = LexicalReranker()
            model_name = "lexical"
        else:
            raise ValueError("unknown reranker")
    else:
        ranker = None
        if client is None:
            api_key = os.environ.get("SUBQ_API_KEY", "")
            if api_key == "":
                raise SubQError("SUBQ_API_KEY is not set")
            client = SubQClient(api_key=api_key)
        model_name = client.model

    case_rows: list[dict[str, Any]] = []
    all_trials: list[TrialScore] = []
    for case in cases:
        pack = pack_case(case)
        if pack.leakage_check != "PASS":
            raise LeakageError(f"{case.case_id} leakage_check {pack.leakage_check}")
        _write_text(output / "prompts" / arm / f"{case.case_id}.txt", pack.text)
        trials: list[TrialScore] = []
        for run_index in range(runs):
            prediction, raw_text, provenance, prompt_payload = _run_once(
                case,
                arm,
                pack.text,
                ranker,
                model_name,
                client,
            )
            _write_json(output / "prompts" / arm / f"run-{run_index}" / f"{case.case_id}.json", prompt_payload)
            trial = score_trial(prediction, case)
            trials.append(trial)
            _write_json(
                output / "raw" / arm / f"run-{run_index}" / f"{case.case_id}.json",
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "run_index": run_index,
                    "leakage_check": pack.leakage_check,
                    "pack_sha256": pack.sha256,
                    "pack_token_count": pack.token_count,
                    "prediction": _prediction_payload(prediction, raw_text),
                    "provenance": provenance,
                },
            )
        all_trials.extend(trials)
        case_rows.append(
            {
                "case_id": case.case_id,
                "repo": case.repo,
                "culprit_sha": case.culprit_sha,
                "boundary_sha": case.boundary_sha,
                "pack_sha256": pack.sha256,
                "pack_token_count": pack.token_count,
                "leakage_check": pack.leakage_check,
                "runs": [trial_dict(trial, index) for index, trial in enumerate(trials)],
            }
        )
    summary = {
        "schema_version": 1,
        "arm": arm,
        "runs": runs,
        "model": model_name,
        "cases": case_rows,
        "aggregate": aggregate_dict(aggregate_trials(all_trials)),
    }
    _write_json(output / f"summary-{arm}.json", summary)
    refresh_site(output, dataset_id)
    return summary


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _run_once(
    case: Case,
    arm: ArmName,
    pack_text: str,
    ranker: Reranker | None,
    model_name: str,
    client: SubQClient | None,
) -> tuple[Prediction, str | None, list[dict[str, object]] | None, dict[str, Any]]:
    if arm == "full":
        if client is None:
            raise SubQError("SUBQ_API_KEY is not set")
        messages = [
            {"role": "system", "content": FULL_SYSTEM},
            {"role": "user", "content": pack_text},
        ]
        completion = client.complete(messages, input_tokens=message_tokens(messages))
        return parse_prediction_text(completion.content), completion.content, None, {"messages": messages}
    if ranker is None:
        raise ValueError("fair_rag requires a reranker")
    query, ranked = rank_chunks(case, ranker)
    return (
        prediction_from_ranking(ranked),
        None,
        provenance_records(ranked),
        {"query": query, "reranker": model_name},
    )


def _reranker(name: str) -> tuple[Reranker, str]:
    if name == "fastembed":
        return FastEmbedReranker(), RERANKER_MODEL
    if name == "lexical":
        return LexicalReranker(), "lexical"
    raise ValueError("unknown reranker")


def _full_client(client: SubQClient | None, allow_api: bool) -> SubQClient:
    if client is not None:
        return client
    if not allow_api:
        raise SubQError("live Savant calls are disabled")
    api_key = os.environ.get("SUBQ_API_KEY", "")
    if api_key == "":
        raise SubQError("SUBQ_API_KEY is not set")
    return SubQClient(api_key=api_key)


def reserve_control(manifest: Manifest) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in reserve_rows(manifest):
        report = manifest_leakage(row, row.bare_bug_report, ())
        records.append(
            {
                "id": row.id,
                "tier": row.tier,
                "in_window_culprit_mention": row.in_window_culprit_mention,
                "leakage_check": report.status,
                "leakage_hits": list(report.hits),
                "in_primary_score": False,
            }
        )
    return records


def run_manifest(
    manifest: Manifest,
    arm: ArmName,
    runs: int,
    output: Path,
    *,
    reranker: str = "fastembed",
    allow_api: bool = False,
    client: SubQClient | None = None,
    chunks_by_id: dict[str, tuple[Chunk, ...]] | None = None,
    window_messages: dict[str, tuple[str, ...]] | None = None,
) -> dict[str, Any]:
    if runs < 1:
        raise ValueError("runs must be positive")
    if arm not in ("full", "fair_rag"):
        raise ValueError("unknown arm")
    output.mkdir(parents=True, exist_ok=True)
    rows = primary_rows(manifest)
    messages_by_id = window_messages or {}
    ranker: Reranker | None = None
    model_name = ""
    if arm == "fair_rag":
        ranker, model_name = _reranker(reranker)
    else:
        client = _full_client(client, allow_api)
        model_name = client.model
    scored = chunks_by_id is not None or arm == "full"
    case_rows: list[dict[str, Any]] = []
    all_trials: list[TrialScore] = []
    for row in rows:
        supplied = messages_by_id.get(row.id, ())
        pack = pack_manifest_row(row, supplied)
        if pack.leakage_check != "PASS":
            raise LeakageError(f"{row.id} leakage_check {pack.leakage_check}")
        if pack.text != row.bare_bug_report:
            raise LeakageError(f"{row.id} model text is not the bare bug report")
        _write_text(output / "prompts" / arm / f"{row.id}.txt", pack.text)
        trials: list[TrialScore] = []
        if scored:
            for run_index in range(runs):
                prediction, raw_text, provenance, prompt_payload = _run_manifest_once(
                    row,
                    arm,
                    pack.text,
                    ranker,
                    model_name,
                    client,
                    () if chunks_by_id is None else chunks_by_id.get(row.id, ()),
                )
                _write_json(output / "prompts" / arm / f"run-{run_index}" / f"{row.id}.json", prompt_payload)
                sources = {"bare_bug_report": row.bare_bug_report}
                if provenance is not None:
                    for record in provenance:
                        source = record.get("declared_source")
                        text = record.get("text")
                        if isinstance(source, str) and isinstance(text, str):
                            current = sources.get(source)
                            sources[source] = text if current is None else f"{current}\n\x00\n{text}"
                trial = score_sha(prediction, row.bug_introducing_sha, sources)
                trials.append(trial)
                _write_json(
                    output / "raw" / arm / f"run-{run_index}" / f"{row.id}.json",
                    {
                        "case_id": row.id,
                        "arm": arm,
                        "run_index": run_index,
                        "leakage_check": pack.leakage_check,
                        "pack_sha256": pack.sha256,
                        "pack_token_count": pack.token_count,
                        "prediction": _prediction_payload(prediction, raw_text),
                        "provenance": provenance,
                    },
                )
            all_trials.extend(trials)
        case_rows.append(
            {
                "case_id": row.id,
                "repo": row.repo,
                "culprit_sha": row.bug_introducing_sha,
                "boundary_sha": row.pre_report_head_sha,
                "fix_sha": row.fix_sha,
                "pack_sha256": pack.sha256,
                "pack_token_count": pack.token_count,
                "leakage_check": pack.leakage_check,
                "model_text": "bare_bug_report",
                "runs": [trial_dict(trial, index) for index, trial in enumerate(trials)],
            }
        )
    excluded = reserve_control(manifest)
    _write_json(output / "reserve.json", {"schema_version": 1, "rows": excluded})
    summary: dict[str, Any] = {
        "schema_version": 1,
        "arm": arm,
        "runs": runs,
        "model": model_name,
        "dataset_id": manifest.dataset_id,
        "dataset_sha256": manifest.sha256,
        "primary_count": len(rows),
        "scored": scored and bool(all_trials),
        "cases": case_rows,
        "aggregate": aggregate_dict(aggregate_trials(all_trials)) if all_trials else None,
    }
    _write_json(output / f"summary-{arm}.json", summary)
    refresh_site(output, manifest.dataset_id)
    return summary


def _run_manifest_once(
    row: ManifestRow,
    arm: ArmName,
    pack_text: str,
    ranker: Reranker | None,
    model_name: str,
    client: SubQClient | None,
    chunks: tuple[Chunk, ...],
) -> tuple[Prediction, str | None, list[dict[str, object]] | None, dict[str, Any]]:
    if arm == "full":
        if client is None:
            raise SubQError("live Savant calls are disabled")
        messages = [
            {"role": "system", "content": FULL_SYSTEM},
            {"role": "user", "content": pack_text},
        ]
        completion = client.complete(messages, input_tokens=message_tokens(messages))
        return parse_prediction_text(completion.content), completion.content, None, {"messages": messages}
    if ranker is None:
        raise ValueError("fair_rag requires a reranker")
    kept = drop_leaking_chunks(chunks, corpus_needles(row), blocked_shas=(row.fix_sha,))
    ranked = rank_prepared(pack_text, kept, ranker)
    return (
        prediction_from_ranking(ranked),
        None,
        provenance_records(ranked),
        {"query": pack_text, "reranker": model_name},
    )


def _is_manifest(path: Path) -> bool:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return isinstance(payload, dict) and isinstance(payload.get("bugs"), list) and isinstance(payload.get("dataset"), str)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bisect-zero")
    parser.add_argument("--arm", required=True, choices=["full", "fair_rag"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--reranker", choices=["lexical", "fastembed"], default="fastembed")
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args(argv)
    try:
        if _is_manifest(args.cases):
            if args.arm == "full" and args.allow_api:
                raise SubQError("the full arm needs the history window; use scripts/run_live.py --live")
            run_manifest(
                load_manifest(args.cases),
                args.arm,
                args.runs,
                args.output,
                reranker=args.reranker,
                allow_api=args.allow_api,
            )
        else:
            if args.arm == "full" and not args.allow_api:
                raise SubQError("live Savant calls are disabled")
            case_file = load_case_file(args.cases)
            run_benchmark(case_file.cases, args.arm, args.runs, args.output, reranker=args.reranker)
    except LeakageError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (SubQError, CaseError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0
