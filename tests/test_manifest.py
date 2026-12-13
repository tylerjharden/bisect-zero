from __future__ import annotations

from pathlib import Path

import pytest

from bisect_zero.harness import LeakageError, main, run_manifest, write_paired
from bisect_zero.manifest import load_manifest, primary_rows, reserve_rows
from bisect_zero.model import load_case_file
from bisect_zero.packer import corpus_needles, manifest_leakage, pack_manifest_row
from bisect_zero.rag_baseline import Chunk, LexicalReranker, drop_leaking_chunks, rank_prepared
from bisect_zero.scorer import Citation, Prediction, aggregate_trials, mcnemar_exact, score_sha

ROOT = Path(__file__).parents[1]
MANIFEST_PATH = ROOT / "benchmark" / "datasets" / "bisectzero-dataset.json"
PRIMARY_IDS = (
    "BZ-01",
    "BZ-02",
    "BZ-03",
    "BZ-04",
    "BZ-05",
    "BZ-07",
    "BZ-08",
    "BZ-09",
    "BZ-10",
    "BZ-12",
    "BZ-13",
    "BZ-14",
)


def test_primary_set_has_twelve_rows_and_holds_bz06_in_reserve() -> None:
    manifest = load_manifest(MANIFEST_PATH)
    primary = primary_rows(manifest)
    reserve = reserve_rows(manifest)
    assert tuple(row.id for row in primary) == PRIMARY_IDS
    assert tuple(row.id for row in reserve) == ("BZ-06",)
    assert reserve[0].tier == "reserve"
    assert reserve[0].in_window_culprit_mention == 1
    assert reserve[0].bug_introducing_sha.startswith("46478fad")


def test_primary_packs_are_the_bare_report_and_pass_leakage() -> None:
    manifest = load_manifest(MANIFEST_PATH)
    for row in primary_rows(manifest):
        pack = pack_manifest_row(row)
        assert pack.leakage_check == "PASS"
        assert pack.text == row.bare_bug_report
        assert row.issue_url not in pack.text
        assert row.fix_sha not in pack.text
        assert row.bug_introducing_sha not in pack.text
        assert row.regression_test_cmd not in pack.text
        assert row.fix_pr_url not in pack.text


def test_bz06_control_fails_when_a_window_message_names_the_culprit() -> None:
    row = reserve_rows(load_manifest(MANIFEST_PATH))[0]
    report = manifest_leakage(row, row.bare_bug_report, ("closes pytest #14533\n46478fad\n",))
    assert report.status == "FAIL"
    assert "in_window_culprit_mention" in report.hits
    assert "46478fa" in report.hits


def test_window_message_that_names_the_fix_sha_fails_a_primary_row() -> None:
    row = primary_rows(load_manifest(MANIFEST_PATH))[0]
    report = manifest_leakage(row, row.bare_bug_report, (f"fixed by {row.fix_sha}",))
    assert report.status == "FAIL"
    assert row.fix_sha in report.hits


def test_raw_issue_url_and_regression_command_fail_the_model_text() -> None:
    row = primary_rows(load_manifest(MANIFEST_PATH))[0]
    for extra in (row.issue_url, row.fix_pr_url, row.regression_test_cmd):
        report = manifest_leakage(row, row.bare_bug_report + "\n" + extra, ())
        assert report.status == "FAIL"
        assert extra in report.hits


def test_oracle_requires_the_full_culprit_sha() -> None:
    manifest = load_manifest(MANIFEST_PATH)
    hits = []
    for row in primary_rows(manifest):
        exact = score_sha(Prediction((row.bug_introducing_sha,), ()), row.bug_introducing_sha, {})
        prefix = score_sha(Prediction((row.bug_introducing_sha[:12],), ()), row.bug_introducing_sha, {})
        fix = score_sha(Prediction((row.fix_sha,), ()), row.bug_introducing_sha, {})
        third = score_sha(
            Prediction(("a" * 40, "b" * 40, row.bug_introducing_sha), ()),
            row.bug_introducing_sha,
            {},
        )
        assert exact.top1 and exact.top3 and exact.mrr == 1.0
        assert not prefix.top1 and not prefix.top3
        assert not fix.top1
        assert third.top3 and not third.top1 and third.mrr == pytest.approx(1 / 3)
        quote = row.bare_bug_report[:24]
        quoted = score_sha(
            Prediction((row.bug_introducing_sha,), (Citation(quote, "bare_bug_report"),)),
            row.bug_introducing_sha,
            {"bare_bug_report": row.bare_bug_report},
        )
        assert quoted.quote_court.declared_source_hits == 1
        hits.append(exact)
    summary = aggregate_trials(hits)
    assert summary.trial_count == 12
    assert summary.top1_hits == 12
    assert summary.top1_rate == 1.0
    assert summary.clopper_pearson_95[1] == 1.0
    assert summary.clopper_pearson_95[0] == pytest.approx(0.025 ** (1 / 12))
    paired = mcnemar_exact([True] * 12, [False] * 12)
    assert paired.discordant_full_only == 12
    assert paired.discordant_fair_rag_only == 0
    assert paired.p_value == pytest.approx(2 * (0.5**12))


def test_fair_ranker_keeps_the_culprit_log_and_drops_the_fix_commit() -> None:
    row = primary_rows(load_manifest(MANIFEST_PATH))[0]
    other = "1" * 40
    leaking = Chunk("commit:fix", "commit", row.fix_sha, row.fix_sha, f"revert {row.fix_sha}")
    quiet_fix = Chunk("commit:fix-quiet", "commit", row.fix_sha, row.fix_sha, "rename a local helper")
    culprit = Chunk(
        "commit:culprit",
        "commit",
        row.bug_introducing_sha,
        row.bug_introducing_sha,
        "rewrite initial conftest discovery",
    )
    git_log = Chunk(
        "commit:git-log",
        "commit",
        row.bug_introducing_sha,
        row.bug_introducing_sha,
        f"commit {row.bug_introducing_sha}\n\nrewrite initial conftest discovery",
    )
    decoy = Chunk("commit:other", "commit", other, other, "changelog note")
    kept = drop_leaking_chunks(
        (leaking, quiet_fix, culprit, git_log, decoy),
        corpus_needles(row),
        blocked_shas=(row.fix_sha,),
    )
    assert [chunk.chunk_id for chunk in kept] == ["commit:culprit", "commit:git-log", "commit:other"]
    ranked = rank_prepared(row.bare_bug_report, kept, LexicalReranker())
    assert ranked[0].chunk.source_sha == row.bug_introducing_sha


def test_scheme_less_fix_reference_fails_and_the_bare_report_still_passes() -> None:
    row = primary_rows(load_manifest(MANIFEST_PATH))[0]
    leaked = manifest_leakage(row, row.bare_bug_report + "\n" + row.fix_pr_url.removeprefix("https://"), ())
    assert leaked.status == "FAIL"
    assert pack_manifest_row(row).leakage_check == "PASS"


def test_manifest_cli_prepares_twelve_prompts_and_does_not_score_without_a_corpus(tmp_path: Path) -> None:
    code = main(
        [
            "--arm",
            "fair_rag",
            "--reranker",
            "lexical",
            "--runs",
            "3",
            "--cases",
            str(MANIFEST_PATH),
            "--output",
            str(tmp_path),
        ]
    )
    assert code == 0
    summary_path = tmp_path / "summary-fair_rag.json"
    import json

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["primary_count"] == 12
    assert summary["scored"] is False
    assert summary["aggregate"] is None
    assert [case["case_id"] for case in summary["cases"]] == list(PRIMARY_IDS)
    assert all(case["leakage_check"] == "PASS" for case in summary["cases"])
    manifest = load_manifest(MANIFEST_PATH)
    for row in primary_rows(manifest):
        text = (tmp_path / "prompts" / "fair_rag" / f"{row.id}.txt").read_text(encoding="utf-8")
        assert text == row.bare_bug_report
    reserve = json.loads((tmp_path / "reserve.json").read_text(encoding="utf-8"))
    assert reserve["rows"][0]["id"] == "BZ-06"
    assert reserve["rows"][0]["leakage_check"] == "FAIL"
    assert reserve["rows"][0]["in_primary_score"] is False


def test_paired_summary_matches_cases_by_id(tmp_path: Path) -> None:
    import json

    full = {
        "runs": 1,
        "cases": [
            {"case_id": "BZ-02", "runs": [{"top1": True}]},
            {"case_id": "BZ-01", "runs": [{"top1": False}]},
        ],
    }
    fair = {
        "runs": 1,
        "cases": [
            {"case_id": "BZ-01", "runs": [{"top1": False}]},
            {"case_id": "BZ-02", "runs": [{"top1": True}]},
        ],
    }
    (tmp_path / "summary-full.json").write_text(json.dumps(full), encoding="utf-8")
    (tmp_path / "summary-fair_rag.json").write_text(json.dumps(fair), encoding="utf-8")
    paired = write_paired(tmp_path)
    assert paired is not None
    assert paired["discordant_full_only"] == 0
    assert paired["discordant_fair_rag_only"] == 0
    assert paired["mcnemar_p"] == 1.0


def test_shared_path_keeps_every_chunk_quote(tmp_path: Path) -> None:
    row = primary_rows(load_manifest(MANIFEST_PATH))[0]
    path = "src/app.py"
    first = Chunk("file:1", "file", row.bug_introducing_sha, path, "alpha token uniquequote")
    second = Chunk("file:2", "file", "1" * 40, path, "beta token otherquote")
    summary = run_manifest(
        load_manifest(MANIFEST_PATH),
        "fair_rag",
        1,
        tmp_path,
        reranker="lexical",
        chunks_by_id={row.id: (first, second)},
    )
    court = summary["cases"][0]["runs"][0]["quote_court"]
    assert court["declared_source_hits"] == 2
    assert court["any_source_hits"] == 2


def test_poisoned_window_aborts_before_a_primary_score(tmp_path: Path) -> None:
    manifest = load_manifest(MANIFEST_PATH)
    row = primary_rows(manifest)[0]
    with pytest.raises(LeakageError):
        run_manifest(
            manifest,
            "fair_rag",
            1,
            tmp_path,
            reranker="lexical",
            window_messages={row.id: (row.bug_introducing_sha,)},
        )


def test_fixture_fair_rag_still_scores_the_culprit(tmp_path: Path) -> None:
    from bisect_zero.harness import run_benchmark

    cases = load_case_file(ROOT / "tests" / "fixtures" / "parser_offset.json").cases
    summary = run_benchmark(cases, "fair_rag", 3, tmp_path, reranker="lexical")
    assert summary["aggregate"]["top1_hits"] == 3
    prompt = (tmp_path / "prompts" / "fair_rag" / "parser-offset.txt").read_text(encoding="utf-8")
    assert cases[0].boundary_sha not in prompt


def test_full_arm_cli_does_not_call_the_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("live API was called")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    code = main(
        [
            "--arm",
            "full",
            "--runs",
            "1",
            "--cases",
            str(MANIFEST_PATH),
            "--output",
            str(tmp_path),
        ]
    )
    assert code == 2
    assert not (tmp_path / "summary-full.json").exists()
