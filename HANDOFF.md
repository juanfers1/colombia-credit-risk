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

## Next — demonstrate

Publish a reproducible local demo: a chart of the risk limit against the margin, for carry-forward and the buffered policies of lesson 9 over the 45 decisions, and the Spanish assistant answering a few of the committee questions through the rule-based pipeline.

**Acceptance criteria.**
- One command builds the demo offline from committed files. It needs no model, network or credentials, and it writes a static HTML page under `docs/demo/`.
- The chart plots breaches against mean quarterly margin for each policy in findings section 2. Every point is read from `docs/allocations-matched-2026-12-07.json`, and a test checks the plotted values against that file.
- The assistant part shows at least three questions with their validated scenario and the rule-based answer. It shows at least one question from the second author that the rules get wrong, with the hybrid's answer from the recorded run. It labels which pipeline produced each answer.
- A lesson or a section of the guide explains how to read the chart: what moves along each axis, and why perfect foresight is not the top right corner. The full suite passes.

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

None queued after the demo. Candidates: a third question set for a fair rerun of the language model, and extending the decisions past June 2026 as the SFC publishes.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. It runs 213 tests in about 110 seconds (207 pass, 6 skipped on 2026-12-12, also with `HTTP_PROXY` set). The skipped tests regenerate the full boosting, archived-release, allocation (both product scopes), bridge and ISE extract results only when `FULL_REGENERATION=1` is set. On 2026-12-07 `FULL_REGENERATION=1 python3 -m unittest tests.test_allocation tests.test_bridge tests.test_calibration` passed 46 tests in about ten minutes. The networked coverage command needs access to datos.gov.co. No private data or previous chat history is required. The language-model tests read the recorded run in `docs/` and need no model, credentials or network.

`python3 scripts/archives.py replay` downloads 33.8 MB of archived SFC workbooks once into the ignored `data/raw/sfc-archive/`; the tests and the backtest read the committed panel and need no network. `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` reads the BIS policy rate from the committed `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz`, downloads DANE's ISE archive (396 files) once into the ignored `data/raw/ise-archive/`, then rebuilds the committed extract from the pinned files; DANE needs TLS 1.3, which the fetcher reaches through the system curl. `python3 scripts/calibration_fetch.py` queries three datos.gov.co datasets and needs network access; answers are cached under the ignored `data/raw/calibration-cache/`, and the committed snapshot makes everything else offline.
