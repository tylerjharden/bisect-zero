from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from bisect_zero.model import CaseError, parse_sha

Tier = Literal["core", "reserve"]


@dataclass(frozen=True)
class ManifestRow:
    id: str
    repo: str
    tier: Tier
    bare_bug_report: str
    bug_introducing_sha: str
    fix_sha: str
    pre_report_head_sha: str
    base_sha: str
    issue_url: str
    fix_pr_url: str
    regression_test_cmd: str
    in_window_culprit_mention: int


@dataclass(frozen=True)
class Manifest:
    dataset: str
    sha256: str
    rows: tuple[ManifestRow, ...]

    @property
    def dataset_id(self) -> str:
        return self.dataset


def parse_manifest(payload: object, sha256: str = "") -> Manifest:
    if not isinstance(payload, dict):
        raise CaseError("manifest must be an object")
    dataset = payload.get("dataset")
    if not isinstance(dataset, str) or dataset.strip() == "":
        raise CaseError("manifest dataset must be a non-empty string")
    bugs = payload.get("bugs")
    if not isinstance(bugs, list) or not bugs:
        raise CaseError("manifest bugs must be a non-empty list")
    rows = tuple(_parse_row(item, index) for index, item in enumerate(bugs))
    ids = [row.id for row in rows]
    if len(ids) != len(set(ids)):
        raise CaseError("manifest bug ids must be unique")
    return Manifest(dataset, sha256, rows)


def load_manifest(path: Path) -> Manifest:
    raw = path.read_bytes()
    payload = json.loads(raw)
    return parse_manifest(payload, hashlib.sha256(raw).hexdigest())


def primary_rows(manifest: Manifest) -> tuple[ManifestRow, ...]:
    return tuple(row for row in manifest.rows if _is_primary(row))


def reserve_rows(manifest: Manifest) -> tuple[ManifestRow, ...]:
    return tuple(row for row in manifest.rows if not _is_primary(row))


def _is_primary(row: ManifestRow) -> bool:
    return row.tier == "core" and row.in_window_culprit_mention == 0


def _parse_row(item: object, index: int) -> ManifestRow:
    if not isinstance(item, dict):
        raise CaseError(f"bugs[{index}] must be an object")
    row_id = _text(item, "id", index)
    tier = item.get("tier")
    if tier not in ("core", "reserve"):
        raise CaseError(f"{row_id} tier must be core or reserve")
    mention = item.get("in_window_culprit_mention")
    if not isinstance(mention, int) or mention < 0:
        raise CaseError(f"{row_id} in_window_culprit_mention must be a non-negative integer")
    report = _text(item, "bare_bug_report", index)
    return ManifestRow(
        id=row_id,
        repo=_text(item, "repo", index),
        tier=tier,
        bare_bug_report=report,
        bug_introducing_sha=parse_sha(item.get("bug_introducing_sha"), f"{row_id} bug_introducing_sha"),
        fix_sha=parse_sha(item.get("fix_sha"), f"{row_id} fix_sha"),
        pre_report_head_sha=parse_sha(item.get("pre_report_head_sha"), f"{row_id} pre_report_head_sha"),
        base_sha=parse_sha(item.get("base_sha"), f"{row_id} base_sha"),
        issue_url=_text(item, "issue_url", index),
        fix_pr_url=_text(item, "fix_pr_url", index),
        regression_test_cmd=_text(item, "regression_test_cmd", index),
        in_window_culprit_mention=mention,
    )


def _text(item: dict[str, Any], field: str, index: int) -> str:
    value = item.get(field)
    if not isinstance(value, str) or value.strip() == "":
        raise CaseError(f"bugs[{index}].{field} must be a non-empty string")
    return value
