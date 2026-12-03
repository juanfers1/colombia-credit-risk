# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target, label dating and a two-segment allocation. The [second lesson](docs/learning/02-forecast-evaluation.md) fixes the forecast horizon and scores carry-forward. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

## Done — dated modeling table

`python3 scripts/modeling_table.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` writes one sorted row per bank, segment and month-end. Each row carries G, C, both overdue numerators, the three-month-and-older balance, the borrower count, the bucket gap in pesos and basis points, validity flags, the exact three-calendar-month label and assumed release dates. The CSV digest `542103f0…` is recorded in [the manifest](docs/modeling-table-2026-12-03.json), and a test regenerates it. Twenty-three offline tests pass. The reporting window (January 2015 to September 2026) is defined once in `scripts/coverage.py` and shared by the extraction query and the table. The definitions, release evidence, panel comparison and limits are in [the data notes](docs/data.md#dated-modeling-table). The [measurement lesson](docs/learning/01-balances-to-decisions.md) dates a real row and adds an exercise on the lag.

- **Primary target:** (G − C)/G, which reproduces the published *Indicador por Mora*. The sensitivity measure is the three-month-and-older bucket share. The 101 bucket exceptions are flagged and kept.
- **Availability:** month *t* is assumed public at the end of month *t* + 3. The evidence is 70 days in both archived workbooks and 48 days on the open-data portal. Sensitivity tables cover lags of 2 and 4 months.
- **Open limitation:** the Formato 453 instructions that assign debtors to corporativo, empresarial and pymes, and the day boundaries of the buckets, were not found. The table uses the source labels only.

## Done — horizon decision and carry-forward baseline

The project scores two targets and treats the first as primary. `forecast_3m` is the ratio three months after the decision date, a label distance of L + 3 report months; the optimizer's risk cap applies at that date. `nowcast` is the ratio at the decision date, L report months away. [Lesson 2](docs/learning/02-forecast-evaluation.md) records the decision, explains the evaluation design, proves the numerator/denominator (Shapley) split and checks one Bancolombia error by hand.

`python3 scripts/baseline.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` scores carry-forward on 103 decision dates (2017-12-31 to 2026-06-30) for both targets, lags 2, 3 and 4, the full and balanced panels and each segment. The output is recorded in [docs/baseline-carry-forward-2026-12-03.json](docs/baseline-carry-forward-2026-12-03.json), and a test regenerates it. `split` trains only on labels public by the decision date, and a test fails if a later label enters. Thirty-three offline tests pass, including one that refuses a lag different from the one the table was built with.

Primary target, lag 3, full panel: exposure RMSE 1.33 points, portfolio RMSE 0.44 points, 43.4% of pairs underpredicted, exposure-weighted shortfall 0.39 points. Most of the squared error comes from changes in overdue pesos, while balance growth explains the small average fall in the ratio.

## Next — ridge regression against carry-forward

**Start here.** Fit a regularized linear model on the same splits and score it on exactly the pairs carry-forward is scored on, for both targets. Predict the change in the ratio from the newest public report, so a zero prediction reproduces carry-forward.

**Done when**

- Features use only rows with `available_on` ≤ decision date: for example the newest ratio, its changes over 1, 3 and 6 report months, gross-balance growth and segment indicators. A test shows that a feature from an unpublished month raises an error.
- The model is refit at each decision date on `usable_for_training` pairs, with the penalty chosen by an inner calendar split that is also restricted to public labels. Record the implementation: the standard library solving the normal equations, or an explicitly added dependency.
- The results report the same metrics as the baseline JSON, plus the paired difference from carry-forward per decision date and the share of dates on which ridge wins, for the full and balanced panels and lags 2, 3 and 4.
- A lesson derives the ridge solution and explains why the penalty shrinks toward carry-forward, with a hand-solvable example and a check with its solution.

## Following milestones

1. **Forecast.** After ridge regression, add gradient boosting. Use expanding calendar splits with a three-month label-maturity gap and publication lags. Report equal-pair and origin-exposure-weighted error, underprediction, and numerator/denominator attribution on the same dates. Compare direct ratio forecasts with separate balance forecasts.
2. **Optimize.** Fix a synthetic starting mix, margins, scenario coefficients and concentration bounds. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits. Flag changes in compliance under a frozen-denominator sensitivity and explain its limits as a counterfactual.
3. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
4. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.

Optional evidence: the SFC page lists about 100 more archived monthly workbooks (2015–2023). Their internal last-modified times would give a release-date lower bound for each month, replacing the single assumed lag. Downloading them takes about 27 MB.
