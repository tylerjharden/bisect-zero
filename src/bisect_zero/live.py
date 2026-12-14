"""Live run: prompt build, SHA normalisation, per-call metrics, summaries.

The full arm sends the bare bug report plus the git-log-p history window for the row. The fair arm ranks the same
commits with BM25 and a cross-encoder over the same window; it makes no model call and is deterministic.
"""
from __future__ import annotations

import json
import re
import statistics
from collections.abc import Sequence
from typing import Any

from bisect_zero.manifest import ManifestRow
from bisect_zero.packer import manifest_leakage
from bisect_zero.scorer import Prediction, TrialScore, score_sha
from bisect_zero.subq import parse_prediction_text
from bisect_zero.windows import Window, normalize_ranked, wilson_interval

LIVE_SYSTEM = (
    "Name the commit that introduced the bug in the report. "
    "The history is the repository's commits before the report, oldest first, each shown as git log -p prints it. "
    "Reply with one JSON object and no other text. "
    "The object has ranked_shas, a list of up to 5 commit SHAs from best to worst, "
    "each written as the full 40-character SHA exactly as printed after 'commit ' in the history, "
    "and citations, a list of objects with quote and declared_source. "
    "Copy each quote exactly from a commit message or diff in the history. "
    "declared_source is the SHA of the commit the quote comes from."
)


def build_messages(row: ManifestRow, window: Window) -> list[dict[str, str]]:
    user = f"Bug report:\n{row.bare_bug_report}\n\nHistory:\n{window.render()}"
    return [{"role": "system", "content": LIVE_SYSTEM}, {"role": "user", "content": user}]


def check_input(row: ManifestRow, window: Window, messages: Sequence[dict[str, str]]) -> list[str]:
    """Leak checks on the exact text sent to the model."""
    text = messages[1]["content"].lower()
    system = messages[0]["content"].lower()
    problems: list[str] = []
    report = manifest_leakage(row, row.bare_bug_report, ())
    if report.status != "PASS":
        problems.append(f"report leaks {report.hits}")
    for needle in (row.fix_sha, row.fix_sha[:12], row.fix_sha[:7], row.issue_url, row.fix_pr_url, row.regression_test_cmd):
        if needle.lower() in text or needle.lower() in system:
            problems.append(f"input contains {needle[:12]}")
    if row.fix_sha in window.shas():
        problems.append("fix commit inside the window")
    if row.bug_introducing_sha not in window.shas():
        problems.append("culprit missing from the window")
    return problems


def predict(content: str, window: Window) -> tuple[Prediction, list[str], list[str]]:
    raw = parse_prediction_text(content)
    full, notes = normalize_ranked(raw.ranked_shas, set(window.shas()))
    return Prediction(tuple(full), raw.citations), list(raw.ranked_shas), notes


def window_sources(window: Window) -> dict[str, str]:
    return {commit.sha: commit.message + ("\n" + commit.diff if commit.diff else "") for commit in window.commits}


def score(prediction: Prediction, row: ManifestRow, window: Window) -> TrialScore:
    return score_sha(prediction, row.bug_introducing_sha, window_sources(window))


def call_stats(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    latencies = [r["latency_s"] for r in records if r.get("latency_s") is not None]
    prompt = [r["usage"]["prompt_tokens"] for r in records if r.get("usage")]
    completion = [r["usage"]["completion_tokens"] for r in records if r.get("usage")]
    out: dict[str, Any] = {"calls": len(records)}
    if latencies:
        ordered = sorted(latencies)
        out["latency_s"] = {
            "mean": round(statistics.mean(latencies), 2),
            "median": round(statistics.median(latencies), 2),
            "p90": round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))], 2),
            "max": round(max(latencies), 2),
        }
    if prompt:
        out["prompt_tokens"] = {"total": sum(prompt), "mean": round(statistics.mean(prompt)), "max": max(prompt)}
        out["completion_tokens"] = {"total": sum(completion), "mean": round(statistics.mean(completion))}
    out["retries"] = sum(max(0, r.get("attempts", 1) - 1) for r in records)
    return out


def wilson_dict(hits: int, trials: int) -> dict[str, float]:
    low, high = wilson_interval(hits, trials)
    return {"low": low, "high": high}


def ideal_answers(row: ManifestRow) -> dict[str, str]:
    """Hand-written answers in the instructed format, for the scoring feasibility check."""
    sha = row.bug_introducing_sha
    quote = {"quote": "x", "declared_source": sha}
    return {
        "full_sha": json.dumps({"ranked_shas": [sha], "citations": [quote]}),
        "full_sha_rank2": json.dumps({"ranked_shas": [row.fix_sha, sha], "citations": []}),
        "prefix7": json.dumps({"ranked_shas": [sha[:7]], "citations": []}),
        "prefix12_upper": json.dumps({"ranked_shas": [sha[:12].upper()], "citations": []}),
        "decorated": json.dumps({"ranked_shas": [f"commit {sha}"], "citations": []}),
        "fenced": "Here you go:\n```json\n" + json.dumps({"ranked_shas": [sha], "citations": []}) + "\n```",
    }


_PATHS = re.compile(r"(?m)^diff --git a/(\S+) b/")


def decoy_shas(row: ManifestRow, window: Window) -> dict[str, str]:
    """Plausible wrong commits: neighbours of the culprit, its parent, the window head, and another commit touching the same file."""
    shas = list(window.shas())
    index = shas.index(row.bug_introducing_sha)
    by_sha = {c.sha: c for c in window.commits}
    decoys: dict[str, str] = {}
    if index > 0:
        decoys["previous_commit"] = shas[index - 1]
    if index + 1 < len(shas):
        decoys["next_commit"] = shas[index + 1]
    decoys["window_head"] = row.pre_report_head_sha if row.pre_report_head_sha != row.bug_introducing_sha else shas[-1]
    decoys["culprit_parent"] = next((p for p in by_sha[row.bug_introducing_sha].parents if p in by_sha), shas[0])
    culprit_paths = set(_PATHS.findall(by_sha[row.bug_introducing_sha].diff))
    for other in reversed(shas[:index]):
        if culprit_paths & set(_PATHS.findall(by_sha[other].diff)):
            decoys["same_file_commit"] = other
            break
    return {name: sha for name, sha in decoys.items() if sha != row.bug_introducing_sha}
