# BisectZero

Single-shot commit bisection. The model sees a cleaned bug report and names the commit that introduced the bug. The oracle is an exact 40-character SHA.

Personal project by Tyler Harden. Public open source only. [tylerjharden.dev](https://tylerjharden.dev)

## Layout

`src/bisect_zero/` is the benchmark runner.

`benchmark/datasets/bisectzero-dataset.json` is the locked manifest. Twelve rows are primary. BZ-06 is reserve.

`scripts/fetch_windows.py` rebuilds each row's history window. `scripts/feasibility.py` checks that the scorer can credit an answer in the instructed format and never credits a plausible wrong commit. `scripts/run_live.py` runs both arms.

`benchmark/results/` holds the live n=3 run: summaries, answers, per-call metrics, the paired test and the window manifest.

`web/` is the causal tape explorer. The tape, the case browser, and the head-to-head ledger read the live n=3 summary in `web/src/data/benchmark.json`. Per-call prompt tokens and latencies are in `web/src/data/calls.json`.

`deploy/worker.mjs` serves the static export and accepts `POST /api/analyze`. It does not call a model.

## Dataset

Each primary row gives the model `bare_bug_report` as its only issue-side text, plus the history window `git log -p base_sha..pre_report_head_sha`. The runner does not paste the GitHub issue, the fix pull request, or the regression test command.

The boundary is `pre_report_head_sha`, the first parent of `fix_sha`. The culprit is `bug_introducing_sha`.

BZ-06 stays out of the primary score. In-window commit `e7c73229` mentions culprit prefix `46478fad`. The packer marks that row `leakage_check = FAIL` because `in_window_culprit_mention` is 1. A supplied commit message that contains the culprit SHA or the fix SHA also fails the check, including the 12-character and 7-character prefixes. Primary rows in this file pass.

The fair arm retrieves over a commit corpus when one is supplied. The query is the bare report. Chunks that mention the fix SHA are dropped before ranking. This repository does not vendor the git windows. `scripts/fetch_windows.py` rebuilds them.

## History windows

The windows are rebuilt from the GitHub compare API without a clone. The commit list supplies headers, messages and merge parents, and the patch media type supplies the diffs. Merge commits appear with no diff, the way `git log -p` prints them. The oldest commit comes first. Every window has exactly the commit count in the manifest. `benchmark/results/windows.manifest.json` records the counts, byte sizes, cl100k token counts and the sha256 of each rendered window.

Each commit's diff is capped at 50,000 bytes. Anything past the cap is replaced by a `[diff truncated: N bytes omitted]` line. Without the cap, BZ-09 is 4.4M cl100k tokens and a single BZ-10 commit is 23 MB. Neither fits the shared 4.6M in-flight token budget. The cap affects 16 to 80 commits per window. One of them is a culprit: BZ-14's culprit diff shows its first 50,000 bytes and omits 110,228. The BZ-01 and BZ-07 culprits are merge commits, so the model sees their message and no diff.

Each window is scanned before any call. No primary window contains the fix commit, the fix SHA or its 12- and 7-character prefixes, the issue URL, the fix PR URL, or the regression command. No commit message or diff mentions the culprit SHA outside its own `commit` header.

## Scoring feasibility

The oracle is the full 40-character culprit SHA, and the prompt asks for full SHAs exactly as printed after `commit ` in the history. Some answers are normalized before scoring:

- a unique prefix of at least 7 hex characters among the window's commits is mapped to that commit;
- a full SHA wrapped in extra text, such as `commit <sha>`, is mapped to that SHA.

An ambiguous or unknown prefix stays a miss. Every answer records both its raw and its mapped form.

`scripts/feasibility.py` runs before any call. For each row it builds the exact model input, reruns the leak checks and scores hand-written answers.

- These all score top-1: the full SHA, a 7-character prefix, an uppercase 12-character prefix, `commit <sha>`, and a fenced JSON block.
- The culprit at rank 2 scores top-3 but not top-1.
- These plausible wrong commits must not score: the commits just before and after the culprit, the culprit's parent, the window head, the nearest earlier commit that touches a file the culprit touches, and the fix SHA. Each is tried as a full SHA and as a 7-character prefix.

All 12 rows pass, and the 12 prompts are distinct.

## Metrics

Top-1, Top-3, and mean reciprocal rank require the full 40-character culprit SHA.

The quote court counts a citation when the quote is an exact substring of a named legal source, and separately when it is a substring of any legal source. Empty quotes count as null.

The 95% interval on the Top-1 rate is the Wilson score interval. Paired arms use an exact two-sided McNemar test on discordant Top-1 outcomes.

## Results

The run was live on 2026-12-13 ET. It covers the twelve primary rows; BZ-06 is held out. The full arm is `subq-savant-latest` over the whole history window. The fair arm is BM25 plus `BAAI/bge-reranker-base`, run over the same window. All 36 full-arm calls completed, giving n=3: 36 paired trials per arm.

The run took two sessions. The first stopped after runs 0 and 1 plus BZ-09 run 2, because the account's concurrent-input cap is shared with other jobs and BZ-04 run 2 got HTTP 429 twice in a row. The remaining 11 run-2 calls were sent later the same evening. Each started only when no other call was in flight, and none was retried. Run-2 BZ-04 is that second-session call; its two earlier 429 attempts never produced an answer. Two run-1 calls succeeded on retry after a single 429: BZ-02 and BZ-12. No call returned an empty or unparseable answer.

| Arm | Culprit top-1 | Rate | Wilson 95% | Top-3 | MRR | Rows hit in any run |
|---|---|---|---|---|---|---|
| Full context (Savant) | 26/36 | 72.2% | 56.0–84.2% | 72.2% | 0.722 | 10/12 |
| Fair RAG (BM25 + rerank) | 3/36 | 8.3% | 2.9–21.8% | 25.0% | 0.197 | 1/12 |

Exact McNemar on the 36 paired top-1 outcomes gives p = 2.4e-7: the full arm alone hit 23 times and the fair arm alone hit 0 times. The three runs of a row are correlated (the fair arm's three runs are identical), so this p-value is optimistic. At row level, the full arm hits 10 of 12 rows and the fair arm hits 1 of 12.

The first two runs alone give 17/24 for the full arm (70.8%, Wilson 50.8–85.1%) and 2/24 for the fair arm (8.3%, Wilson 2.3–25.8%), with McNemar p = 6.1e-5.

| Arm | Calls | Input tokens per call | Total input tokens | Output tokens per call | Latency median / mean / p90 / max |
|---|---|---|---|---|---|
| Full context | 36 | 977,995 min, 2,809,828 median, 3,350,769 max | 90,156,252 | 10,099 | 100.9 / 152.6 / 294.9 / 879.6 s |
| Fair RAG | 36 local, no model call | 0 | 0 | 0 | 5.3 / 5.5 / 7.0 / 12.6 s |

Savant counted 1.069 times as many tokens as cl100k on the same windows. Per case the charged prompt is 977,995 to 3,350,769 tokens, median 2,809,828. The mean of the 36 calls is 90,156,252 / 36. Many calls report cached prompt tokens because identical prompts had already been sent the same day; one earlier attempt was lost when its box was replaced. Caching does not change the input or the answer, but it does make latencies less comparable from call to call.

Per row, the table counts full-arm hits and fair-arm hits out of 3. "Fair rank" is the culprit's position in the fair ranking.

| Row | Full | Fair | Fair rank |
|---|---|---|---|
| BZ-01 | 0 | 0 | 303 |
| BZ-02 | 3 | 0 | 2 |
| BZ-03 | 3 | 0 | 78 |
| BZ-04 | 3 | 0 | 7 |
| BZ-05 | 3 | 0 | 2 |
| BZ-07 | 0 | 0 | 636 |
| BZ-08 | 1 | 0 | 8 |
| BZ-09 | 3 | 0 | 42 |
| BZ-10 | 2 | 0 | 27 |
| BZ-12 | 3 | 0 | 104 |
| BZ-13 | 3 | 3 | 1 |
| BZ-14 | 2 | 0 | 30 |

BZ-01 and BZ-07, the two rows whose culprit is a merge commit, are misses in both arms.

## Models

The live run requested `subq-savant-latest` with `reasoning_effort` `high`, `max_tokens` 64000, and a 3600-second deadline. The library default is still `subq-savant-1.4` with an 1800-second deadline. HTTP 429 retries with full-jitter backoff. A truncated stream is a failure and is not retried. In-flight input tokens stay under 5,000,000.

The fair reranker is `BAAI/bge-reranker-base` through fastembed. Install it with `pip install -e ".[rag]"`. Tests and the local manifest command use `--reranker lexical` so they do not download the weights.

The fair arm makes no model call. It ranks every window commit (message plus diff) with BM25, then reranks the top 20 with the cross-encoder. It is deterministic, so its three runs are identical, and the runner checks that they are.

The default command does not call the Savant API. `python -m bisect_zero --arm full --allow-api` refuses to run on the manifest, because it would send the report without the history. A live run is `scripts/run_live.py --live` with `SUBQ_API_KEY` set. Without `--live`, the script builds prompts, runs the fair arm and sends no request.

## Reproduce

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m bisect_zero --arm fair_rag --reranker lexical --runs 3 \
  --cases benchmark/datasets/bisectzero-dataset.json \
  --output benchmark/cached
python -m pip install -e ".[dev,rag]"
python scripts/fetch_windows.py --out benchmark/windows
python scripts/feasibility.py --windows benchmark/windows
SUBQ_API_KEY=... python scripts/run_live.py --windows benchmark/windows --out benchmark/results --model subq-savant-latest --live
cd web
npm ci
npm test
npm run build
```

`benchmark/cached/` holds prompts, `summary-fair_rag.json`, and `reserve.json`. With no commit corpus, `scored` is false.

## Explorer

Open `web/out/index.html` after the build. The hero is the 1440 by 810 frame. Below 1024 pixels the page stacks. Paper mode is the footer control.

## Worker

`deploy/wrangler.toml` names no account and no secret. `deploy/build-worker.sh` copies `web/out` to `deploy/dist`. Deployment is a separate step.
