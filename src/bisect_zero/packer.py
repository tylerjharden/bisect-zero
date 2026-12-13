from __future__ import annotations

import hashlib
from dataclasses import dataclass

from bisect_zero.history import (
    excluded_commits,
    excluded_issues,
    included_commits,
    included_issues,
    tree_files,
    validate_cut,
)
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


def leakage_needles(case: Case) -> tuple[str, ...]:
    needles: list[str] = []
    for commit in excluded_commits(case):
        needles.append(commit.sha)
        message = commit.message.strip()
        if message:
            needles.append(message)
    for issue in excluded_issues(case):
        title = issue.title.strip()
        if title:
            needles.append(title)
        body = issue.body.strip()
        if body:
            needles.append(body)
    seen: set[str] = set()
    ordered: list[str] = []
    for needle in needles:
        if needle in seen:
            continue
        seen.add(needle)
        ordered.append(needle)
    return tuple(ordered)


def leakage_check(text: str, case: Case) -> LeakageReport:
    hits = tuple(needle for needle in leakage_needles(case) if needle in text)
    status: LeakageStatus = "FAIL" if hits else "PASS"
    return LeakageReport(status, hits)


def pack_case(case: Case) -> Pack:
    validate_cut(case)
    text = render_pack(case)
    report = leakage_check(text, case)
    return Pack(
        case_id=case.case_id,
        boundary_sha=case.boundary_sha,
        included_shas=tuple(commit.sha for commit in included_commits(case)),
        text=text,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        token_count=count_tokens(text),
        leakage_check=report.status,
        leakage_hits=report.hits,
    )
