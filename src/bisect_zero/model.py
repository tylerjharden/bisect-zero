from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

IssueKind = Literal["issue", "pr"]
LeakageStatus = Literal["PASS", "FAIL"]
ArmName = Literal["full", "fair_rag"]


class CaseError(ValueError):
    pass


def parse_sha(value: object, field: str) -> str:
    if not isinstance(value, str) or len(value) != 40 or any(ch not in "0123456789abcdef" for ch in value):
        raise CaseError(f"{field} must be a 40-character lowercase hex SHA")
    return value


@dataclass(frozen=True)
class FileBlob:
    path: str
    content: str


@dataclass(frozen=True)
class Commit:
    sha: str
    parents: tuple[str, ...]
    timestamp: int
    message: str
    files: tuple[FileBlob, ...]


@dataclass(frozen=True)
class Issue:
    number: int
    kind: IssueKind
    title: str
    body: str
    created_at: int


@dataclass(frozen=True)
class Case:
    case_id: str
    repo: str
    boundary_sha: str
    culprit_sha: str
    commits: tuple[Commit, ...]
    issues: tuple[Issue, ...]


@dataclass(frozen=True)
class CaseFile:
    schema_version: int
    cases: tuple[Case, ...]


def _require_dict(value: object, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CaseError(f"{field} must be an object")
    return value


def _require_str(value: object, field: str) -> str:
    if not isinstance(value, str) or value == "":
        raise CaseError(f"{field} must be a non-empty string")
    return value


def _require_int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CaseError(f"{field} must be an integer")
    return value


def _parse_blob(value: object, field: str) -> FileBlob:
    raw = _require_dict(value, field)
    path = _require_str(raw.get("path"), f"{field}.path")
    content = raw.get("content")
    if not isinstance(content, str):
        raise CaseError(f"{field}.content must be a string")
    return FileBlob(path, content)


def _parse_commit(value: object, field: str) -> Commit:
    raw = _require_dict(value, field)
    sha = parse_sha(raw.get("sha"), f"{field}.sha")
    parents_raw = raw.get("parents")
    if not isinstance(parents_raw, list):
        raise CaseError(f"{field}.parents must be a list")
    parents = tuple(parse_sha(parent, f"{field}.parents") for parent in parents_raw)
    timestamp = _require_int(raw.get("timestamp"), f"{field}.timestamp")
    message = raw.get("message")
    if not isinstance(message, str):
        raise CaseError(f"{field}.message must be a string")
    files_raw = raw.get("files")
    if not isinstance(files_raw, list):
        raise CaseError(f"{field}.files must be a list")
    files = tuple(_parse_blob(blob, f"{field}.files") for blob in files_raw)
    return Commit(sha, parents, timestamp, message, files)


def _parse_issue(value: object, field: str) -> Issue:
    raw = _require_dict(value, field)
    number = _require_int(raw.get("number"), f"{field}.number")
    if number < 1:
        raise CaseError(f"{field}.number must be positive")
    kind = raw.get("kind")
    if kind not in ("issue", "pr"):
        raise CaseError(f"{field}.kind must be issue or pr")
    title = _require_str(raw.get("title"), f"{field}.title")
    body = raw.get("body")
    if not isinstance(body, str):
        raise CaseError(f"{field}.body must be a string")
    created_at = _require_int(raw.get("created_at"), f"{field}.created_at")
    return Issue(number, kind, title, body, created_at)


def _parse_case(value: object, field: str) -> Case:
    raw = _require_dict(value, field)
    case_id = _require_str(raw.get("case_id"), f"{field}.case_id")
    repo = _require_str(raw.get("repo"), f"{field}.repo")
    boundary_sha = parse_sha(raw.get("boundary_sha"), f"{field}.boundary_sha")
    culprit_sha = parse_sha(raw.get("culprit_sha"), f"{field}.culprit_sha")
    commits_raw = raw.get("commits")
    if not isinstance(commits_raw, list) or not commits_raw:
        raise CaseError(f"{field}.commits must be a non-empty list")
    issues_raw = raw.get("issues", [])
    if not isinstance(issues_raw, list):
        raise CaseError(f"{field}.issues must be a list")
    commits = tuple(_parse_commit(commit, f"{field}.commits") for commit in commits_raw)
    issues = tuple(_parse_issue(issue, f"{field}.issues") for issue in issues_raw)
    seen_shas: set[str] = set()
    for commit in commits:
        if commit.sha in seen_shas:
            raise CaseError(f"duplicate commit {commit.sha}")
        seen_shas.add(commit.sha)
    seen_issues: set[tuple[str, int]] = set()
    for issue in issues:
        key = (issue.kind, issue.number)
        if key in seen_issues:
            raise CaseError(f"duplicate {issue.kind} {issue.number}")
        seen_issues.add(key)
    if boundary_sha not in seen_shas:
        raise CaseError("boundary_sha is not in commits")
    if culprit_sha not in seen_shas:
        raise CaseError("culprit_sha is not in commits")
    return Case(case_id, repo, boundary_sha, culprit_sha, commits, issues)


def parse_case_file(payload: object) -> CaseFile:
    raw = _require_dict(payload, "case file")
    version = raw.get("schema_version")
    if version != 1:
        raise CaseError("schema_version must be 1")
    cases_raw = raw.get("cases")
    if not isinstance(cases_raw, list) or not cases_raw:
        raise CaseError("cases must be a non-empty list")
    cases = tuple(_parse_case(case, "cases") for case in cases_raw)
    seen_ids: set[str] = set()
    for case in cases:
        if case.case_id in seen_ids:
            raise CaseError(f"duplicate case_id {case.case_id}")
        seen_ids.add(case.case_id)
    return CaseFile(1, cases)


def load_case_file(path: Path) -> CaseFile:
    return parse_case_file(json.loads(path.read_text(encoding="utf-8")))
