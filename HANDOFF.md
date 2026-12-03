# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target, label dating and a two-segment allocation. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

## Done — dated modeling table

`python3 scripts/modeling_table.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` writes one sorted row per bank, segment and month-end. Each row carries G, C, both overdue numerators, the three-month-and-older balance, the borrower count, the bucket gap in pesos and basis points, validity flags, the exact three-calendar-month label and assumed release dates. The CSV digest `542103f0…` is recorded in [the manifest](docs/modeling-table-2026-12-03.json), and a test regenerates it. Twenty-three offline tests pass. The reporting window (January 2015 to September 2026) is defined once in `scripts/coverage.py` and shared by the extraction query and the table. The definitions, release evidence, panel comparison and limits are in [the data notes](docs/data.md#dated-modeling-table). The [measurement lesson](docs/learning/01-balances-to-decisions.md) dates a real row and adds an exercise on the lag.

- **Primary target:** (G − C)/G, which reproduces the published *Indicador por Mora*. The sensitivity measure is the three-month-and-older bucket share. The 101 bucket exceptions are flagged and kept.
- **Availability:** month *t* is assumed public at the end of month *t* + 3. The evidence is 70 days in both archived workbooks and 48 days on the open-data portal. Sensitivity tables cover lags of 2 and 4 months.
- **Open limitation:** the Formato 453 instructions that assign debtors to corporativo, empresarial and pymes, and the day boundaries of the buckets, were not found. The table uses the source labels only.

## Next — fix the horizon and build the carry-forward baseline

**Start here.** Under the three-month lag, the newest report at decision date *d* is month *d* − 3, so the current three-report-month target is the month-end *d* itself: a nowcast. Decide whether the project forecasts that nowcast, three months beyond *d* (a six-report-month target), or both, and record the reason in the lesson. Then implement carry-forward on the dated table.

**Done when**

- The horizon decision and the resulting target month are stated for a worked decision date, in report months and calendar days.
- Expanding calendar splits use only rows with `available_on` ≤ origin as features and `usable_for_training` labels. A test fails if a label released after the origin enters training.
- Carry-forward is scored on the same evaluation dates with equal-pair and origin-exposure-weighted squared error, underprediction and the numerator/denominator split, for the full and balanced panels. Results for lags 2, 3 and 4 are reported.
- The lesson explains the evaluation design and gives one hand-checkable carry-forward error from the table.

## Following milestones

1. **Forecast.** After the carry-forward baseline, add regularized regression and gradient boosting. Use expanding calendar splits with a three-month label-maturity gap and publication lags. Report equal-pair and origin-exposure-weighted error, underprediction, and numerator/denominator attribution on the same dates. Compare direct ratio forecasts with separate balance forecasts.
2. **Optimize.** Fix a synthetic starting mix, margins, scenario coefficients and concentration bounds. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits. Flag changes in compliance under a frozen-denominator sensitivity and explain its limits as a counterfactual.
3. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
4. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.

Optional evidence: the SFC page lists about 100 more archived monthly workbooks (2015–2023). Their internal last-modified times would give a release-date lower bound for each month, replacing the single assumed lag. Downloading them takes about 27 MB.
