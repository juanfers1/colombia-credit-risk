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

## Next — score a language-model interpreter and phraser

Lesson 11's rules interpret their own 30 questions correctly but only 9 of a second author's 20, and answer 9 others as a different question. Score a local language model on the same 50 questions, through the same validation and solver, without making it a dependency of the tests.

**Acceptance criteria.**
- One recorded run under `docs/llm-run-YYYY-MM-DD.json`, with model, weights revision, date, prompts and raw replies, made by `scripts/llm_record.py`.
- `docs/llm-eval-YYYY-MM-DD.json` from `scripts/llm_eval.py`, with the language model and the rules side by side, per split. The headline scores are `end_to_end` and `silent_wrong`. The paired comparison on the second author's questions uses the exact sign test of lesson 13, section 4.
- Lesson 13 gets a results section. It reports the first scoring as is, quotes every silent wrong answer, and sets the score against section 5's 9 of 20.
- Tests rescore the committed run and assert its summary. The full suite passes.

**Done ([lesson 13](docs/learning/13-llm-evaluation.md), sections 1–6; [tests](tests/test_llm_eval.py)).**
- The claim check.
- The scorer with `end_to_end` and `silent_wrong`.
- Sanity tests: the expected answers score every question, and answers that ignore the question score at most 3 of 30.
- The recorder, tested against a stub server.
- The second author's 20 questions. The expected answers were confirmed by the owner on 2026-12-08 and are not to be edited. The author is Gemini, a language model, not a person.

**Waiting on the owner: start the model and record it.** The owner chose `mlx-community/Qwen4-35B-A3B-oQ4e-mtp`, revision `1818a053e7a73515b84be7661dd628c4db7e375f`, 33 GB at `~/.omlx/models/mlx-community/`. Only oMLX 0.8.5 serves its architecture, and it needs three things:
- `scripts/omlx_launch.py` fixes oMLX's FastAPI–OpenTelemetry mismatch, which otherwise returns HTTP 500 on every request.
- The memory guard must be set to `balanced`.
- The model runs Python code from its repository (`trust_remote_code`). That is the owner's decision, and the owner's setup at `~/Documents/Qwen4/qwen4-local/mtp` allows it. The recorder reads that setup's local key from the environment variable named by `--api-key-env` and never records it.

```bash
/opt/homebrew/Cellar/omlx/0.8.5/libexec/bin/python3.11 scripts/omlx_launch.py serve --base-path ~/Documents/Qwen4/qwen4-local/mtp --port 8916 --memory-guard balanced --headless
python3 scripts/llm_record.py --base-url http://127.0.0.1:8916/v1 --model Qwen4-35B-A3B-oQ4e-mtp --revision mlx-community/Qwen4-35B-A3B-oQ4e-mtp@1818a053e7a73515b84be7661dd628c4db7e375f --api-key-env OMLX_API_KEY --out docs/llm-run-YYYY-MM-DD.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json
python3 scripts/llm_eval.py docs/llm-run-YYYY-MM-DD.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json > docs/llm-eval-YYYY-MM-DD.json
```

Do not tune the rule-based interpreter on the second author's questions. That would turn them into development questions. A third, unseen set would then be needed to compare the two pipelines.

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

## Following milestones

1. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. It runs 205 tests in about 100 seconds (199 pass, 6 skipped on 2026-12-12). The skipped tests regenerate the full boosting, archived-release, allocation (both product scopes), bridge and ISE extract results only when `FULL_REGENERATION=1` is set. On 2026-12-07 `FULL_REGENERATION=1 python3 -m unittest tests.test_allocation tests.test_bridge tests.test_calibration` passed 46 tests in about ten minutes. The networked coverage command needs access to datos.gov.co. No private data or previous chat history is required. The next task needs one recorded language-model run; the tests that score it read the recorded files and need no credentials or network.

`python3 scripts/archives.py replay` downloads 33.8 MB of archived SFC workbooks once into the ignored `data/raw/sfc-archive/`; the tests and the backtest read the committed panel and need no network. `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` reads the BIS policy rate from the committed `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz`, downloads DANE's ISE archive (396 files) once into the ignored `data/raw/ise-archive/`, then rebuilds the committed extract from the pinned files; DANE needs TLS 1.3, which the fetcher reaches through the system curl. `python3 scripts/calibration_fetch.py` queries three datos.gov.co datasets and needs network access; answers are cached under the ignored `data/raw/calibration-cache/`, and the committed snapshot makes everything else offline.
