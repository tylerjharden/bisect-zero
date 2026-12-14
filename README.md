# BisectZero

Single-shot commit bisection. The model sees a cleaned bug report and names the commit that introduced the bug. The oracle is an exact 40-character SHA.

Personal project by Tyler Harden. Public open source only. [tylerjharden.dev](https://tylerjharden.dev)

## Layout

`src/bisect_zero/` is the benchmark runner.

`benchmark/datasets/bisectzero-dataset.json` is the locked manifest. Twelve rows are primary. BZ-06 is reserve.

`scripts/fetch_windows.py` rebuilds each row's history window. `scripts/feasibility.py` checks that the scorer can credit an answer in the instructed format and never credits a plausible wrong commit. `scripts/run_live.py` runs both arms.

`benchmark/results/` holds the live n=3 run: summaries, answers, per-call metrics, the paired test and the window manifest.

`web/` is the causal tape explorer. The head-to-head ledger reads `web/src/data/benchmark.json`, which is the live summary. The causal tape and the case browser are still layout fixtures and are labeled as fixtures.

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

The 95% interval on the Top-1 rate is the central Clopper-Pearson interval. Paired arms use an exact two-sided McNemar test on discordant Top-1 outcomes.

## Results

Live run on 2026-12-13 ET. Twelve primary rows, BZ-06 held out. The full arm is `subq-savant-latest` over the whole window. The fair arm is BM25 plus `BAAI/bge-reranker-base` over the same window.

The run stopped early. The account's concurrent-input cap is shared with other jobs, and the third full run hit HTTP 429 twice in a row on BZ-04, which is the stop rule. Runs 0 and 1 completed for all twelve rows, so the scored result is n=2: 24 paired trials per arm. One run-2 call, BZ-09, also finished. It is a hit, it is listed in `answers.json` and `run-metrics.json`, and it is not scored. Two other calls were retried once after a 429 and then succeeded: BZ-02 run 1 and BZ-12 run 1. No call returned an empty or unparseable answer.

| Arm | Culprit top-1 | Rate | Wilson 95% | Clopper-Pearson 95% | Top-3 | MRR | Rows hit in any run |
|---|---|---|---|---|---|---|---|
| Full context (Savant) | 17/24 | 70.8% | 50.8–85.1% | 48.9–87.4% | 70.8% | 0.708 | 9/12 |
| Fair RAG (BM25 + rerank) | 2/24 | 8.3% | 2.3–25.8% | 1.0–27.0% | 25.0% | 0.197 | 1/12 |

Exact McNemar on the 24 paired top-1 outcomes: the full arm alone hit 15 times, the fair arm alone hit 0 times, p = 6.1e-5. The two runs of each row are not independent, so this p-value is optimistic. At row level, the full arm hits 9 of 12 rows and the fair arm hits 1 of 12.

| Arm | Calls | Input tokens per call | Total input tokens | Output tokens per call | Latency median / mean / p90 / max |
|---|---|---|---|---|---|
| Full context | 25 | 2.54M mean, 3.35M max | 63.5M | 9,291 | 89.6 / 131.8 / 216.6 / 756.2 s |
| Fair RAG | 36 local, no model call | 0 | 0 | 0 | 5.3 / 5.5 / 7.0 / 12.6 s |

Savant counted 1.06x the cl100k tokens. Many calls report cached prompt tokens, because an earlier attempt on the same day sent identical prompts before the box running it was replaced, and that attempt's results were lost. Caching does not change the input or the answer, but it does make latency less comparable from call to call.

Per row (full hits / fair hits, out of 2; fair rank is where the culprit landed in the fair ranking):

| Row | Full | Fair | Fair rank |
|---|---|---|---|
| BZ-01 | 0 | 0 | 303 |
| BZ-02 | 2 | 0 | 2 |
| BZ-03 | 2 | 0 | 78 |
| BZ-04 | 2 | 0 | 7 |
| BZ-05 | 2 | 0 | 2 |
| BZ-07 | 0 | 0 | 636 |
| BZ-08 | 0 | 0 | 8 |
| BZ-09 | 2 | 0 | 42 |
| BZ-10 | 2 | 0 | 27 |
| BZ-12 | 2 | 0 | 104 |
| BZ-13 | 2 | 2 | 1 |
| BZ-14 | 1 | 0 | 30 |

Both rows where the culprit is a merge commit, BZ-01 and BZ-07, are misses in both arms.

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
