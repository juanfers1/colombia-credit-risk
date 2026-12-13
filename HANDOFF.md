# Project handoff

## Current state

[docs/findings.md](docs/findings.md) states what the project has found, in one page. The [learning guide](docs/learning/README.md) holds the thirteen lessons. Each finished milestone below is one line. Its full handoff notes (commands, results, review fixes) are in git: `git show 7ddca20:HANDOFF.md` is the last version that kept them.

## Done

1. Dated modeling table and data audit. [Lesson 1](docs/learning/01-balances-to-decisions.md), [data audit](docs/data.md).
2. Horizon (three months, three-month publication lag) and carry-forward baseline. [Lesson 2](docs/learning/02-forecast-evaluation.md).
3. Ridge regression: does not beat carry-forward. [Lesson 3](docs/learning/03-ridge-regression.md).
4. Gradient boosting and system features: does not beat carry-forward. [Lesson 4](docs/learning/04-gradient-boosting.md).
5. Separate forecasts of overdue and gross balances: the dated selector trails carry-forward. [Lesson 5](docs/learning/05-component-forecasts.md).
6. Backtest on the 104 archived SFC releases: every model worse, same ranking. [Lesson 6](docs/learning/06-archived-releases.md).
7. Public calibration of rates, funding, expected loss and caps. [Lesson 7](docs/learning/07-calibration.md).
8. Allocations at 45 decisions, scored on realized arrears. [Lesson 8](docs/learning/08-allocations.md).
9. Decision-date plans and buffered carry-forward: the median buffer matches boosting. [Lesson 9](docs/learning/09-buffered-benchmark.md).
10. Formato 88 bridge: fails, and found overdrafts in the rates; lessons 7–9 now leave overdrafts and business cards out. [Lesson 10](docs/learning/10-bridging-sources.md).
11. Rule-based Spanish assistant. [Lesson 11](docs/learning/11-spanish-assistant.md).
12. Backward two-segment experiment: closed, no public source splits arrears by credit type. [Lesson 10, section 8](docs/learning/10-bridging-sources.md#8-closing-the-backward-extension).
13. Policy rate and first-published ISE as predictors: the gain is mostly the heavier penalty, and the allocation breaches more. [Lesson 12](docs/learning/12-macro-predictors.md).
14. A local language model scored on the 50 questions: on the second author's 20 it answers 18 as asked against the rules' 9 (sign test $p = 0.0039$), with two silent wrong answers on the project's own questions and unverifiable text in 10 of 30 explanations. [Lesson 13, section 7](docs/learning/13-llm-evaluation.md#7-the-first-recorded-run-qwen4-against-the-rules). How the run was made is below.
15. The hybrid, with the model interpreting and the rules phrasing, scored from the same run: it answers all 20 of the second author's questions as asked (rules 9, sign test $p = 0.00098$) and 28 of the project's 30, losing only the model's two silent wrong answers. A proof in lesson 13 predicted these counts before they were computed. [Lesson 13, section 8](docs/learning/13-llm-evaluation.md#8-the-model-interprets-the-rules-phrase). Review of PR #15 on 2026-12-12 fixed four things. The recorder now bypasses any environment proxy, so its local key cannot leave the machine. The scorer flags malformed scenarios, claims and citations instead of raising. Lesson 13 corrects its accounts of q05, q08, q21 and the four citation mismatches. It also adds the proviso to the claim-coverage argument in section 3.
16. A static demo page, built offline by `python3 scripts/demo.py` into `docs/demo/index.html`. It shows breaches against margin for the six policies of the findings table, with every point checked against `docs/allocations-matched-2026-12-07.json`. It also shows the assistant: four rule-based answers (two answers with their validated scenarios, a refusal and a clarification), plus the second author's s02 with the rules' misreading beside the hybrid's answer. Every answer lists its dated sources. [Lesson 9, section 7](docs/learning/09-buffered-benchmark.md#7-reading-the-demo-chart) explains how to read the chart. It proves that a plan earning more than perfect foresight at a decision breaches there; the test checks this on all 676 such system plans and on every Bancolombia plan. The chart colors were validated in light and dark mode with the dataviz validator, run in a browser page. A review of the PR found that the page dropped the citations, that the median buffer's hover area covered boosting's ring, and that the lesson's worked example mixed rounded and unrounded figures. All three are fixed: the worked table is now at the file's six decimals.
17. Refresh check on 2026-12-13: the SFC has published nothing after September 2026, and a re-fetch of the panel matched the committed snapshot byte for byte, so no month was revised. Results are unchanged. [Data audit, refresh check](docs/data.md#refresh-check-13-december-2026).
18. The analysis window now follows the snapshot. Its newest month sets the complete-panel test, the "beyond snapshot" labels and the last decision date. `LAST_MONTH` is only the default end of a new extraction, and `--through YYYY-MM` extends it. The committed snapshot keeps its window, January 2015 to September 2026, with 103 decisions. The tests that regenerate the committed coverage, modeling-table, baseline, ridge, components and boosting outputs pass unchanged. `tests/test_window.py` checks a shorter real snapshot and a longer synthetic one. An independent review on 2026-12-13 found two gaps in this change, both now fixed. First, a partly published month could still advance the window. The newest month must now keep, in every segment, at least the share of the previous month's gross that the snapshot's worst earlier month kept (99.895% in empresarial, February 2020); otherwise `IncompleteRelease` is raised unless `coverage.EXPLAINED_DROPS` records why. Second, cached downloads could carry a new revision stamp on old rows; the cache is now keyed by `rowsUpdatedAt`. [Data audit, the window follows the snapshot](docs/data.md#the-window-follows-the-snapshot).

## Next — score July–September 2026 once October is published

The check on 2026-12-13 found nothing after September 2026 (Done, item 17). The decisions of July, August and September 2026 need October, November and December 2026, in that order. Score each as its month appears. The catalog last updated on 2026-11-17, with September already present. That suggests October could appear in the second half of December 2026, but this is a guess from one update date, not a published schedule. Rerun the check in the data audit first. If the last month is still September, add one line with the date to the refresh check and stop.

**Acceptance criteria.**
- Save a new snapshot through the newest published month with `python3 scripts/coverage.py --save data/raw --through YYYY-MM`, and commit it with its manifest under `data/reference/`. The analyses read their window from it (item 18). Report any bank that leaves the balanced panel because it lacks a new month. The data audit records the new last month, its retrieval date, and any revision to months already in the panel. Each revised month gives its old and new arrears ratio by segment.
- Score the three pending plans exactly as committed in `pending_plans`; do not re-plan them on revised history. The calibration queries end in August 2026 (`RATE_LAST` in `scripts/calibration_fetch.py`), so new decision dates need a calibration refresh first.
- The forecasts, calibration and allocations are regenerated with the commands in each lesson. The newly scored decisions are reported separately from the 45, so the original results can still be cited.
- The findings page, lesson 9's tables and the demo are updated only if a headline number changes. Each change is stated with its old and new value. `tests.test_demo` keeps checking the demo against the file.

**Independent review of 2026-12-13.** An outside review of the whole project (commit `b3a44ff`) made eight findings. Six were re-checked here and hold. (1) Keeping the latest published system mix breaches 0 times with 1.554171 pp margin, so carry-forward's 29 breaches come from moving on average 49% of the book. (2) Gross-only (1.32427) beats carry-forward (1.32863) in exposure RMSE on the 103 dates, so findings section 1 overstates. (3) With arrears-scaled losses, breaches fall to 7, 2, 3 and 1 and 27 of 45 carry-forward plans are all corporativo. (4) The median buffer ranges from −0.0149 to +0.1063 pp, so "constant" is wrong. (5) An empty explanation with one valid citation passes the phrasing checks on all 10 answerable second-author questions. (6) Lesson 7 calls a convex function concave. Not yet re-checked: the SFC size bands of Formato 453 against Formato 414, the archive replay that changes a p90 breach, and the bounded-mobility experiment. These are queued after the current Next task. The partial-release and cache findings are fixed in item 18.

The language-model work is complete for now. A further model run, or any change to its prompts or to the rule phraser, needs a third question set written and fixed before any pipeline sees it (lesson 13, section 8).

## Real-data principle

Use real public data wherever it exists. A value that must be simulated is calibrated from public data or set by a documented analytical decision, with a sensitivity check; it is never an arbitrary number. Synthetic rows remain acceptable only in unit tests, which check logic and produce no reported result. Sources checked on 2026-12-03:

| Input | Public source | Content |
| --- | --- | --- |
| Lending rates | SFC, *Tasas de interés activas por tipo de crédito – Histórico* ([`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq)) | Average effective rate and amount disbursed by bank, date, credit type (for example "Comercial ordinario"), company size, collateral and term |
| Funding cost | SFC, CUIF financial statements by entity ([`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w)); deposit and money-market rates ([`axk9-g2nh`](https://www.datos.gov.co/d/axk9-g2nh)) | Monthly accounts per bank, for interest expense over interest-bearing liabilities; CDT rates as an alternative |
| Credit losses | CUIF ([`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w)) | Provisions and write-offs per bank |
| Starting mix | The SFC panel already in `data/reference/` | Actual gross balance by segment for a named bank or the system |
| Risk limits | The project's own panel | Historical distribution of arrears ratios, used to calibrate caps |
| Release dates and vintages | 104 archived SFC workbooks for 2015–2023 (33.8 MB), pinned in [the archive manifest](docs/archive-manifest-2026-12-04.json) | Per-month release-date bounds and the values published at the time |

The Banco de la República IBR dataset on datos.gov.co (`ev8i-uzwt`) returned HTTP 403. The CUIF and SFC deposit rates cover funding without it.

## How the 2026-12-12 run was made

The model is `mlx-community/Qwen4-35B-A3B-oQ4e-mtp` at commit `1818a053e7a73515b84be7661dd628c4db7e375f`, from the owner's local copy. It ran on oMLX 0.8.5 on an M5 Max with 64 GB. The weights were loaded through the owner's launcher folder `~/Documents/Qwen4/qwen4-local/model-files`. It links every weight file unchanged and patches only `tokenization_qwen4.py`, so that the `xgrammar` import is optional. The server used the owner's launcher settings, tested on 2026-12-12: 131,072-token context, n-gram table offloaded to SSD, memory guard `balanced`, MTP on. It ran on a private port with its own throwaway key. The recorder sent temperature 0, seed 0, `--max-tokens 16384` and `--reasoning-effort low`, the latter a new recorder option written to the run's settings. The 50 questions took 29 minutes.

```bash
/opt/homebrew/Cellar/omlx/0.8.5/libexec/bin/python3.11 scripts/omlx_launch.py serve --base-path BASE --model-dir BASE/models --port PORT --memory-guard balanced --headless
python3 scripts/llm_record.py --base-url http://127.0.0.1:PORT/v1 --model Qwen4-35B-A3B-oQ4e-mtp --revision mlx-community/Qwen4-35B-A3B-oQ4e-mtp@1818a053e7a73515b84be7661dd628c4db7e375f --api-key-env KEY_VAR --max-tokens 16384 --reasoning-effort low --out docs/llm-run-2026-12-12.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json
python3 scripts/llm_eval.py docs/llm-run-2026-12-12.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json > docs/llm-eval-2026-12-12.json
```

`BASE` holds the model folder link and a `model_settings.json` with the settings above. `tests.test_llm_eval.CommittedRunTests` rescores the committed run offline and checks that it reproduces `docs/llm-eval-2026-12-12.json`.

## Following milestones

After the refresh: a third question set, so that the language model can be rerun fairly. It needs an author who has not seen any of the existing questions.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. It runs 236 tests in about 100 seconds (230 pass, 6 skipped on 2026-12-13). The skipped tests regenerate the full boosting, archived-release, allocation (both product scopes), bridge and ISE extract results only when `FULL_REGENERATION=1` is set. On 2026-12-07 `FULL_REGENERATION=1 python3 -m unittest tests.test_allocation tests.test_bridge tests.test_calibration` passed 46 tests in about ten minutes. The networked coverage command needs access to datos.gov.co. No private data or previous chat history is required. The language-model tests read the recorded run in `docs/` and need no model, credentials or network.

`python3 scripts/archives.py replay` downloads 33.8 MB of archived SFC workbooks once into the ignored `data/raw/sfc-archive/`; the tests and the backtest read the committed panel and need no network. `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` reads the BIS policy rate from the committed `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz`, downloads DANE's ISE archive (396 files) once into the ignored `data/raw/ise-archive/`, then rebuilds the committed extract from the pinned files; DANE needs TLS 1.3, which the fetcher reaches through the system curl. `python3 scripts/calibration_fetch.py` queries three datos.gov.co datasets and needs network access; answers are cached under the ignored `data/raw/calibration-cache/`, and the committed snapshot makes everything else offline.
