# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target, label dating and a two-segment allocation. The [second lesson](docs/learning/02-forecast-evaluation.md) fixes the forecast horizon and scores carry-forward. The [third lesson](docs/learning/03-ridge-regression.md) fits ridge regression and compares it with carry-forward. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

## Done — dated modeling table

`python3 scripts/modeling_table.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` writes one sorted row per bank, segment and month-end. Each row carries G, C, both overdue numerators, the three-month-and-older balance, the borrower count, the bucket gap in pesos and basis points, validity flags, the exact three-calendar-month label and assumed release dates. The CSV digest `542103f0…` is recorded in [the manifest](docs/modeling-table-2026-12-03.json), and a test regenerates it. Twenty-three offline tests pass. The reporting window (January 2015 to September 2026) is defined once in `scripts/coverage.py` and shared by the extraction query and the table. The definitions, release evidence, panel comparison and limits are in [the data notes](docs/data.md#dated-modeling-table). The [measurement lesson](docs/learning/01-balances-to-decisions.md) dates a real row and adds an exercise on the lag.

- **Primary target:** (G − C)/G, which reproduces the published *Indicador por Mora*. The sensitivity measure is the three-month-and-older bucket share. The 101 bucket exceptions are flagged and kept.
- **Availability:** month *t* is assumed public at the end of month *t* + 3. The evidence is 70 days in both archived workbooks and 48 days on the open-data portal. Sensitivity tables cover lags of 2 and 4 months.
- **Open limitation:** the Formato 453 instructions that assign debtors to corporativo, empresarial and pymes, and the day boundaries of the buckets, were not found. The table uses the source labels only.

## Done — horizon decision and carry-forward baseline

The project scores two targets and treats the first as primary. `forecast_3m` is the ratio three months after the decision date, a label distance of L + 3 report months; the optimizer's risk cap applies at that date. `nowcast` is the ratio at the decision date, L report months away. [Lesson 2](docs/learning/02-forecast-evaluation.md) records the decision, explains the evaluation design, proves the numerator/denominator (Shapley) split and checks one Bancolombia error by hand.

`python3 scripts/baseline.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` scores carry-forward on 103 decision dates (2017-12-31 to 2026-06-30) for both targets, lags 2, 3 and 4, the full and balanced panels and each segment. The output is recorded in [docs/baseline-carry-forward-2026-12-03.json](docs/baseline-carry-forward-2026-12-03.json), and a test regenerates it. `split` trains only on labels public by the decision date, and a test fails if a later label enters. Thirty-three offline tests pass, including one that refuses a lag different from the one the table was built with.

Primary target, lag 3, full panel: exposure RMSE 1.33 points, portfolio RMSE 0.44 points, 43.4% of pairs underpredicted, exposure-weighted shortfall 0.39 points. Most of the squared error comes from changes in overdue pesos, while balance growth explains the small average fall in the ratio.

## Done — ridge regression against carry-forward

`python3 scripts/ridge.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` refits an exposure-weighted ridge regression at each of the 103 decision dates and scores it on exactly the carry-forward pairs. It covers both targets, lags 2, 3 and 4, the full and balanced panels and each segment. Results are recorded in [docs/ridge-2026-12-03.json](docs/ridge-2026-12-03.json), and a test regenerates them. [Lesson 3](docs/learning/03-ridge-regression.md) derives the solution, proves that the penalty shrinks toward carry-forward, checks a hand example and reads the results. Forty-three offline tests pass.

- **Design.** The model predicts the change in the ratio, so a zero prediction is carry-forward. The intercept is penalized too. Ten features are dated at the origin, and `features` raises an error for any month not yet public. The penalty is chosen on the last 12 training origins, with fitting origins ending h months before validation; the grid includes carry-forward (λ = ∞). It is implemented with the standard library: eleven unknowns, Gaussian elimination, and sums stored per origin month.
- **Result.** Ridge does not beat carry-forward on the primary target. At lag 3 on the full panel its exposure RMSE is 1.339 against 1.329, and its portfolio RMSE is 0.482 against 0.437. It is more conservative, with a mean portfolio error of +0.09 against +0.015 points, and cuts the exposure shortfall from 0.387 to 0.364. On the nowcast the two tie within 0.003 points. Six dates, five of them between September 2021 and February 2022, account for most of ridge's excess error.

## Next — gradient boosting against carry-forward and ridge

**Start here.** Ridge extrapolated the preceding regime. Fit gradient-boosted regression trees on the same change target, features, weights, splits and pairs, and compare them with both earlier models. Add system-wide recent changes (the exposure-weighted change in the system ratio over 1 and 3 report months, public at the origin) as candidate features for every model, and report whether they help ridge as well.

**Done when**

- Boosting uses only public features and labels, with the number of trees, depth and learning rate chosen by the same inner calendar split. A zero-tree model reproduces carry-forward. Record whether it uses the standard library or an explicitly added dependency, and why.
- Results report the same metrics and the paired comparison with carry-forward for both targets, lags 2–4 and both panels, plus a paired comparison with ridge. They also say whether boosting wins in the 2021–2022 window where ridge lost.
- A lesson explains how a regression tree splits, how boosting fits residuals and what shrinkage does, with a hand-solvable example of one split and one boosting step and a check with its solution.

## Real-data principle

Use real public data wherever it exists. A value that must be simulated is calibrated from public data or set by a documented analytical decision, with a sensitivity check; it is never an arbitrary number. Synthetic rows remain acceptable only in unit tests, which check logic and produce no reported result. Sources checked on 2026-12-03:

| Input | Public source | Content |
| --- | --- | --- |
| Lending rates | SFC, *Tasas de interés activas por tipo de crédito – Histórico* ([`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq)) | Average effective rate and amount disbursed by bank, date, credit type (for example "Comercial ordinario"), company size, collateral and term |
| Funding cost | SFC, CUIF financial statements by entity ([`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w)); deposit and money-market rates ([`axk9-g2nh`](https://www.datos.gov.co/d/axk9-g2nh)) | Monthly accounts per bank, for interest expense over interest-bearing liabilities; CDT rates as an alternative |
| Credit losses | CUIF ([`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w)) | Provisions and write-offs per bank |
| Starting mix | The SFC panel already in `data/reference/` | Actual gross balance by segment for a named bank or the system |
| Risk limits | The project's own panel | Historical distribution of arrears ratios, used to calibrate caps |
| Release dates and vintages | About 100 archived SFC workbooks for 2015–2023 (about 27 MB) | Per-month release-date bounds and the values published at the time |

The Banco de la República IBR dataset on datos.gov.co (`ev8i-uzwt`) returned HTTP 403. The CUIF and SFC deposit rates cover funding without it.

## Following milestones

1. **Forecast.** After gradient boosting, compare direct ratio forecasts with separate forecasts of overdue and gross balances. Use expanding calendar splits with a three-month label-maturity gap and publication lags. Report equal-pair and origin-exposure-weighted error, underprediction, and numerator/denominator attribution on the same dates.
2. **Real vintages.** Download the archived monthly workbooks, verify each against a pinned hash, and record per-month release-date bounds and as-published balances. Rerun carry-forward and the learned models on the values available at each decision date, and report the difference from the December 2026 vintage. This replaces the single assumed lag and turns the pseudo-real-time backtest into a real-time one where the archives allow.
3. **Calibrate from public data.** Build dated inputs for the optimizer: lending rates by commercial credit type and company size, funding cost per bank from the CUIF, expected loss from provisions and write-offs, and the starting mix from the SFC panel. Document the mapping from company size (grande, mediana, pequeña, micro) to the corporativo, empresarial and pymes segments as an analytical decision with a sensitivity check, since the SFC does not publish it. Set risk limits from the historical distribution of arrears ratios. Add a real-number version of the lesson 1 allocation example.
4. **Optimize.** Use the calibrated inputs, not synthetic margins. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits. Flag changes in compliance under a frozen-denominator sensitivity and explain its limits as a counterfactual.
5. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
6. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.

The real-vintages milestone downloads about 27 MB of archived SFC workbooks. The calibration milestone queries three more datos.gov.co datasets and needs network access.
