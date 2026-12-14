"""Scoring feasibility check, run before any live call.

For every primary row: build the exact model input, check that it carries no fix SHA, issue URL, fix PR URL or test command,
check that the culprit is a commit the model can name, score hand-written answers in the instructed format, and check
that plausible wrong commits (neighbours, parent, window head, a commit touching the same file, the fix) never score.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from bisect_zero.live import build_messages, check_input, decoy_shas, ideal_answers, predict, score
from bisect_zero.manifest import load_manifest, primary_rows
from bisect_zero.windows import load_window


def answer(sha: str) -> str:
    return '{"ranked_shas": ["' + sha + '"], "citations": []}'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path("benchmark/datasets/bisectzero-dataset.json"))
    parser.add_argument("--windows", type=Path, default=Path("benchmark/windows"))
    args = parser.parse_args()
    rows = primary_rows(load_manifest(args.cases))
    digests: set[str] = set()
    failed = False
    for row in rows:
        window = load_window(args.windows / f"{row.id}.json.gz")
        messages = build_messages(row, window)
        digests.add(hashlib.sha256((messages[0]["content"] + messages[1]["content"]).encode()).hexdigest())
        problems = check_input(row, window, messages)
        del messages
        results = {}
        for name, text in ideal_answers(row).items():
            prediction, _, _ = predict(text, window)
            trial = score(prediction, row, window)
            results[name] = trial.top1 if name != "full_sha_rank2" else (trial.top3 and not trial.top1)
        decoys = decoy_shas(row, window)
        decoys["fix_sha"] = row.fix_sha
        scored = []
        for name, sha in decoys.items():
            for form in (sha, sha[:7]):
                prediction, _, _ = predict(answer(form), window)
                if score(prediction, row, window).top1:
                    scored.append(f"{name}:{form[:7]}")
        ok = not problems and all(results.values()) and not scored and len(decoys) >= 3
        failed = failed or not ok
        print(row.id, "OK" if ok else "FAIL", problems or "", {k: v for k, v in results.items() if not v} or "", f"decoys={sorted(decoys)}", f"DECOY SCORED {scored}" if scored else "", flush=True)
    if len(digests) != len(rows):
        print("prompts are not all distinct")
        failed = True
    print(f"{len(rows)} rows, {len(digests)} distinct prompts")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
