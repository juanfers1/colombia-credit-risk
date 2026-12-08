# Colombian commercial credit-risk simulator

Can a three-month delinquency forecast improve the allocation of a hypothetical Colombian commercial loan portfolio? Compare the same linear program under a carry-forward forecast and a learned forecast. Evaluate both decisions against subsequently observed portfolio-level arrears. A Spanish-language assistant runs scenarios and explains the solver's results, with checks that every number comes from the solver and every citation from a dated public source.

This is independent personal research using public Colombian data. The portfolio, margins, funding costs and risk limits are simulation assumptions. No customer records or internal bank materials belong here.

## Learn the methods

Start with the [worked lesson](docs/learning/01-balances-to-decisions.md) and the [learning guide](docs/learning/README.md). Each milestone couples implementation with financial definitions, derivations, assumptions and exercises for a computer scientist.

## Resume in any coding tool

Open this checkout, read [AGENTS.md](AGENTS.md) and [HANDOFF.md](HANDOFF.md), then take the task marked **Next**. Claude Code and Gemini CLI have entry files pointing to the same instructions. For a web chat, give the session access to this private repository or attach the current checkout.

Suggested prompt: “Read AGENTS.md and HANDOFF.md. Complete the Next task, run its checks, and update the handoff with the evidence and next step.”

## Run the current code

From the repository root, using Python 3.9+ and Git:

```sh
python3 -m unittest discover -s tests -v
snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
python3 scripts/coverage.py --replay "$snapshot"
python3 scripts/compare_archives.py "$snapshot"
python3 scripts/modeling_table.py "$snapshot"
python3 scripts/baseline.py "$snapshot"
python3 scripts/ridge.py "$snapshot"
python3 scripts/components.py "$snapshot"
python3 scripts/boosting.py "$snapshot"   # several minutes; uses every core
python3 scripts/boosting.py "$snapshot" --primary-ablation --workers 10
python3 scripts/archives.py replay        # downloads 34 MB of SFC workbooks once
python3 scripts/realtime.py "$snapshot"   # about six minutes; uses every core
python3 scripts/calibration.py data/reference/calibration-17e9e8d16307.json.gz "$snapshot"   # add --products all_products for the sensitivity
python3 scripts/allocation.py "$snapshot"   # about five minutes; --calibration docs/calibration-2026-12-05.json for all products
python3 scripts/bridge.py data/reference/bridge-5f17716a9bbb.json.gz
python3 scripts/assistant_eval.py > docs/assistant-eval-2026-12-07.json
python3 scripts/macro_eval.py "$snapshot" > docs/macro-predictors-2026-12-07.json
python3 scripts/macro_eval.py "$snapshot" --allocation > docs/macro-allocation-2026-12-07.json
```

These commands run offline from a clean checkout using pinned SFC inputs. The exception is the archive replay, which downloads each workbook once into the ignored data/raw/ folder and verifies its SHA-256; the extracted panel it reproduces is committed, so the backtest runs offline. The modeling-table command writes the [dated modeling table](docs/data.md#dated-modeling-table) to the ignored data/processed/ folder. To fetch a later vintage, see [the data audit](docs/data.md#replay-from-a-clean-checkout). The forecast commands score the [carry-forward baseline](docs/learning/02-forecast-evaluation.md), [ridge regression](docs/learning/03-ridge-regression.md) and [gradient boosting](docs/learning/04-gradient-boosting.md) and print the results recorded in docs/. The [component forecast lesson](docs/learning/05-component-forecasts.md) tests whether forecasting gross loan growth can improve the ratio even when the model misses overdue pesos. The dated component selector trails carry-forward on the full panel at all three primary lags. The [archived-release lesson](docs/learning/06-archived-releases.md) reruns the comparison on the values the SFC first published: every model gets worse, and the ranking does not change. The [calibration lesson](docs/learning/07-calibration.md) builds dated lending rates, funding costs, expected losses and arrears caps from public SFC data and solves the allocation with them. Its primary lending rates leave out overdrafts and business credit cards, which price revolving drawings; the all-products results are kept as a sensitivity. `python3 scripts/calibration_fetch.py` refetches those sources (network). The [allocation lesson](docs/learning/08-allocations.md) solves the allocation with each forecast at 45 dated decisions and scores the plans on realized arrears. Ridge, boosting and the selector breach the cap somewhat less often than carry-forward (25–28 against 29 of 45 at the 75th-percentile cap), for slightly less margin, and none approaches perfect foresight. The [buffered-benchmark lesson](docs/learning/09-buffered-benchmark.md) makes every plan computable at its decision and shows that carry-forward plus the median of its own past errors matches boosting. The [bridging lesson](docs/learning/10-bridging-sources.md) tests whether the SFC's Formato 88 rate history, which has no company size, can extend the decisions backward. It cannot: size-free margins change a quarter of the breaches. It also finds that the current commercial rates include overdrafts, which Formato 88 kept apart and which raised lesson 7's margins; lessons 7–9 now leave them out. `python3 scripts/bridge_fetch.py` refetches its sources (network). Its last section closes the backward extension: no public source splits commercial arrears into Formato 88's credit types, and `python3 scripts/credit_type_audit.py docs/credit-type-audit-2026-12-07.json` records that audit (network). The [Spanish assistant lesson](docs/learning/11-spanish-assistant.md) maps a committee question to a validated scenario, reruns the solver and explains the result in Spanish without a language model. It answers or correctly refuses all 20 development and 10 held-out fixture questions, and every number and citation in its answers passes the faithfulness and attribution checks. `python3 scripts/sources_fetch.py docs/sources-2026-12-07.json` repins its source registry (network). The [macroeconomic-predictor lesson](docs/learning/12-macro-predictors.md) adds Banco de la República's policy-rate change and DANE's activity index, each value dated by its publication and taken as first published, to ridge. They lower its squared error, mostly in the 2021–2022 reversal, but about 93% of that window gain comes back when ridge without them is refit at the heavier penalties validation chose with them. They do not predict overdue pesos better than carry-forward; the rate's coefficient has the opposite sign to the mechanism, and the allocation breaches the cap more often (31 against 25 for boosting). `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` rebuilds the extract from those pinned sources; the policy-rate file is committed, and DANE's releases download once into data/raw/.

The intended development machine is an Apple Silicon Mac with 64 GB of memory. The bootstrap uses the Python standard library. The numerical pipeline should remain runnable without a model-provider account.
