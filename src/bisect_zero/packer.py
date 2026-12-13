from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

from bisect_zero.history import (
    excluded_commits,
    excluded_issues,
    included_commits,
    included_issues,
    tree_files,
    validate_cut,
)
from bisect_zero.manifest import ManifestRow
from bisect_zero.model import Case, LeakageStatus
from bisect_zero.tokens import count_tokens


@dataclass(frozen=True)
class LeakageReport:
    status: LeakageStatus
    hits: tuple[str, ...]


@dataclass(frozen=True)
class Pack:
    case_id: str
    boundary_sha: str
    included_shas: tuple[str, ...]
    text: str
    sha256: str
    token_count: int
    leakage_check: LeakageStatus
    leakage_hits: tuple[str, ...]


def render_pack(case: Case) -> str:
    lines: list[str] = [f"repo: {case.repo}", "commits:"]
    for commit in included_commits(case):
        parents = " ".join(commit.parents) if commit.parents else "-"
        lines.append(f"commit {commit.sha}")
        lines.append(f"parents: {parents}")
        lines.append(f"timestamp: {commit.timestamp}")
        lines.append("message:")
        lines.append(commit.message)
        lines.append("files:")
        if not commit.files:
            lines.append("-")
        for blob in commit.files:
            lines.append(f"path: {blob.path}")
            lines.append(blob.content)
        lines.append("---")
    lines.append("tree:")
    for tree_file in tree_files(case):
        lines.append(f"path: {tree_file.path}")
        lines.append(f"source: {tree_file.source_sha}")
        lines.append(tree_file.content)
        lines.append("---")
    lines.append("issues:")
    for issue in included_issues(case):
        lines.append(f"{issue.kind} {issue.number}")
        lines.append(f"title: {issue.title}")
        lines.append("body:")
        lines.append(issue.body)
        lines.append("---")
    lines.append("")
    return "\n".join(lines)


def _dedupe(needles: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for needle in needles:
        if needle == "" or needle in seen:
            continue
        seen.add(needle)
        ordered.append(needle)
    return tuple(ordered)


def leakage_needles(case: Case) -> tuple[str, ...]:
    needles: list[str] = []
    for commit in excluded_commits(case):
        needles.extend((commit.sha, commit.sha[:12], commit.sha[:7]))
        message = commit.message.strip()
        if message:
            needles.append(message)
            subject = message.splitlines()[0].strip()
            if len(subject) >= 16:
                needles.append(subject)
    for issue in excluded_issues(case):
        title = issue.title.strip()
        if title:
            needles.append(title)
        body = issue.body.strip()
        if body:
            needles.append(body)
    return _dedupe(needles)


def leakage_check(text: str, case: Case) -> LeakageReport:
    hits = tuple(needle for needle in leakage_needles(case) if needle in text)
    status: LeakageStatus = "FAIL" if hits else "PASS"
    return LeakageReport(status, hits)


def pack_case(case: Case) -> Pack:
    validate_cut(case)
    text = render_pack(case)
    report = leakage_check(text, case)
    return _pack(case.case_id, case.boundary_sha, tuple(commit.sha for commit in included_commits(case)), text, report)


def sha_needles(sha: str) -> tuple[str, ...]:
    return (sha, sha[:12], sha[:7])


def _url_variants(url: str) -> tuple[str, ...]:
    values = [url]
    for prefix in ("https://", "http://"):
        if not url.startswith(prefix):
            continue
        rest = url[len(prefix) :]
        values.append(rest)
        other = "http://" if prefix == "https://" else "https://"
        values.append(other + rest)
    return _dedupe(values)


def window_needles(row: ManifestRow) -> tuple[str, ...]:
    return sha_needles(row.bug_introducing_sha) + sha_needles(row.fix_sha)


def reference_needles(row: ManifestRow) -> tuple[str, ...]:
    return _dedupe((*_url_variants(row.issue_url), *_url_variants(row.fix_pr_url), row.regression_test_cmd))


def prompt_needles(row: ManifestRow) -> tuple[str, ...]:
    return _dedupe((*window_needles(row), *reference_needles(row)))


def corpus_needles(row: ManifestRow) -> tuple[str, ...]:
    return sha_needles(row.fix_sha)


def manifest_leakage(
    row: ManifestRow,
    model_text: str,
    window_messages: Sequence[str] = (),
) -> LeakageReport:
    hits: list[str] = []
    lowered = model_text.lower()
    needles = prompt_needles(row)
    for needle in needles:
        if needle.lower() in lowered:
            hits.append(needle)
    if row.in_window_culprit_mention != 0:
        hits.append("in_window_culprit_mention")
    for message in window_messages:
        message_lower = message.lower()
        for needle in needles:
            if needle.lower() in message_lower:
                hits.append(needle)
                break
    ordered: list[str] = []
    seen: set[str] = set()
    for hit in hits:
        if hit in seen:
            continue
        seen.add(hit)
        ordered.append(hit)
    status: LeakageStatus = "FAIL" if ordered else "PASS"
    return LeakageReport(status, tuple(ordered))


def pack_manifest_row(row: ManifestRow, window_messages: Sequence[str] = ()) -> Pack:
    text = row.bare_bug_report
    report = manifest_leakage(row, text, window_messages)
    return _pack(row.id, row.pre_report_head_sha, (), text, report)


def _pack(
    case_id: str,
    boundary_sha: str,
    included_shas: tuple[str, ...],
    text: str,
    report: LeakageReport,
) -> Pack:
    return Pack(
        case_id=case_id,
        boundary_sha=boundary_sha,
        included_shas=included_shas,
        text=text,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        token_count=count_tokens(text),
        leakage_check=report.status,
        leakage_hits=report.hits,
    )
