# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target, label dating and a two-segment allocation. The [second lesson](docs/learning/02-forecast-evaluation.md) fixes the forecast horizon and scores carry-forward. The [third lesson](docs/learning/03-ridge-regression.md) fits ridge regression and compares it with carry-forward. The [fourth lesson](docs/learning/04-gradient-boosting.md) adds gradient boosting and system-wide features. The [fifth lesson](docs/learning/05-component-forecasts.md) forecasts overdue and gross balances separately. The [sixth lesson](docs/learning/06-archived-releases.md) reruns the comparison on the values the SFC first published. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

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

## Done — gradient boosting against carry-forward and ridge

`python3 scripts/boosting.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz` fits gradient-boosted regression trees at each of the 103 decision dates. It also refits ridge with two system-wide features and scores carry-forward, ridge, ridge + system and boosting on the same pairs. It covers both targets, lags 2, 3 and 4, both panels and each segment. A sensitivity run on the primary configuration halves and doubles the minimum leaf weight. Results are recorded in [docs/boosting-2026-12-03.json](docs/boosting-2026-12-03.json). The run took 13 minutes on 18 cores. [Lesson 4](docs/learning/04-gradient-boosting.md) derives the split gain and the effect of shrinkage, checks one split and one boosting step by hand, and reads the results.

- **Design.** Same change target, weights, inner calendar split and pairs as ridge. The system features are the exposure-weighted change in the arrears ratio over 1 and 3 report months, across all banks and segments with valid reports in both months. They are public with the origin month (`system_changes` in `scripts/ridge.py`). Boosting starts from zero, which is carry-forward. Validation scores every path after each tree for depths 1–3 and rates 0.05 and 0.2, up to 200 trees. Ties go to fewer trees, so zero trees wins unless validation improves. Validation forecasts are clipped like test forecasts. The minimum leaf weight is one origin month of exposure. Candidate thresholds are up to 31 quantiles of the fitting months.
- **Dependency.** Standard library only. Histograms over binned features keep a tree at 5–9 ms, and `concurrent.futures` runs the twelve configurations in parallel. This keeps the plain-Python setup and avoids pinning numpy or a boosting library.
- **Result.** Boosting does not beat carry-forward or ridge on the primary target. At lag 3 on the full panel its exposure RMSE is 1.347, against 1.329 and 1.339. It is behind both at every lag. It is the most conservative model, with an exposure shortfall of 0.361 against 0.387 for carry-forward. Its only lead is the lag-2 nowcast, 0.823 against 0.827.
- **The 2021–2022 window.** Boosting is worse than carry-forward on all six window dates at lag 3, as ridge was. It loses less than ridge on four of them. Summed over the window, its excess squared error is 1.80 pp² against 2.19 for ridge at lag 3, 0.51 against 1.24 at lag 2, and 4.90 against 2.60 at lag 4. Trees cannot extrapolate, but they repeated the rises of 2020–2021.
- **System features.** They help ridge slightly on the primary target at every lag, by −0.005 to −0.006 pp² per date, and cut its window excess at lag 3 from 2.19 to 1.79. Ridge + system ties carry-forward at lag 2 (1.2312 against 1.2313) but still trails at lags 3 and 4. Boosting gives them 9% of its split gain on the primary target and 19% on the nowcast.
- **Sensitivity.** With minimum leaf weights of 0.5 and 2, exposure RMSE is 1.344 and 1.342. Neither reaches carry-forward.
- **Checks.** Fourteen boosting tests cover the system feature and its release date, thresholds, the hand example, the second step, the minimum leaf weight, zero trees, selection with and without signal, and the history gap. A fast test refits two window dates against the recorded values. Another checks that carry-forward and ridge rows equal the ridge results. `FULL_REGENERATION=1` regenerates the whole file; it passed in 13 minutes on 2026-12-03.

The [paired system-feature experiment](docs/boosting-system-ablation.json) independently refits both boosting variants on the 103 primary dates. With the two system changes, exposure RMSE falls from 1.3495 to 1.3465 points, improving on every date in the six-month reversal window. Carry-forward remains at 1.3286. The README includes the command. The default suite also checks the primary feature sets share the same training rows and reproduces both variants on two reversal dates.

## Done — separate forecasts of overdue and gross balances

[Lesson 5](docs/learning/05-component-forecasts.md) derives the component identity, explains why conditional means need not recombine to the mean ratio, and checks the calculation on Bancolombia pymes. Run `python3 scripts/components.py data/reference/*.gz > /tmp/components.json` and compare the output with [the frozen report](docs/components-2026-12-03.json). All 12 configurations include all segments pooled and individually. The report records every dated variant choice, the fitted penalties, the validation interval and losses when sufficient history exists.

At each decision the selector chooses among carry-forward, overdue only, gross only and both using inner validation loss on the clipped ratio. The fixed gross-only variant achieved lower exposure RMSE than carry-forward at every primary lag on this vintage, but it was identified retrospectively. The dated selector loses to carry-forward on the full panel at all three lags. At lag 3 the selector chose both components at all six reversal dates. Gross only raises the full-period exposure shortfall to 0.407 pp from 0.387 for carry-forward. Keep carry-forward as the primary comparator for the risk-cap decision.

## Done — backtest on the public historical releases

[Lesson 6](docs/learning/06-archived-releases.md) defines vintages, generation dates and information sets, explains the workbook reader and the feasibility rule, traces Bancolombia pymes at 30 September 2021 from the June 2021 workbook to its December 2021 outcome, and includes checks with solutions. The [data notes](docs/data.md#archived-monthly-releases) summarize the archive.

- **Inventory.** [docs/archive-manifest-2026-12-04.json](docs/archive-manifest-2026-12-04.json) pins 104 monthly workbooks (January 2015 to August 2023; 35 `.xls`, 69 `.xlsx`; 33.8 MB) with URL, size, SHA-256, retrieval time and the generation stamp in cell B5. It records the 31 older links not used and the Wayback evidence: 58 captures are byte-identical to the downloads, but most date from October 2022. No workbook after August 2023 is listed. The 2015–2016 workbooks were all regenerated on 2017-02-22. From 2017 the median generation delay is 55 days (35–206), and nine months exceed the three-month lag.
- **Reconstruction.** `python3 scripts/archives.py replay` downloads the workbooks once into the ignored `data/raw/sfc-archive/`, verifies every SHA-256, extracts 6,953 bank–segment–month records and compares the panel digest with the manifest (`d600e3c7…`, matched on 2026-12-04 in five seconds from the cache). `scripts/xls.py` reads the legacy BIFF8 files with the standard library. Each extraction reproduces the workbook's own *Indicador por Mora* within $10^{-6}$ bp in 99 workbooks and within 0.96 bp in the other five. The July and August 2023 sums equal the earlier reconciliation within COP 0.01. The committed [archive panel](data/reference/archive-panel-2026-12-04.json.gz) makes the backtest run offline.
- **Revisions.** 292 cells (4.2%) differ from the December 2026 snapshot by more than COP 1, and the 268 that moved the ratio by more than 1 bp moved it by a median of 39 bp. Four banks account for 257 of them. Five snapshot cells have no archived counterpart.
- **Backtest.** `python3 scripts/realtime.py "$snapshot"` (six minutes) refits carry-forward, direct ridge, boosting, gross only and the dated selector on revised and on archived inputs, crosses both with revised and first-release truth, and scores them on matched pairs with revised origin weights. A date counts only if every archived month up to the lag was generated by then (δ = 0 days) or a month before (δ = 31 days, sensitivity). Results are in [docs/realtime-2026-12-04.json](docs/realtime-2026-12-04.json). Primary target, lag 3, δ = 0, revised truth, 56 dates and 3,746 pairs: carry-forward goes from 1.4806 to 1.5163 exposure RMSE, gross only from 1.4741 to 1.5059, ridge from 1.4966 to 1.5243, boosting from 1.5118 to 1.5442 and the selector from 1.4956 to 1.5229. Archived inputs cost every model 0.08–0.11 pp² per date. The ranking is unchanged at every lag, delay and truth. The selector still trails carry-forward.
- **Coverage gaps.** Lag 2 is never feasible at δ = 31. Lag 3 fails on 10 of 66 candidate dates at δ = 0 (most of 2020) and 28 at δ = 31. Decisions from June 2023 to June 2026 have no archived outcome.
- **Checks.** Thirteen new tests cover RK numbers, a string split across a CONTINUE record, the manifest, the published-indicator checks, the 2023 reconciliation, month-label rejection, the feasibility rule, the candidate window, recorded revisions, matched pairs, and a perturbation of October 2021 that leaves every model's 31 December 2021 forecast unchanged. `components.run_config` now calls a reusable `components.forecasts`; its recorded output is byte-identical. With `FULL_REGENERATION=1` the backtest regenerated the recorded file exactly on 2026-12-04, in 5.5 minutes on 18 cores.

## Next — calibrate the optimizer from public data

Build dated, real inputs for the allocation model in lesson 1, using the sources listed under "Real-data principle".

- Write a reproducible fetch with pinned snapshots, retrieval dates and SHA-256 for the SFC lending rates (`w9zh-vetq`), the CUIF statements (`mxk5-ce6w`) and deposit rates (`axk9-g2nh`), with an offline replay and tests on the parsing logic.
- For each segment and month, derive the lending rate, the funding cost per bank, the expected loss from provisions and write-offs, and the starting mix from the SFC panel. Give the unit, horizon, aggregation and public source of each, and the date each became public.
- Document the mapping from company size (grande, mediana, pequeña, micro) to corporativo, empresarial and pymes as an analytical decision, with a sensitivity check on at least one alternative mapping.
- Set candidate risk caps from the historical distribution of arrears ratios, using only data public at each decision date.
- Add a lesson that derives the per-peso margin from these inputs, reworks the lesson 1 allocation example with real numbers, and includes a check with its solution.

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

1. **Optimize.** Use the calibrated inputs, not synthetic margins. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits. Flag changes in compliance under a frozen-denominator sensitivity and explain its limits as a counterfactual.
2. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
3. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. It runs 77 tests in about 50 seconds (75 pass, 2 skipped on 2026-12-04). The skipped tests regenerate the full boosting and archived-release results only when `FULL_REGENERATION=1` is set. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.

`python3 scripts/archives.py replay` downloads 33.8 MB of archived SFC workbooks once into the ignored `data/raw/sfc-archive/`; the tests and the backtest read the committed panel and need no network. The calibration task queries three more datos.gov.co datasets and needs network access.
