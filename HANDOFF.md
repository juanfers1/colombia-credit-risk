# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The exact published arrears series and the treatment of revisions still need reconciliation.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target and a two-segment allocation. Read it before reconciling the published figures.

## Next — reproduce and reconcile the modeling dataset

**Start here.** Run the two README commands. Extend the public SFC extraction to save the chosen segments' gross and current balances with their bank codes and month-ends. Write raw snapshots under ignored data/raw/ and commit the retrieval command, as-of date, query and content hash in a small manifest.

**Done when**

- A clean checkout can regenerate the table with one documented command. The key is unique, balances have documented units, and missing months stay missing.
- The output reports the 2015-01 to 2026-09 counts in docs/data.md, or explains any change caused by a source revision. It compares the full panel with the 18-code complete panel.
- The arrears definition and the segment definitions are checked against SFC documentation. For at least two dates, compare a ratio of summed balances with a published aggregate of matching scope. Record the source, filters, actual values and difference. If a comparable official aggregate cannot be found, document that limitation and leave reconciliation open.
- Extend the measurement lesson with the sourced segment definitions, field-level reconciliation and a worked calculation from the frozen public snapshot.
- Tests cover total/subtotal selection, zero or missing balances, and exact calendar joins. Record which checks passed here.

## Following milestones

1. **Forecast.** Implement carry-forward first, then regularized regression and gradient boosting. Use expanding calendar splits with a three-month label-maturity gap and publication lags. Report error and underprediction by segment on the same dates.
2. **Optimize.** Fix a synthetic starting mix, margins, scenario coefficients and concentration bounds. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits.
3. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
4. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.
