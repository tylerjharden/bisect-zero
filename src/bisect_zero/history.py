from __future__ import annotations

from dataclasses import dataclass

from bisect_zero.model import Case, CaseError, Commit, Issue


def commit_index(case: Case) -> dict[str, Commit]:
    return {commit.sha: commit for commit in case.commits}


def strict_ancestor_shas(case: Case) -> frozenset[str]:
    index = commit_index(case)
    boundary = index.get(case.boundary_sha)
    if boundary is None:
        raise CaseError(f"unknown commit {case.boundary_sha}")
    seen: set[str] = set()
    stack = list(boundary.parents)
    while stack:
        sha = stack.pop()
        if sha in seen:
            continue
        commit = index.get(sha)
        if commit is None:
            raise CaseError(f"unknown commit {sha}")
        seen.add(sha)
        stack.extend(commit.parents)
    return frozenset(seen)


def _topo_sort(commits: list[Commit]) -> tuple[Commit, ...]:
    by_sha = {commit.sha: commit for commit in commits}
    incoming = {commit.sha: 0 for commit in commits}
    children: dict[str, list[str]] = {commit.sha: [] for commit in commits}
    for commit in commits:
        for parent in commit.parents:
            if parent not in by_sha:
                continue
            incoming[commit.sha] += 1
            children[parent].append(commit.sha)
    ready = sorted(sha for sha, count in incoming.items() if count == 0)
    ordered: list[Commit] = []
    while ready:
        sha = ready.pop(0)
        ordered.append(by_sha[sha])
        next_ready: list[str] = []
        for child in children[sha]:
            incoming[child] -= 1
            if incoming[child] == 0:
                next_ready.append(child)
        ready.extend(next_ready)
        ready.sort()
    if len(ordered) != len(commits):
        raise CaseError("commit history contains a cycle")
    return tuple(ordered)


def included_commits(case: Case) -> tuple[Commit, ...]:
    index = commit_index(case)
    boundary = index[case.boundary_sha]
    ancestors = strict_ancestor_shas(case)
    chosen = [
        commit
        for commit in case.commits
        if commit.sha in ancestors and commit.timestamp < boundary.timestamp
    ]
    return _topo_sort(chosen)


def included_shas(case: Case) -> frozenset[str]:
    return frozenset(commit.sha for commit in included_commits(case))


@dataclass(frozen=True)
class TreeFile:
    path: str
    source_sha: str
    content: str


def tree_files(case: Case) -> tuple[TreeFile, ...]:
    files: dict[str, TreeFile] = {}
    for commit in included_commits(case):
        for blob in commit.files:
            files[blob.path] = TreeFile(blob.path, commit.sha, blob.content)
    return tuple(files[path] for path in sorted(files))


def included_issues(case: Case) -> tuple[Issue, ...]:
    boundary = commit_index(case)[case.boundary_sha]
    return tuple(issue for issue in case.issues if issue.created_at < boundary.timestamp)


def excluded_commits(case: Case) -> tuple[Commit, ...]:
    keep = included_shas(case)
    return tuple(commit for commit in case.commits if commit.sha not in keep)


def excluded_issues(case: Case) -> tuple[Issue, ...]:
    keep = {(issue.kind, issue.number) for issue in included_issues(case)}
    return tuple(issue for issue in case.issues if (issue.kind, issue.number) not in keep)


def validate_cut(case: Case) -> None:
    if case.culprit_sha not in included_shas(case):
        raise CaseError("culprit_sha is not strictly before the boundary")
