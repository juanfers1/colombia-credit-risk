# Colombian commercial credit-risk simulator

Can a three-month delinquency forecast improve the allocation of a hypothetical Colombian commercial loan portfolio? Compare the same linear program under a carry-forward forecast and a learned forecast. Evaluate both decisions against subsequently observed portfolio-level arrears. A Spanish-language assistant will run scenarios and explain the solver's results.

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
```

These commands run offline from a clean checkout using pinned SFC inputs. The modeling-table command writes the [dated modeling table](docs/data.md#dated-modeling-table) to the ignored data/processed/ folder. To fetch a later vintage, see [the data audit](docs/data.md#replay-from-a-clean-checkout). The forecast commands score the [carry-forward baseline](docs/learning/02-forecast-evaluation.md), [ridge regression](docs/learning/03-ridge-regression.md) and [gradient boosting](docs/learning/04-gradient-boosting.md) and print the results recorded in docs/. The [component forecast lesson](docs/learning/05-component-forecasts.md) tests whether forecasting gross loan growth can improve the ratio even when the model misses overdue pesos. The dated component selector trails carry-forward on the full panel at all three primary lags. The next milestone replays historical SFC releases before the optimizer and language assistant are built.

The intended development machine is an Apple Silicon Mac with 64 GB of memory. The bootstrap uses the Python standard library. The numerical pipeline should remain runnable without a model-provider account.
