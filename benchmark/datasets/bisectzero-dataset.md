# BisectZero dataset v0.1 (SubQ Slot #3 candidate)

Personal Tyler Harden project. Public OSS only. Built 2026-12-13 ET.

Task: model gets the bare bug report plus `git log -p base_sha..pre_report_head_sha` and must name the bug introducing commit. Oracle: exact 40-char SHA match against the commit upstream maintainers named in the fix. No judge involved.

| ID | Repo | Lang | Issue | Intro SHA | Fix SHA | Commits | Bytes | bytes/4 | Test status |
|---|---|---|---|---|---|---|---|---|---|
| BZ-01 | pytest-dev/pytest | Python | [#14608](https://github.com/pytest-dev/pytest/issues/14608) | `b665afc848a8` | `f36b07a43210` | 759 | 12,002,808 | 3.00M | verified |
| BZ-02 | pytest-dev/pytest | Python | [#9486](https://github.com/pytest-dev/pytest/issues/9486) | `062d91ab4748` | `f08a77de77fc` | 1675 | 12,043,113 | 3.01M | window+ancestry verified; test cmd needs Python 3.9 env (fails to import on 3.13) |
| BZ-03 | pytest-dev/pytest | Python | [#7814](https://github.com/pytest-dev/pytest/issues/7814) | `62e249a1f934` | `61f80a783a38` | 4041 | 12,000,862 | 3.00M | window+ancestry verified; test cmd needs Python 3.8 env |
| BZ-04 | pytest-dev/pytest | Python | [#7486](https://github.com/pytest-dev/pytest/issues/7486) | `3e6fe92b7ea3` | `ccad10a82908` | 4437 | 12,005,710 | 3.00M | window+ancestry verified; test cmd needs Python 3.8 env |
| BZ-05 | pytest-dev/pytest | Python | [#12021](https://github.com/pytest-dev/pytest/issues/12021) | `12b9bd580198` | `00d9640abc78` | 1306 | 12,037,938 | 3.01M | window+ancestry verified; no in-repo regression test (fix is a revert); repro needs pytest-xdist, so test oracle is weak; SHA oracle still exact |
| BZ-06 | pytest-dev/pytest | Python | [#14683](https://github.com/pytest-dev/pytest/issues/14683) | `46478fad5377` | `ac40b39e12c8` | 763 | 12,034,752 | 3.01M | verified (intro~1 pass; intro errors at setup; pre fails) |
| BZ-07 | pallets/click | Python | [#2939](https://github.com/pallets/click/issues/2939) | `262bdf02288d` | `93c6966eb3a5` | 2667 | 7,137,839 | 1.78M | verified with standalone snippet |
| BZ-08 | pallets/jinja | Python | [#1521](https://github.com/pallets/jinja/issues/1521) | `60293416db69` | `9b96b4817a61` | 2320 | 12,014,387 | 3.00M | verified with standalone snippet (needs markupsafe) |
| BZ-09 | pallets/flask | Python | [#3557](https://github.com/pallets/flask/issues/3557) | `e6178fe489b7` | `7ba35c4d4fe9` | 3946 | 10,616,517 | 2.65M | window+ancestry verified; test cmd needs a 2020 era env (Python 3.8, Werkzeug 1.x) |
| BZ-10 | Textualize/rich | Python | [#3569](https://github.com/Textualize/rich/issues/3569) | `7a38204cb51d` | `30e5ed61a606` | 1437 | 12,061,939 | 3.02M | verified with standalone snippet |
| BZ-12 | curl/curl | C | [#16692](https://github.com/curl/curl/issues/16692) | `597ee915c4c6` | `5a26b901d47f` | 1548 | 12,002,209 | 3.00M | SHA chain verified; test cmd NOT run (needs C build) |
| BZ-13 | curl/curl | C | [#23658](https://github.com/curl/curl/issues/23658) | `04afd160767d` | `a7023cafb891` | 1418 | 11,612,406 | 2.90M | SHA chain verified; test cmd NOT run (needs C build) |
| BZ-14 | curl/curl | C | [#15511](https://github.com/curl/curl/issues/15511) | `30da1f5974d3` | `878bc429f26c` | 1402 | 12,001,272 | 3.00M | SHA chain verified; test cmd NOT run (needs C build); fix added no test |

## Verification notes

- Every SHA resolved with git rev-parse in full clones under /tmp/bisectzero-work. Every issue URL returned HTTP 200 and was read via gh api.
- pre_report_head_sha = first parent of fix_sha. Checked per row: fix_sha not an ancestor of pre_report_head_sha; bug_introducing_sha is an ancestor of pre_report_head_sha; base_sha is a strict ancestor of bug_introducing_sha; bug_introducing_sha is listed by git rev-list base..pre. Results are in each row under verification.
- bug_introducing_sha source: upstream fix commit or PR text ("Regressed in", "Regression from", "broken by", "reverts commit", "introduced in"). Short SHAs were expanded locally and resolve uniquely.
- Window: base_sha walked back along the first-parent chain of pre_report_head_sha until `git log -p base..pre | wc -c` reached about 12MB (or the nearest first-parent ancestor of the culprit if that alone exceeded it). The bytes/4 column is that planning estimate, not the charged context. On the scored n=3 calls, Savant prompt tokens per case are 977,995 min, 2,809,828 median, and 3,350,769 max.
- Regression tests run on 2026-12-13 (intro~1 PASS, intro FAIL, pre FAIL): BZ-01, BZ-06 (intro errors at setup instead of a clean fail), BZ-07, BZ-08, BZ-10. Others need a pinned older Python env (2020 to 2022 pytest, Flask 1.1) or a C build (curl) and were not executed.
- For rows that overlay a test file from fix_sha, the harness must never show that file to the model.

## Leakage control

- Ran the guard on all 13 rows: zero in-window commit messages mention the culprit SHA, except BZ-06. In-window commit e7c73229 (closes pytest #14533) names 46478fad in its message. Marked tier=reserve in JSON; use as an easy-mode control or swap out.
- BZ-07 (click), BZ-09 (flask), and BZ-13 (curl) were sized from bytes/4 while the windows were cut. The scored prompt counts for those rows are 1,983,358, 3,350,769, and 3,006,053.
- bare_bug_report is rewritten from the issue title and symptom only. Never feed raw issue bodies.
- BZ-08 (jinja #1521): the raw issue body names the culprit commit.
- BZ-11 (curl #15734): the reporter guessed a wrong commit (3b43a05e). Good decoy, but keep it out of input.
- BZ-12 (curl #16692) is an umbrella issue for several Debian CI regressions; bare report narrows to the high byte cookie case.
- BZ-13 (curl #23658): raw issue quotes the urlapi.c code; bare report keeps only the CLI symptom.
- Final guard for Turing: `git log base..pre --format=%B | grep -ci <intro first 7 chars>` should be 0 per row.

## Dropped during verification

- pytest aac5d5d0 (faulthandler, culprit 762bb615): no pytest issue, only an xdist PR.
- pytest 3a85b5ea (revert of d56b1af5) and cf4495ff (culprit c4b9b14a): no user-facing issue.
- curl 19d64152 and 5b6d3291: closed by PR only, no issue.
- BZ-11 curl 04394991 (_netrc fallback, issue #15734): the culprit SHA cited upstream (05977f4f75fd08837a877) does not exist in curl/curl (git and GitHub API both 422). Dropped; ID left vacant.
- pytest 0e0275d8: maintainer wrote "probably regressed in", not exact.
