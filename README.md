# BisectZero

Single-shot commit bisection. The model sees a cleaned bug report and names the commit that introduced the bug. The oracle is an exact 40-character SHA.

Personal project by Tyler Harden. Public open source only. [tylerjharden.dev](https://tylerjharden.dev)

## Layout

`src/bisect_zero/` is the benchmark runner.

`benchmark/datasets/bisectzero-dataset.json` is the locked manifest. Twelve rows are primary. BZ-06 is reserve.

`web/` is the causal-chain explorer. The numbers on the page are a layout fixture until a live summary is wired.

`deploy/worker.mjs` serves the static export and accepts `POST /api/analyze`. It does not call a model.

## Dataset

Each primary row feeds the model `bare_bug_report` and nothing else. The runner does not paste the GitHub issue, the fix pull request, or the regression test command.

The boundary is `pre_report_head_sha`, the first parent of `fix_sha`. The culprit is `bug_introducing_sha`.

BZ-06 stays out of the primary score. In-window commit `e7c73229` mentions culprit prefix `46478fad`. The packer marks that row `leakage_check = FAIL` because `in_window_culprit_mention` is 1. A supplied commit message that contains the culprit SHA or the fix SHA also fails the check, including the 12-character and 7-character prefixes. Primary rows in this file pass.

The fair arm retrieves over a commit corpus when one is supplied. The query is the bare report. Chunks that mention the culprit SHA or the fix SHA are dropped before ranking. This repository does not vendor the git windows, so a local fair run prepares prompts and does not invent a score.

## Metrics

Top-1, Top-3, and mean reciprocal rank require the full 40-character culprit SHA.

The quote court counts a citation when the quote is an exact substring of a named legal source, and separately when it is a substring of any legal source. Empty quotes count as null.

The 95% interval on the Top-1 rate is the central Clopper-Pearson interval. Paired arms use an exact two-sided McNemar test on discordant Top-1 outcomes.

## Models

The full arm is `subq-savant-1.4` with `reasoning_effort` `high`, `max_tokens` 64000, and a 1800 second deadline. HTTP 429 retries with full-jitter backoff. A truncated stream is a failure and is not retried. In-flight input tokens stay under 5,000,000.

The fair reranker is `BAAI/bge-reranker-base` through fastembed. Install it with `pip install -e ".[rag]"`. Tests and the local manifest command use `--reranker lexical` so they do not download the weights.

The default command does not call the Savant API. A live run needs `--allow-api` and `SUBQ_API_KEY`. Those runs are not part of this scaffold.

## Reproduce

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m bisect_zero --arm fair_rag --reranker lexical --runs 3 \
  --cases benchmark/datasets/bisectzero-dataset.json \
  --output benchmark/cached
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
