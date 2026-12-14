"""Live n=3 run: full arm (Savant over the whole window) against the fair arm (retrieval over the same window).

    python scripts/run_live.py --windows benchmark/windows --out benchmark/results            # prepare + fair arm only
    SUBQ_API_KEY=... python scripts/run_live.py --windows benchmark/windows --out benchmark/results --live

Without --live no request is made. The run is resumable: finished calls in state.json are never repeated.
If a shared in-flight ledger module (savant_ledger.reserve) is importable, every call goes through it.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import gc
import hashlib
import json
import os
import random
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import tiktoken

from bisect_zero.harness import aggregate_dict, court_dict, trial_dict
from bisect_zero.live import build_messages, call_stats, check_input, predict, score, wilson_dict
from bisect_zero.manifest import ManifestRow, load_manifest, primary_rows
from bisect_zero.packer import corpus_needles
from bisect_zero.rag_baseline import (
    RERANKER_MODEL,
    FastEmbedReranker,
    LexicalReranker,
    drop_leaking_chunks,
    prediction_from_ranking,
    rank_prepared,
)
from bisect_zero.scorer import Prediction, aggregate_trials, mcnemar_exact
from bisect_zero.subq import MODEL, RateLimitError, SubQClient, SubQError
from bisect_zero.windows import Window, load_window, window_chunks

TOKEN_MARGIN = 1.08  # Savant counted about 1.06x cl100k on these windows; keep headroom for the ledger
DEFAULT_CUTOFF = "2026-12-14T02:30:00-05:00"
DEADLINE_S = 3600.0
RUNS = 3


class Cutoff(Exception):
    pass


class Busy(Exception):
    """The shared ledger has no room for this call right now."""


class TeeResponse:
    """Wraps a streaming response and keeps the usage event the server sends last."""

    def __init__(self, response: Any, sink: dict[str, Any]) -> None:
        self._response = response
        self._sink = sink

    def readline(self, *args: Any) -> Any:
        line = self._response.readline(*args)
        text = line.decode("utf-8", "replace") if isinstance(line, bytes) else line
        if text.startswith("data:") and '"usage"' in text:
            try:
                event = json.loads(text[5:].strip())
            except json.JSONDecodeError:
                event = {}
            if event.get("usage"):
                self._sink["usage"] = event["usage"]
                self._sink["model"] = event.get("model")
        return line

    def __getattr__(self, name: str) -> Any:
        return getattr(self._response, name)


def make_opener(sink: dict[str, Any]):
    def opener(request: urllib.request.Request, timeout: float | None = None) -> Any:
        body = json.loads(request.data)
        body["stream_options"] = {"include_usage": True}
        request.data = json.dumps(body).encode("utf-8")
        sink["calls"] = sink.get("calls", 0) + 1
        return TeeResponse(urllib.request.urlopen(request, timeout=timeout), sink)

    return opener


def load_ledger(exclusive: bool = False):
    """Return a reserve(tokens, log) context. With exclusive=True a call starts only when nothing else is in flight."""
    try:
        import savant_ledger  # type: ignore[import-not-found]
    except ImportError:
        return lambda tokens, log=None: contextlib.nullcontext()
    if not exclusive:
        return savant_ledger.reserve

    def reserve(tokens, log=None):
        savant_ledger.LIMIT = min(int(os.environ.get("SAVANT_LEDGER_LIMIT", "4600000")), tokens)
        return savant_ledger.reserve(tokens, log=log)

    return reserve


class Run:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.out: Path = args.out
        self.out.mkdir(parents=True, exist_ok=True)
        self.state_path = self.out / "state.json"
        self.state: dict[str, Any] = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"calls": {}, "fair": {}}
        self.cutoff = dt.datetime.fromisoformat(args.cutoff)
        manifest = load_manifest(args.cases)
        self.rows: list[ManifestRow] = [r for r in primary_rows(manifest) if not args.only or r.id in args.only]
        self.manifest_sha = manifest.sha256
        self.dataset_id = manifest.dataset_id
        self._slot: tuple[str, Window] | None = None
        self.encoder = tiktoken.get_encoding("cl100k_base")

    def window(self, row: ManifestRow) -> Window:
        """One window in memory at a time: the box is shared and small."""
        if self._slot is None or self._slot[0] != row.id:
            self._slot = None
            gc.collect()
            self._slot = (row.id, load_window(self.args.windows / f"{row.id}.json.gz"))
        return self._slot[1]

    def messages(self, row: ManifestRow) -> list[dict[str, str]]:
        return build_messages(row, self.window(row))

    def log(self, text: str) -> None:
        line = time.strftime("%m-%d %H:%M:%S ") + text
        with (self.out / "run.log").open("a") as handle:
            handle.write(line + "\n")
        print(line, flush=True)

    def save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1, sort_keys=True))
        tmp.replace(self.state_path)

    def count(self, messages: list[dict[str, str]]) -> int:
        return sum(len(self.encoder.encode(m["content"], disallowed_special=())) for m in messages)

    def prepare(self) -> dict[str, dict[str, Any]]:
        info: dict[str, dict[str, Any]] = {}
        digests: set[str] = set()
        for row in self.rows:
            messages = self.messages(row)
            problems = check_input(row, self.window(row), messages)
            if problems:
                raise SystemExit(f"{row.id} input check failed: {problems}")
            tokens = self.count(messages)
            digest = hashlib.sha256("\n".join(m["content"] for m in messages).encode("utf-8")).hexdigest()
            del messages
            digests.add(digest)
            info[row.id] = {"cl100k_tokens": tokens, "est_input_tokens": int(tokens * TOKEN_MARGIN) + 200, "prompt_sha256": digest}
            self.log(f"prompt {row.id} cl100k={tokens} est={info[row.id]['est_input_tokens']} sha={digest[:12]}")
        if len(digests) != len(self.rows):
            raise SystemExit("prompts are not all distinct")
        return info

    # ---- fair arm -------------------------------------------------------------------
    def ranker(self):
        if self.args.reranker == "lexical":
            return LexicalReranker(), "lexical"
        return FastEmbedReranker(), RERANKER_MODEL

    def run_fair(self) -> None:
        ranker, name = self.ranker()
        for row in self.rows:
            window = self.window(row)
            chunks = drop_leaking_chunks(window_chunks(window), corpus_needles(row), blocked_shas=(row.fix_sha,))
            outputs: list[list[str]] = []
            for run_index in range(RUNS):
                key = f"{row.id}|{run_index}"
                if key in self.state["fair"]:
                    outputs.append(self.state["fair"][key]["ranked_shas"])
                    continue
                started = time.time()
                ranked = rank_prepared(row.bare_bug_report, chunks, ranker)
                prediction = prediction_from_ranking(ranked)
                elapsed = round(time.time() - started, 2)
                top = [
                    {"rank": item.rank, "sha": item.chunk.source_sha, "bm25": round(item.bm25, 3), "rerank": item.rerank, "text": item.chunk.text[:300]}
                    for item in ranked[:20]
                ]
                shas = list(prediction.ranked_shas)
                self.state["fair"][key] = {
                    "ranked_shas": shas[:50],
                    "culprit_rank": (shas.index(row.bug_introducing_sha) + 1) if row.bug_introducing_sha in shas else None,
                    "latency_s": elapsed,
                    "reranker": name,
                    "candidates": len(chunks),
                    "top20": top,
                }
                outputs.append(self.state["fair"][key]["ranked_shas"])
                self.save()
            if any(o != outputs[0] for o in outputs):
                raise SystemExit(f"{row.id}: fair arm is not deterministic across runs")
            self.log(f"fair {row.id} culprit_rank={self.state['fair'][f'{row.id}|0']['culprit_rank']} of {len(chunks)}")

    # ---- full arm -------------------------------------------------------------------
    def past_cutoff(self) -> bool:
        return dt.datetime.now(dt.timezone.utc) >= self.cutoff

    def call_full(self, row: ManifestRow, run_index: int, est: int, nowait: bool = False) -> bool:
        key = f"{row.id}|{run_index}"
        done = self.state["calls"].get(key)
        if done and done.get("ok"):
            return True
        api_key = os.environ.get("SUBQ_API_KEY", "")
        if not api_key:
            raise SubQError("SUBQ_API_KEY is not set")
        reserve = load_ledger(self.args.exclusive)
        lock = open(self.out / ".fullctx.lock", "w")
        errors: list[str] = list((done or {}).get("errors", []))
        for attempt in range(len(errors), 3):
            if self.past_cutoff():
                raise Cutoff()
            sink: dict[str, Any] = {}
            client = SubQClient(api_key=api_key, model=self.args.model, deadline_s=DEADLINE_S, opener=make_opener(sink), max_attempts=1)
            fcntl.flock(lock, fcntl.LOCK_EX)
            waited = time.time()
            try:
                last_log = [0.0]

                def busy(message: str) -> None:
                    if self.past_cutoff():
                        raise Cutoff()
                    if nowait:
                        raise Busy()
                    if time.time() - last_log[0] > 120:
                        last_log[0] = time.time()
                        self.log(message)

                with reserve(est, log=busy):
                    waited = round(time.time() - waited, 1)
                    self.log(f"call {key} est={est} attempt={attempt + 1}")
                    started = time.time()
                    completion = client.complete(self.messages(row), input_tokens=est)
                    latency = round(time.time() - started, 2)
                prediction, raw_ranked, notes = predict(completion.content, self.window(row))
                trial = score(prediction, row, self.window(row))
                record = {
                    "ok": True,
                    "attempts": attempt + 1,
                    "latency_s": latency,
                    "usage": sink.get("usage"),
                    "model_reported": sink.get("model"),
                    "est_input_tokens": est,
                    "raw_text": completion.content,
                    "reasoning_chars": len(completion.reasoning),
                    "raw_ranked": raw_ranked,
                    "ranked_shas": list(prediction.ranked_shas),
                    "normalisation": notes,
                    "empty": len(prediction.ranked_shas) == 0,
                    "top1": trial.top1,
                    "top3": trial.top3,
                    "mrr": trial.mrr,
                    "quote_court": court_dict(trial.quote_court),
                    "errors_before": errors,
                    "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                }
                self.state["calls"][key] = record
                self.save()
                raw_dir = self.out / "answers" / "full" / f"run-{run_index}"
                raw_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / f"{row.id}.json").write_text(json.dumps(record, indent=2) + "\n")
                self.log(f"done {key} lat={latency}s usage={sink.get('usage')} top1={trial.top1} ranked={[s[:8] for s in prediction.ranked_shas[:3]]}")
                return True
            except Cutoff:
                raise
            except Busy:
                return False
            except RateLimitError:
                errors.append("RateLimitError: HTTP 429")
                self.state["calls"][key] = {"ok": False, "errors": errors}
                self.save()
                self.log(f"HALT HTTP 429 on {key}; no retry on 429")
                raise SystemExit(4)
            except Exception as exc:  # noqa: BLE001 - every failure kind is recorded
                kind = type(exc).__name__ + ":" + str(exc)[:120]
                self.log(f"FAIL {key} attempt={attempt + 1} {kind}")
                repeated = bool(errors) and errors[-1] == kind
                errors.append(kind)
                self.state["calls"][key] = {"ok": False, "errors": errors}
                self.save()
                if repeated:
                    self.log(f"HALT same error twice {key}")
                    raise SystemExit(2)
                time.sleep(random.uniform(20, 40))
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        self.log(f"HALT three failures {key}")
        raise SystemExit(3)

    def run_full(self, info: dict[str, dict[str, Any]]) -> None:
        """One call at a time. Within the lowest unfinished run, take the largest call the ledger has room for.

        The account cap is shared with other runners, so a 3M-token request can wait a long time for a gap;
        smaller requests go ahead meanwhile instead of idling.
        """
        last_note = 0.0
        while True:
            pending = [
                (run_index, row)
                for run_index in range(RUNS)
                for row in self.rows
                if not (self.state["calls"].get(f"{row.id}|{run_index}") or {}).get("ok")
            ]
            if not pending:
                return
            lowest = min(run_index for run_index, _ in pending)
            batch = sorted((p for p in pending if p[0] == lowest), key=lambda p: -info[p[1].id]["est_input_tokens"])
            try:
                progressed = False
                for run_index, row in batch:
                    if self.call_full(row, run_index, info[row.id]["est_input_tokens"], nowait=True):
                        progressed = True
                        break
            except Cutoff:
                self.log("CUTOFF reached; stopping with completed runs only")
                return
            if not progressed:
                if time.time() - last_note > 300:
                    last_note = time.time()
                    self.log(f"ledger full for all {len(batch)} pending run-{lowest} calls; polling")
                time.sleep(1)

    # ---- summaries ------------------------------------------------------------------
    def finalize(self, info: dict[str, dict[str, Any]]) -> dict[str, Any]:
        arms: dict[str, Any] = {}
        flags: dict[str, dict[str, bool]] = {"full": {}, "fair_rag": {}}
        per_case: list[dict[str, Any]] = []
        trials: dict[str, list] = {"full": [], "fair_rag": []}
        case_rows: dict[str, list] = {"full": [], "fair_rag": []}
        for row in self.rows:
            window = self.window(row)
            entry: dict[str, Any] = {
                "id": row.id,
                "repo": row.repo,
                "culprit_sha": row.bug_introducing_sha,
                "window_commits": len(window.commits),
                "input_tokens_cl100k": info[row.id]["cl100k_tokens"],
                "fair_culprit_rank": (self.state["fair"].get(f"{row.id}|0") or {}).get("culprit_rank"),
            }
            for arm in ("full", "fair_rag"):
                runs = []
                for run_index in range(self.args.score_runs):
                    key = f"{row.id}|{run_index}"
                    record = self.state["calls"].get(key) if arm == "full" else self.state["fair"].get(key)
                    if not record or (arm == "full" and not record.get("ok")):
                        continue
                    trial = score(Prediction(tuple(record["ranked_shas"]), ()), row, window)
                    runs.append(trial_dict(trial, run_index))
                    trials[arm].append(trial)
                    flags[arm][key] = trial.top1
                case_rows[arm].append(
                    {
                        "case_id": row.id,
                        "repo": row.repo,
                        "culprit_sha": row.bug_introducing_sha,
                        "boundary_sha": row.pre_report_head_sha,
                        "fix_sha": row.fix_sha,
                        "model_text": "bare_bug_report + history window",
                        "runs": runs,
                    }
                )
                entry[arm] = {"top1_hits": sum(1 for r in runs if r["top1"]), "top3_hits": sum(1 for r in runs if r["top3"]), "runs": len(runs)}
            per_case.append(entry)
        keys = sorted(set(flags["full"]) & set(flags["fair_rag"]))
        paired = None
        if keys:
            result = mcnemar_exact([flags["full"][k] for k in keys], [flags["fair_rag"][k] for k in keys])
            paired = {
                "schema_version": 1,
                "pairs": len(keys),
                "mcnemar_p": result.p_value,
                "discordant_full_only": result.discordant_full_only,
                "discordant_fair_rag_only": result.discordant_fair_rag_only,
            }
        full_records = [r for r in self.state["calls"].values() if r.get("ok")]
        fair_records = list(self.state["fair"].values())
        for arm in ("full", "fair_rag"):
            if not trials[arm]:
                arms[arm] = None
                continue
            aggregate = aggregate_dict(aggregate_trials(trials[arm]))
            aggregate["wilson_95"] = wilson_dict(aggregate["top1_hits"], aggregate["trial_count"])
            aggregate["cases_with_any_hit"] = sum(1 for c in per_case if c[arm]["top1_hits"] > 0)
            arms[arm] = {
                "schema_version": 1,
                "arm": arm,
                "runs": self.args.score_runs,
                "model": self.args.model if arm == "full" else RERANKER_MODEL,
                "dataset_id": self.dataset_id,
                "dataset_sha256": self.manifest_sha,
                "primary_count": len(self.rows),
                "scored": True,
                "cases": case_rows[arm],
                "aggregate": aggregate,
                "metrics": call_stats(full_records if arm == "full" else fair_records),
            }
            (self.out / f"summary-{arm}.json").write_text(json.dumps(arms[arm], indent=2) + "\n")
        if paired:
            (self.out / "paired.json").write_text(json.dumps(paired, indent=2) + "\n")
        metrics = {
            "schema_version": 1,
            "model_requested": self.args.model,
            "models_reported": sorted({r.get("model_reported") or "" for r in full_records}),
            "calls": {
                k: {f: v.get(f) for f in ("attempts", "latency_s", "usage", "est_input_tokens", "empty", "top1", "errors_before", "finished_at")}
                for k, v in sorted(self.state["calls"].items())
                if v.get("ok")
            },
            "failed_calls": {k: v for k, v in self.state["calls"].items() if not v.get("ok")},
            "full": call_stats(full_records),
            "fair_rag": call_stats(fair_records),
        }
        (self.out / "run-metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        answers = {
            k: {"case_id": k.split("|")[0], "run": int(k.split("|")[1]), "ranked_shas": v["ranked_shas"][:5], "raw_ranked": v["raw_ranked"], "top1": v["top1"], "normalisation": v["normalisation"]}
            for k, v in sorted(self.state["calls"].items())
            if v.get("ok")
        }
        (self.out / "answers.json").write_text(json.dumps(answers, indent=2) + "\n")
        fair_dir = self.out / "fair"
        fair_dir.mkdir(exist_ok=True)
        for row in self.rows:
            record = self.state["fair"].get(f"{row.id}|0")
            if record:
                (fair_dir / f"{row.id}.json").write_text(json.dumps(record, indent=2) + "\n")
        site = {
            "schema_version": 1,
            "dataset_id": self.dataset_id,
            "source": "live",
            "arms": {"full": arms["full"], "fair_rag": arms["fair_rag"]},
            "paired": paired,
            "per_case": per_case,
            "completed_full_calls": len(full_records),
            "scored_runs": self.args.score_runs,
            "failed_calls": {k: v.get("errors") for k, v in self.state["calls"].items() if not v.get("ok")},
            "planned_full_calls": len(self.rows) * RUNS,
            "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        (self.out / "site.json").write_text(json.dumps(site, indent=2) + "\n")
        return site


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path("benchmark/datasets/bisectzero-dataset.json"))
    parser.add_argument("--windows", type=Path, default=Path("benchmark/windows"))
    parser.add_argument("--out", type=Path, default=Path("benchmark/results"))
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--reranker", choices=["fastembed", "lexical"], default="fastembed")
    parser.add_argument("--cutoff", default=DEFAULT_CUTOFF)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--live", action="store_true", help="make Savant calls; without it nothing is sent")
    parser.add_argument("--exclusive", action="store_true", help="start a call only when the shared ledger shows nothing else in flight")
    parser.add_argument("--score-runs", type=int, default=RUNS, help="score only runs below this index (balanced partial runs)")
    args = parser.parse_args()
    run = Run(args)
    info = run.prepare()
    run.run_fair()
    if args.live:
        run.run_full(info)
    site = run.finalize(info)
    run.log(f"finalized: full calls {site['completed_full_calls']}/{site['planned_full_calls']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
