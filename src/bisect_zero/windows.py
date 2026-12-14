"""History windows for the live run.

A window is the output of `git log -p base_sha..pre_report_head_sha` rebuilt from the GitHub compare API
(commit list for headers, messages and merge parents; the patch media type for the diffs), so no clone is needed.
Merge commits are listed with no diff, as git log -p does. The oldest commit comes first.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from bisect_zero.manifest import ManifestRow
from bisect_zero.packer import prompt_needles, sha_needles
from bisect_zero.rag_baseline import Chunk

DIFF_CAP_BYTES = 50_000
PAGE_SIZE = 100
_MBOX_FROM = re.compile(r"(?m)^From ([0-9a-f]{40}) Mon Sep 17 00:00:00 2001$")
_SIGNATURE = re.compile(r"\n-- \n[\w.\-+ ()]*\n*\Z")

Runner = Callable[[list[str]], bytes]


@dataclass(frozen=True)
class WinCommit:
    sha: str
    parents: tuple[str, ...]
    author: str
    date: str
    message: str
    diff: str
    diff_omitted_bytes: int = 0


@dataclass(frozen=True)
class Window:
    case_id: str
    repo: str
    base_sha: str
    head_sha: str
    commits: tuple[WinCommit, ...]

    def shas(self) -> tuple[str, ...]:
        return tuple(commit.sha for commit in self.commits)

    def render(self) -> str:
        return "".join(render_commit(commit) for commit in self.commits)

    def sha256(self) -> str:
        return hashlib.sha256(self.render().encode("utf-8")).hexdigest()


def _gh(args: list[str]) -> bytes:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True).stdout


def fetch_compare_commits(repo: str, base: str, head: str, run: Runner = _gh) -> list[dict]:
    first = json.loads(run([f"repos/{repo}/compare/{base}...{head}?per_page={PAGE_SIZE}&page=1"]))
    total = int(first["total_commits"])
    commits = list(first["commits"])
    for page in range(2, math.ceil(total / PAGE_SIZE) + 1):
        payload = json.loads(run([f"repos/{repo}/compare/{base}...{head}?per_page={PAGE_SIZE}&page={page}"]))
        commits.extend(payload["commits"])
    if len(commits) != total:
        raise ValueError(f"compare returned {len(commits)} of {total} commits")
    return commits


def fetch_compare_patch(repo: str, base: str, head: str, run: Runner = _gh) -> str:
    raw = run([f"repos/{repo}/compare/{base}...{head}", "-H", "Accept: application/vnd.github.patch"])
    return raw.decode("utf-8", errors="replace")


def split_patch(patch: str) -> dict[str, str]:
    matches = list(_MBOX_FROM.finditer(patch))
    diffs: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(patch)
        section = patch[match.end() : end]
        cut = section.find("\ndiff --git ")
        body = "" if cut < 0 else _SIGNATURE.sub("\n", section[cut + 1 :])
        diffs[match.group(1)] = body
    return diffs


def cap_diff(diff: str, cap: int = DIFF_CAP_BYTES) -> tuple[str, int]:
    raw = diff.encode("utf-8")
    if len(raw) <= cap:
        return diff, 0
    kept = raw[:cap].decode("utf-8", errors="ignore")
    kept = kept[: kept.rfind("\n") + 1] if "\n" in kept else kept
    omitted = len(raw) - len(kept.encode("utf-8"))
    return kept + f"[diff truncated: {omitted} bytes omitted]\n", omitted


def build_window(row: ManifestRow, commit_json: Sequence[dict], patch: str, cap: int = DIFF_CAP_BYTES) -> Window:
    diffs = split_patch(patch)
    commits: list[WinCommit] = []
    seen: set[str] = set()
    for item in commit_json:
        sha = item["sha"]
        parents = tuple(parent["sha"] for parent in item["parents"])
        info = item["commit"]
        author = info["author"]
        diff, omitted = ("", 0)
        if len(parents) < 2:
            diff, omitted = cap_diff(diffs.get(sha, ""), cap)
        commits.append(WinCommit(sha, parents, f"{author['name']} <{author['email']}>", author["date"], info["message"], diff, omitted))
        seen.add(sha)
    stray = set(diffs) - seen
    if stray:
        raise ValueError(f"{row.id}: patch has {len(stray)} commits missing from the commit list")
    if len(seen) != len(commit_json):
        raise ValueError(f"{row.id}: duplicate commits in the compare list")
    return Window(row.id, row.repo, row.base_sha, row.pre_report_head_sha, tuple(commits))


def render_commit(commit: WinCommit) -> str:
    lines = [f"commit {commit.sha}"]
    if len(commit.parents) > 1:
        lines.append("Merge: " + " ".join(commit.parents))
    lines.append(f"Author: {commit.author}")
    lines.append(f"Date:   {commit.date}")
    lines.append("")
    lines.extend(("    " + line).rstrip() for line in commit.message.splitlines())
    lines.append("")
    text = "\n".join(lines) + "\n"
    if commit.diff:
        text += commit.diff.rstrip("\n") + "\n\n"
    return text


def save_window(window: Window, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "case_id": window.case_id,
        "repo": window.repo,
        "base_sha": window.base_sha,
        "head_sha": window.head_sha,
        "commits": [commit.__dict__ for commit in window.commits],
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)


def load_window(path: Path) -> Window:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    commits = tuple(
        WinCommit(c["sha"], tuple(c["parents"]), c["author"], c["date"], c["message"], c["diff"], c.get("diff_omitted_bytes", 0))
        for c in payload["commits"]
    )
    return Window(payload["case_id"], payload["repo"], payload["base_sha"], payload["head_sha"], commits)


def window_chunks(window: Window) -> tuple[Chunk, ...]:
    return tuple(
        Chunk(f"commit:{c.sha}", "commit", c.sha, c.sha, c.message + ("\n" + c.diff if c.diff else ""))
        for c in window.commits
    )


def scan_window(row: ManifestRow, window: Window) -> list[str]:
    """Return leak findings. Header lines (commit/Merge) carry SHAs by design and are skipped."""
    hits: list[str] = []
    culprit = sha_needles(row.bug_introducing_sha)
    needles = [n for n in prompt_needles(row) if n not in culprit]
    for commit in window.commits:
        lowered = (commit.message + "\n" + commit.diff).lower()
        if commit.sha == row.fix_sha:
            hits.append("fix commit in window")
        for needle in needles:
            if needle.lower() in lowered:
                hits.append(f"{needle[:12]} in {commit.sha[:8]}")
        for needle in culprit:
            if needle.lower() in lowered:
                hits.append(f"culprit-mention {needle} in {commit.sha[:8]}")
    return hits


_HEX = re.compile(r"[0-9a-f]{7,40}")


def normalize_ranked(ranked: Sequence[str], known: set[str]) -> tuple[list[str], list[str]]:
    """Map abbreviated or decorated SHAs onto a unique full SHA from the window. Returns (full, notes)."""
    prefixes: dict[str, list[str]] = {}
    out: list[str] = []
    notes: list[str] = []
    for item in ranked:
        text = item.strip().lower()
        if text in known:
            out.append(text)
            continue
        found = _HEX.search(text)
        token = found.group(0) if found else ""
        if token in known:
            out.append(token)
            notes.append(f"decorated {item[:20]!r}")
            continue
        if len(token) >= 7:
            matches = prefixes.setdefault(token, [sha for sha in known if sha.startswith(token)])
            if len(matches) == 1:
                out.append(matches[0])
                notes.append(f"prefix {len(token)}")
                continue
        out.append(text)
    return out, notes


def wilson_interval(successes: int, trials: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if trials < 1 or not 0 <= successes <= trials:
        raise ValueError("bad counts")
    p = successes / trials
    denom = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    return max(0.0, center - half), min(1.0, center + half)
