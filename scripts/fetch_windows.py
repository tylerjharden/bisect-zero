"""Rebuild the git-log-p history window for each primary row through the GitHub compare API (needs the gh CLI).

    python scripts/fetch_windows.py --out benchmark/windows [--only BZ-01]

Writes one gzip JSON per row plus windows.manifest.json (counts, sha256 of the rendered window, token counts, leak scan).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import tiktoken

from bisect_zero.manifest import load_manifest, primary_rows
from bisect_zero.windows import DIFF_CAP_BYTES, build_window, fetch_compare_commits, fetch_compare_patch, save_window, scan_window


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path("benchmark/datasets/bisectzero-dataset.json"))
    parser.add_argument("--out", type=Path, default=Path("benchmark/windows"))
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    manifest = load_manifest(args.cases)
    expected = {bug["id"]: bug["commit_count_in_window"] for bug in json.loads(args.cases.read_text())["bugs"]}
    encoder = tiktoken.get_encoding("cl100k_base")
    records = []
    failed = False
    for row in primary_rows(manifest):
        if args.only and row.id not in args.only:
            continue
        commits = fetch_compare_commits(row.repo, row.base_sha, row.pre_report_head_sha)
        patch = fetch_compare_patch(row.repo, row.base_sha, row.pre_report_head_sha)
        window = build_window(row, commits, patch)
        del commits, patch
        text = window.render()
        shas = set(window.shas())
        culprit = next(c for c in window.commits if c.sha == row.bug_introducing_sha) if row.bug_introducing_sha in shas else None
        record = {
            "case_id": row.id,
            "repo": row.repo,
            "base_sha": row.base_sha,
            "head_sha": row.pre_report_head_sha,
            "commits": len(window.commits),
            "expected_commits": expected[row.id],
            "merge_commits": sum(1 for c in window.commits if len(c.parents) > 1),
            "truncated_diffs": sum(1 for c in window.commits if c.diff_omitted_bytes),
            "culprit_is_merge": bool(culprit and len(culprit.parents) > 1),
            "culprit_diff_omitted_bytes": culprit.diff_omitted_bytes if culprit else None,
            "bytes": len(text.encode("utf-8")),
            "cl100k_tokens": len(encoder.encode(text, disallowed_special=())),
            "window_sha256": window.sha256(),
            "culprit_in_window": culprit is not None,
            "fix_in_window": row.fix_sha in shas,
            "leak_hits": scan_window(row, window),
        }
        del text
        records.append(record)
        save_window(window, args.out / f"{row.id}.json.gz")
        ok = record["culprit_in_window"] and not record["fix_in_window"] and not record["leak_hits"] and record["commits"] == record["expected_commits"]
        failed = failed or not ok
        print(json.dumps({k: v for k, v in record.items() if k != "window_sha256"}), flush=True)
    path = args.out / "windows.manifest.json"
    path.write_text(json.dumps({"schema_version": 1, "diff_cap_bytes": DIFF_CAP_BYTES, "windows": records}, indent=2) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
