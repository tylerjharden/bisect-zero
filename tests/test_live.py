from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

from bisect_zero.live import build_messages, check_input, decoy_shas, ideal_answers, predict, score
from bisect_zero.manifest import ManifestRow
from bisect_zero.subq import SubQClient
from bisect_zero.windows import (
    WinCommit,
    Window,
    build_window,
    cap_diff,
    load_window,
    normalize_ranked,
    render_commit,
    save_window,
    scan_window,
    split_patch,
    wilson_interval,
)

A, B, C, D = "a" * 40, "b" * 40, "c" * 40, "d" * 40
FIX = "f" * 40


def row(**kw) -> ManifestRow:
    base = dict(
        id="BZ-99", repo="o/r", tier="core", bare_bug_report="widget crashes on empty input", bug_introducing_sha=B,
        fix_sha=FIX, pre_report_head_sha=C, base_sha=A, issue_url="https://github.com/o/r/issues/1",
        fix_pr_url="https://github.com/o/r/pull/2", regression_test_cmd="pytest tests/test_x.py", in_window_culprit_mention=0,
    )
    base.update(kw)
    return ManifestRow(**base)


def window() -> Window:
    return Window(
        "BZ-99", "o/r", A, C,
        (
            WinCommit(A, (), "x <x@y>", "2020-01-01T00:00:00Z", "init", "diff --git a/w b/w\n+1\n"),
            WinCommit(B, (A,), "x <x@y>", "2020-01-02T00:00:00Z", "change widget", "diff --git a/w b/w\n+bug\n"),
            WinCommit(D, (B,), "x <x@y>", "2020-01-03T00:00:00Z", "docs", "diff --git a/d b/d\n+doc\n"),
            WinCommit(C, (D, A), "x <x@y>", "2020-01-04T00:00:00Z", "Merge branch", ""),
        ),
    )


def test_ideal_answers_in_the_instructed_format_score_a_hit() -> None:
    w, r = window(), row()
    for name, answer in ideal_answers(r).items():
        prediction, _, _ = predict(answer, w)
        trial = score(prediction, r, w)
        if name == "full_sha_rank2":
            assert trial.top3 and not trial.top1
        else:
            assert trial.top1, name


def test_wrong_and_unknown_answers_do_not_score() -> None:
    w, r = window(), row()
    for sha in (A, FIX, "0" * 40, B[:6]):
        prediction, _, _ = predict(json.dumps({"ranked_shas": [sha], "citations": []}), w)
        assert not score(prediction, r, w).top1


def test_decoys_never_score_as_the_culprit() -> None:
    w, r = window(), row()
    decoys = decoy_shas(r, w)
    assert decoys == {"previous_commit": A, "next_commit": D, "window_head": C, "culprit_parent": A, "same_file_commit": A}
    for sha in decoys.values():
        for form in (sha, sha[:7]):
            prediction, _, _ = predict(json.dumps({"ranked_shas": [form], "citations": []}), w)
            assert not score(prediction, r, w).top1


def test_ambiguous_prefix_is_not_resolved() -> None:
    known = {"abc1230" + "0" * 33, "abc1231" + "0" * 33}
    full, _ = normalize_ranked(["abc123"], known)
    assert full == ["abc123"]
    full, notes = normalize_ranked(["abc1230"], known)
    assert full == ["abc1230" + "0" * 33] and notes


def test_input_check_rejects_a_leaked_fix_sha_and_a_missing_culprit() -> None:
    w, r = window(), row()
    assert check_input(r, w, build_messages(r, w)) == []
    leaky = Window(w.case_id, w.repo, w.base_sha, w.head_sha, (*w.commits[:2], WinCommit(C, (B,), "x <x@y>", "d", f"fixes {FIX[:7]}", "")))
    assert check_input(r, leaky, build_messages(r, leaky))
    missing = Window(w.case_id, w.repo, w.base_sha, w.head_sha, (w.commits[0],))
    assert "culprit missing from the window" in check_input(r, missing, build_messages(r, missing))


def test_scan_flags_culprit_and_fix_mentions_but_not_headers() -> None:
    w, r = window(), row()
    assert scan_window(r, w) == []
    bad = Window(w.case_id, w.repo, w.base_sha, w.head_sha, (WinCommit(A, (), "x", "d", f"see {B[:7]}", ""), w.commits[1]))
    assert scan_window(r, bad)


def test_patch_split_caps_and_merge_rendering(tmp_path: Path) -> None:
    patch = (
        f"From {B} Mon Sep 17 00:00:00 2001\nFrom: x <x@y>\nSubject: [PATCH] change\n\nbody\n---\n a | 1 +\n\n"
        "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-1\n+2\n-- \n2.45.1\n\n"
    )
    diffs = split_patch(patch)
    assert diffs[B].startswith("diff --git a/a b/a") and diffs[B].rstrip().endswith("+2")
    capped, omitted = cap_diff("diff\n" + "x\n" * 100, cap=20)
    assert omitted > 0 and "diff truncated" in capped
    assert render_commit(window().commits[3]).startswith(f"commit {C}\nMerge: {D} {A}\n")
    save_window(window(), tmp_path / "w.json.gz")
    assert load_window(tmp_path / "w.json.gz") == window()
    commit_json = [{"sha": B, "parents": [{"sha": A}], "commit": {"message": "change", "author": {"name": "x", "email": "x@y", "date": "d"}}}]
    assert build_window(row(), commit_json, patch).commits[0].diff.startswith("diff --git")


def test_wilson_interval_known_values() -> None:
    low, high = wilson_interval(0, 36)
    assert low == 0.0 and 0.09 < high < 0.11
    low, high = wilson_interval(18, 36)
    assert 0.34 < low < 0.36 and 0.64 < high < 0.66


class _Stream(io.BytesIO):
    status = 200


def _sse(content: str) -> bytes:
    chunk = {"choices": [{"delta": {"content": content}}]}
    usage = {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}, "model": "m"}
    return f"data: {json.dumps(chunk)}\n\ndata: {json.dumps(usage)}\n\ndata: [DONE]\n\n".encode()


def _runner_module():
    spec = importlib.util.spec_from_file_location("run_live", Path(__file__).parents[1] / "scripts" / "run_live.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_live"] = module
    spec.loader.exec_module(module)
    return module


def test_live_opener_posts_to_savant_and_keeps_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _runner_module()
    calls: list[tuple[str, str]] = []

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        calls.append((request.full_url, request.get_header("Authorization")))
        body = json.loads(request.data)
        assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
        return _Stream(_sse(json.dumps({"ranked_shas": [B], "citations": []})))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    w, r = window(), row()
    sink: dict = {}
    client = SubQClient(api_key="test-key", opener=module.make_opener(sink), max_attempts=1)
    completion = client.complete(build_messages(r, w), input_tokens=100)
    assert calls == [("https://api.subq.ai/v1/chat/completions", "Bearer test-key")]
    assert sink["usage"]["prompt_tokens"] == 10
    prediction, _, _ = predict(completion.content, w)
    assert score(prediction, r, w).top1


def test_runner_without_live_makes_no_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    module = _runner_module()

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("live API was called")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    manifest = {"dataset": "t", "bugs": [{
        "id": "BZ-99", "repo": "o/r", "tier": "core", "bare_bug_report": "widget crashes on empty input",
        "bug_introducing_sha": B, "fix_sha": FIX, "pre_report_head_sha": C, "base_sha": A,
        "issue_url": "https://github.com/o/r/issues/1", "fix_pr_url": "https://github.com/o/r/pull/2",
        "regression_test_cmd": "pytest tests/test_x.py", "in_window_culprit_mention": 0,
    }]}
    (tmp_path / "m.json").write_text(json.dumps(manifest))
    save_window(window(), tmp_path / "win" / "BZ-99.json.gz")
    monkeypatch.setattr(sys, "argv", ["run_live", "--cases", str(tmp_path / "m.json"), "--windows", str(tmp_path / "win"), "--out", str(tmp_path / "out"), "--reranker", "lexical"])
    assert module.main() == 0
    site = json.loads((tmp_path / "out" / "site.json").read_text())
    assert site["completed_full_calls"] == 0 and site["arms"]["full"] is None and site["arms"]["fair_rag"]["aggregate"]["trial_count"] == 3


def test_manifest_cli_refuses_a_full_live_run_without_the_window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bisect_zero.harness import main

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("live API was called")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    manifest = Path(__file__).parents[1] / "benchmark" / "datasets" / "bisectzero-dataset.json"
    assert main(["--arm", "full", "--allow-api", "--runs", "1", "--cases", str(manifest), "--output", str(tmp_path)]) == 2
