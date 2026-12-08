# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target, label dating and a two-segment allocation. The [second lesson](docs/learning/02-forecast-evaluation.md) fixes the forecast horizon and scores carry-forward. The [third lesson](docs/learning/03-ridge-regression.md) fits ridge regression and compares it with carry-forward. The [fourth lesson](docs/learning/04-gradient-boosting.md) adds gradient boosting and system-wide features. The [fifth lesson](docs/learning/05-component-forecasts.md) forecasts overdue and gross balances separately. The [sixth lesson](docs/learning/06-archived-releases.md) reruns the comparison on the values the SFC first published. The [seventh lesson](docs/learning/07-calibration.md) calibrates the allocation from public rates, funding costs and expected losses. The [eighth lesson](docs/learning/08-allocations.md) solves that allocation with each forecast and scores the plans on realized arrears. The [ninth lesson](docs/learning/09-buffered-benchmark.md) dates every plan at its decision and compares boosting with a buffered carry-forward. The [tenth lesson](docs/learning/10-bridging-sources.md) tests whether the older Formato 88 rates can extend the decisions backward, and finds that the current rates include overdrafts; lessons 7–9 now leave them out, with the all-products results kept as a sensitivity. Its section 8 closes the backward extension: no public source splits commercial arrears by credit type. The [eleventh lesson](docs/learning/11-spanish-assistant.md) answers committee questions in Spanish from a validated scenario and the solver's output, with faithfulness and attribution checks. The [twelfth lesson](docs/learning/12-macro-predictors.md) adds the policy rate and first-published ISE growth to ridge; they lower its squared error mostly in one window, largely through the heavier penalty validation chose with them, do not predict overdue pesos better than carry-forward, and worsen the allocation. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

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
- **Checks.** Thirteen new tests cover RK numbers, a string split across a CONTINUE record, the manifest, the published-indicator checks, the 2023 reconciliation, month-label rejection, the feasibility rule, the candidate window, recorded revisions, matched pairs, and a perturbation of October 2021 that leaves every model's 31 December 2021 forecast unchanged. `components.run_config` now calls a reusable `components.forecasts`; its recorded output is byte-identical. With `FULL_REGENERATION=1` the backtest regenerated the recorded file exactly on 2026-12-04, in 5.5 minutes on 18 cores. Review follow-up: `components.forecasts` and `ridge.evaluate_config` now fit only the requested dates (an empty list means none), and `candidate_dates` requires the target month's own workbook. Two tests cover this. The recorded backtest and component results regenerated unchanged.

## Done — calibrate the optimizer from public data

[Lesson 7](docs/learning/07-calibration.md) defines effective annual rates, average and marginal funding, and expected loss as PD × LGD from the SFC's reference model, derives the three-month margin, proves that a common shift in margins never changes an allocation and that an optimal plan uses at most two segments, and solves the 30 September 2026 allocation by hand with a check and its solution. The [data notes](docs/data.md#calibration-inputs) document the sources.

- **Fetch.** `python3 scripts/calibration_fetch.py` runs fixed SoQL aggregates on the SFC lending rates (`w9zh-vetq`), CUIF (`mxk5-ce6w`) and CDT rates (`axk9-g2nh`), caches each answer and writes a gzipped snapshot named by its SHA-256. The snapshot of 2026-12-05 is committed as `data/reference/calibration-17e9e8d16307.json.gz` and described in [the manifest](docs/calibration-manifest-2026-12-05.json), which also pins the regulation annex used.
- **Inputs.** `python3 scripts/calibration.py data/reference/calibration-17e9e8d16307.json.gz "$snapshot"` writes [docs/calibration-2026-12-05.json](docs/calibration-2026-12-05.json): 48 decisions from October 2022 to September 2026 (the lending-rate data start in July 2022). Each has segment lending rates under two size mappings, average (CUIF) and marginal (CDT) funding, three expected-loss bases, the starting mix, arrears ratios, caps at the 50th, 75th and 90th percentiles of the pooled history, and the solved allocation for all 12 input combinations. Rates and CDT are lagged one month; CUIF and Formato 453 three. Review follow-up: an interest or liability account the CUIF omits in a month the bank reported counts as zero (the CUIF never reports these accounts as explicit zeros), and the CDT window is amount-weighted over its own lag. No plan changed.
- **Result at 30 September 2026.** By-size lending rates are 16.54%, 17.56% and 17.79% E.A. for corporativo, empresarial and pymes. Average funding is 6.96% (marginal CDT 10.77%), and the performing expected loss is 0.898% a year. Margins are 1.98, 2.21 and 2.26 pp per quarter. At the 75th-percentile cap of 4.62% the plan holds 29.5% corporativo and 70.5% empresarial, earning 2.14 pp, with a shadow price of 0.060 pp per point of cap.
- **Sensitivity.** Funding and a uniform loss basis shift every margin equally and never change a plan, although with the all-allowance basis and CDT funding at least one segment's margin is negative on 18 (by size) or 48 (by credit type) dates, and the optimal plan's margin on 11 or 18. The mapping changes the mix: under the credit-type mapping, corporativo is never held alone. Scaling expected loss by segment arrears changes it most, to all-corporativo on 35 of 48 dates. The CUIF does not split allowances by segment, so this remains the key unknown.
- **Checks.** Fourteen tests cover the documented duplicate count, amount weighting, omitted CUIF accounts, the CDT window, both mappings, year-to-date differencing, duplicate handling, quarterly compounding, the lesson 1 allocation, quantiles, regeneration of the recorded report, that tripling CUIF values for July 2026 or zeroing September 2026 rates leaves the 30 September 2026 inputs unchanged, the loss-scaling identity and cap feasibility of every plan.

## Done — compare forecast-driven and carry-forward allocations

[Lesson 8](docs/learning/08-allocations.md) defines a breach, its size and the modeled margin. It shows why a binding cap breaches whenever the plan's share-weighted forecast error is positive, and derives the variance of a mean of autocorrelated differences and the Newey–West estimator. It states the hypotheses of the Newey–West theorems and where they fail here. It works the 31 October 2023 decision by hand for carry-forward, boosting and perfect foresight, with a check and its solution, and explains what the frozen-denominator sensitivity can and cannot show.

- **Run.** `python3 scripts/allocation.py "$snapshot"` (about four minutes) refits the dated forecasts of lesson 6 at each calibrated decision. It solves lesson 7's allocation with each model's segment forecast (carry-forward, ridge, boosting, gross only, the selector and perfect foresight), keeping the primary margins (`by_size/average_cuif/performing`) and the three caps. It scores every plan on realized segment arrears at $d+3$. The result is [docs/allocations-2026-12-07.json](docs/allocations-2026-12-07.json). It covers 45 of the 48 decisions (October 2022 to June 2026); the outcomes for July–September 2026 are not yet published.
- **System, 75th-percentile cap.** The cap binds on 32–36 dates. On the other dates the plan holds all corporativo, which had the highest margin from October 2022 to June 2023, or all empresarial. No date is infeasible for any model, cap or scope.
  - Breaches: carry-forward 24, ridge 22, boosting 20, selected 23, gross only 28, perfect foresight 0.
  - Mean margin: 2.3631, 2.3615, 2.3608, 2.3595, 2.3658 and 2.3510 pp per quarter.
  - Paired breach-rate differences from carry-forward, with Newey–West SE at lag 5 (forecast windows share five of six months): ridge −0.044 ± 0.040, boosting −0.089 ± 0.043, selected −0.022 ± 0.021, gross only +0.089 ± 0.050.
  - Margin differences: −0.0016, −0.0023, −0.0036 and +0.0027 pp.
  - The learned models reduce breaches and excess arrears at all three caps for 0.0002–0.0044 pp of margin. Only boosting at the 75th percentile reaches two standard errors on breaches. Perfect foresight removes about half the breaches for 0.012 pp.
- **Mechanism.** Every model underpredicted the plan's realized arrears while arrears rose (mean −0.243 pp for carry-forward, −0.211 to −0.219 for the learned models, −0.300 for gross only). The learned models are less biased downward. They do not overpredict.
- **Frozen denominators.** Overdue at $d+3$ over gross at $d-3$.
  - Frozen-only flags at the 75th percentile: carry-forward 3, ridge 6, boosting 5, selected 5, gross only 2, perfect foresight 17.
  - Frozen breaches: 27, 27, 25, 26, 29, 17. Part of the learned models' advantage depends on book growth.
  - The measure is not a cohort measure, and when a segment shrinks it is not a stress test.
- **Bancolombia (code 7).** It uses its own lending rates, `funding_rate(..., bank="7")`, `expected_loss_rate(..., bank="7")`, its own forecasts and realized ratios, and the system caps. At the 75th percentile:
  - breaches: carry-forward 21, ridge 18, boosting 17, selected 17, gross only 23, perfect foresight 0;
  - margins: 2.9360 to 2.9485 pp across the five forecast models (ridge lowest, gross only highest; carry-forward 2.9425), and 2.9140 for perfect foresight;
  - paired breach difference for the selector: −0.089 ± 0.044.
- **Open question.** A carry-forward forecast plus a buffer set from data public at the decision would also reduce the downward bias. Whether the learned models beat it is untested.
- **Checks.** Nine new tests (one skipped unless `FULL_REGENERATION=1`, which regenerates the report) cover segment weighting and both denominators, the cap tolerance, a hand-computed Newey–West example, equal dates across models, perfect foresight never breaching, every plan respecting its forecast, the frozen-breach counts and the lesson's worked decision.

## Done — decision-date forecasts and a buffered carry-forward benchmark

[Lesson 9](docs/learning/09-buffered-benchmark.md) dates every plan at its decision and proves that a uniform buffer is a tighter cap. It fixes a buffer rule from carry-forward's own published errors, works the 31 October 2023 decision with the 75th-percentile buffer, with a check and its solution, and compares the buffered rules with boosting.

- **Decision-date plans.** `scored_pairs(..., unscored=True)`, passed through ridge, boosting, components and `realtime.forecasts`, forecasts every pair with a valid report at $d-3$. `allocation.plan_inputs` builds each plan from those forecasts alone. `segment_outcomes` scores it later on the pairs that report at $d+3$.
  - Deleting every record after $d-3$ leaves the plan inputs identical, for 30 September 2026 (a test) and 31 October 2023.
  - Forecasts moved on 16 of 45 dates by at most 0.00045 pp. No breach changed in 1,350 scored comparisons, and lesson 8's tables are unchanged.
  - All 48 decisions are planned. The three without outcomes are recorded as `pending_plans`.
- **Buffer rule.** It was fixed in this file before any buffered plan was computed:
  - carry-forward's segment errors from April 2015 on, usable at $d$ when $d'+6\le d$;
  - nearest-rank quantiles 0.5, 0.75 and 0.9, pooled across segments;
  - an expanding window, with the 24 most recent decisions as a sensitivity.
  The expanding median buffer was between −0.015 and +0.106 pp; the 75th percentile ran from 0.40 to 0.61 and the 90th from 0.99 to 1.09. No plan was infeasible.
- **Result, 75th-percentile cap, system.**
  - Breaches and mean margin (pp per quarter): boosting 20 at 2.3608; expanding median buffer 21 at 2.3603; carry-forward 24 at 2.3631.
  - Larger buffers: recent median 16 at 2.3558; expanding 75th 6 at 2.3331; expanding 90th 0 at 2.3034; perfect foresight 0 at 2.3510.
  - Buffer minus boosting, paired: breach +0.022 ± 0.021, margin −0.0005 ± 0.0017. The 50th and 90th percentile caps agree (+0.022 ± 0.021 and 0.000 ± 0.000).
  - Bancolombia: 17 breaches each, margin −0.0035 ± 0.0037.
  - A constant correction from published errors matches boosting. There is no evidence that boosting learned *when* to be cautious, although 45 decisions in one cycle cannot rule out a small timing effect.
- **Checks.** Six new tests cover:
  - unscored origins in `scored_pairs`;
  - forecast and outcome aggregation over different pair sets;
  - buffer dating and windows;
  - the buffer–cap identity;
  - the delete-future-records test;
  - lesson 9's worked decision and the pending plans.

The rule as fixed before the run:

> Make the allocation computable before its outcome exists, then test whether boosting's fewer breaches could have been bought with a consistently tighter limit.
>
> - **Decision-date forecasts.** Forecast every bank–segment pair with a valid report at $d-3$, not only those that also report at $d+3$. Plan with those forecasts, record the plan, and score it later on the pairs that do report. Plan all 48 calibrated decisions and score the 45 with outcomes. A regression test deletes every record after month $d-3$ and checks that the forecasts and the plan at $d$ are unchanged.
> - **Buffer rule, fixed on 2026-12-07 before any buffered plan was computed.**
>   - For each past decision $d'$, take carry-forward's segment errors $e_{s,d'}=r_{s,d'+3}-\hat r_{s,d'+3}$ for the three segments. Aggregate them exactly as in lesson 8, over pairs reporting at both ends.
>   - An error is usable at decision $d$ only if its outcome was public by then: $d'+3+3\le d$. Use every usable error from the first possible decision (April 2015), pooled across segments (expanding window).
>   - The buffer $b_d$ is the nearest-rank quantile $q$ of those errors, for $q\in\{0.5, 0.75, 0.9\}$. The 0.5 rule is a bias correction; 0.75 and 0.9 add caution.
>   - Buffered carry-forward adds $b_d$ to every segment forecast, which is the same as tightening the cap from $c_d$ to $c_d-b_d$. A date where even the safest segment exceeds the tightened cap is reported as infeasible, with no fallback plan, and excluded from paired comparisons.
>   - Sensitivity, also fixed now: the same three quantiles over the 24 most recent usable decisions. Bancolombia uses its own segment errors under the same rules.
> - **Comparison.** At all three caps, for the system and Bancolombia, report breaches, mean breach, margin, infeasible dates and Newey–West paired differences (lag 5) between each buffered rule and boosting. Show breaches against margin for every policy, and compare boosting with the buffered rule closest to it in margin.
> - **Lesson.** Explain why a uniform buffer is a cap change, how the dating rule keeps future errors out, and what 45 decisions in one cycle can and cannot establish. Include a worked buffer and plan with a check and its solution.

## Done — Formato 88 bridge test

[Lesson 10](docs/learning/10-bridging-sources.md) tests on 2022–2026 data whether margins built without company size, the only kind Formato 88 can supply, keep the decisions of lessons 8–9. The results are in [docs/bridge-2026-12-07.json](docs/bridge-2026-12-07.json).

- **Source, checked on 2026-12-07.**
  - Formato 88 is [`yvb2-ppaa`](https://www.datos.gov.co/d/yvb2-ppaa): weekly, 3 May 2002 to 24 June 2022, 732,673 rows (139,684 commercial rows for banks), last updated 18 January 2024.
  - Commercial types: *ordinario*, *preferencial o corporativo* and *de tesorería*, with term buckets. There is no company-size field. Amounts are in thousands of COP.
  - `python3 scripts/bridge_fetch.py` pins the commercial unit (11) and the unit-12 overdraft and business-card lines, aggregated by bank, week and type. It also pins the current format's two excluded products from `w9zh-vetq`. The snapshot is `data/reference/bridge-5f17716a9bbb.json.gz` (2.3 MB, SHA-256 `5f17716a9bbb940f42b3ab62f062dc13b5336ce98bd9c1d446d00b004d32314b`), with 87,726 Formato 88 rows and 24,179 product rows. Its `w9zh-vetq` rows come from the same release as the calibration snapshot (rows updated 2026-12-04T23:23:06), and a test checks that.
- **Scope finding.**
  - The current *Comercial ordinario* includes overdrafts (37.9% of its July 2022–August 2026 volume; July 2022 COP 7.7 trillion at 29.9%) and business cards (4.2%). Formato 88 reported both outside the commercial unit.
  - With both excluded, the June–July 2022 junction is continuous. Preferential went 10.81 → 12.17%, ordinary 12.54 → 13.76% and overdrafts 28.25 → 29.89%, all within 2022's monthly moves. Business cards moved most (12.56 → 14.79%) and are excluded.
  - The overdrafts inflated corporativo's margin in lessons 7–8: October 2022 was 3.27 pp per quarter with them and 1.92 without.
- **Result: the criterion fails.**
  - Size-free against product-matched: 33 of 135 breach indicators change at the 75th-percentile system cap (limit 5). The policies' order changes at 4 of 6 scope–cap combinations; only the system's 50th and 75th percentiles keep it.
  - At that cap, 29–31 of 45 system plans change. Size-free plans never hold pymes; matched plans hold pymes on 29–31 dates. Valued at matched margins, size-free plans earn 0.025–0.028 pp per quarter less for the system and 0.080–0.086 for Bancolombia.
  - Breaches at the 75th-percentile cap (carry-forward / boosting / median buffer; perfect foresight 0 throughout):

    | Scope | Current | Matched | Size-free |
    | --- | --- | --- | --- |
    | System | 24 / 20 / 21 | 29 / 25 / 25 | 24 / 23 / 23 |
    | Bancolombia | 21 / 17 / 17 | 25 / 22 / 23 | 15 / 13 / 12 |

  - Sensitivity (c), matched against current: margins fall by about 0.71 pp per quarter (system) and 0.82 (Bancolombia). 30 of 135 breach indicators change. Lessons 7–8's breach levels and plan composition depend on including overdrafts.
  - Under every margin version, the median buffer and boosting breach equally or nearly equally. Lesson 9's conclusion holds.
- **Decision.** Formato 88 cannot extend the three-segment comparison: without size, empresarial and pymes share a price, and the problem becomes a two-segment one. The earlier period could support only a preferential-versus-ordinary experiment, and that needs arrears split by credit type, which Formato 453 does not give.
- **Solver tie-break.** With equal size-free margins, Decimal rounding let six plans fill the cap with pymes. `calibration.solve` now takes, among vertices within `TIE` = 1e-12 pp of the best margin, the one with the lowest forecast arrears. The [section 4 proof](docs/learning/10-bridging-sources.md#4-why-size-free-plans-never-hold-pymes) shows that is the size-free optimum. The calibration report and docs/allocations-2026-12-07.json regenerate byte-identical, and the criterion's counts are unchanged.
- **Commands.**
  - `python3 scripts/bridge.py data/reference/bridge-5f17716a9bbb.json.gz > docs/bridge-2026-12-07.json` regenerates the report offline in about a second.
  - `python3 scripts/bridge_fetch.py` refetches both sources (network).
- **Checks.** Seven new tests cover:
  - size-free rates and product subtraction, including refusing to remove more than was lent;
  - the pymes-dominance tie-break;
  - the criterion's sign comparison;
  - reproduction of every recorded plan under current margins, with the same source release;
  - no size-free plan holding pymes;
  - lesson 10's worked decision and its check;
  - full regeneration under `FULL_REGENERATION=1`.

The test as fixed before the run:

> The comparison rests on 45 decisions in one arrears cycle. The SFC's historical Formato 88 rates and disbursements by credit modality start in 2002 but have no company-size field. Test whether margins built without size keep the decisions, before extending them.
>
> - Verify the source: dataset or download URL, fields, credit modalities, date range, row count and retrieval date. Pin a snapshot with its SHA-256 as for the calibration.
> - On the 2022+ lending-rate data, rebuild segment margins using only the fields Formato 88 shares. Report as a single table, at each cap, how often the plan changes, how often its breach changes, and the change in margin, against the current size-based margins.
> - If the decisions survive, define the earlier decisions where Formato 453 segments (2015) and CUIF (2016) also exist. Fix in advance the comparison of carry-forward, the expanding-median buffer and boosting on them. Otherwise, report the earlier period as a separate two-modality experiment.
> - Write a lesson on joining two data sources: what the mapping assumes, how the bridge test checks it, and a worked decision with a check and its solution.
> - **Criterion, fixed on 2026-12-07 before any size-free plan was computed.**
>   - Size-free margins: corporativo (19) takes the *preferencial o corporativo* rate; empresarial (20) and pymes (21) both take the *ordinario* rate. These are the only commercial credit types both sources share; *tesorería* stays excluded as in lesson 7. Funding, expected loss, caps and forecasts are unchanged.
>   - Policies: carry-forward, boosting and the expanding-median buffer, plus perfect foresight as the bound. Scopes: system and Bancolombia. Caps: the three percentiles. Dates: the 45 scored decisions.
>   - The decisions *survive* if both hold: (a) at the 75th-percentile system cap, the breach indicator changes on at most 5 of the 135 date–policy pairs of the three policies (under 4%); and (b) at every cap and scope, each pairwise difference in breaches among the three policies has the same sign (negative, zero or positive) under both margins.
>   - If they survive, extend backward with the same policies. If not, report the earlier period as a two-modality experiment.
> - **Amendment, 2026-12-07, after checking the source and before any size-free plan was computed.**
>   - Formato 88 reported overdrafts (*descubiertos en cuenta corriente*) and business credit cards under unit 12, outside the commercial modality. The current format puts them inside *Comercial ordinario* as "Sobregiro en cuenta corriente persona jurídica" (about 37% of July 2022 ordinario volume, at 29.9%) and "Tarjeta de crédito empresarial".
>   - Both margins in the bridge test therefore use 2022+ rates without those two products. Criteria (a) and (b) compare size-free with size-based margins on those product-matched rates.
>   - Also reported, with the same counts: (c) size-based product-matched margins against the current size-based margins (all products). This is a sensitivity of lessons 7–9, which include the overdrafts.

## Done — leave overdrafts and business cards out of the calibration

Lessons 7–9 now use product-matched lending rates as primary. Company size, funding, expected loss, caps, forecasts, buffers and Formato 453 outcomes are unchanged. The all-products results are a sensitivity and regenerate byte for byte.

- **Code.**
  - `calibration.PRODUCT_SCOPES` names two scopes, `matched` (primary) and `all_products`. `lending_rates(rows, mapping, minus)` subtracts the excluded cells. `excluded_rows` refuses rows from a different `w9zh-vetq` release, or rows that miss a product.
  - `allocation.bank_margins(..., minus=)` applies the same exclusion to Bancolombia.
  - Commands: `python3 scripts/calibration.py <calibration snapshot> "$snapshot"` (add `--products all_products` for the sensitivity), and `python3 scripts/allocation.py "$snapshot"` (add `--calibration docs/calibration-2026-12-05.json` for the sensitivity). Both read the excluded products from the pinned bridge snapshot.
- **Reports.** [docs/calibration-matched-2026-12-07.json](docs/calibration-matched-2026-12-07.json) records the excluded products, their release and their volume shares (37.9% and 4.2% of *ordinario* firm volume). [docs/allocations-matched-2026-12-07.json](docs/allocations-matched-2026-12-07.json) holds the plans. `docs/calibration-2026-12-05.json` and `docs/allocations-2026-12-07.json` regenerate byte-identical.
- **Regression checks: all hold.**
  - The system margins equal lesson 10's matched margins at all 45 decisions, and Bancolombia's at all 45.
  - All 1,080 policy plans in the bridge report have the same breach indicator, and shares within 2e-6.
  - Breaches reproduce lesson 10's matched counts at every cap and scope. System at the 75th percentile: 29 / 25 / 25.
  - Perfect foresight never breaches.
- **Conclusions fixed in advance: all hold.**
  - Boosting breaches no more often than carry-forward at every cap and scope (system 29 / 25 / 26 against 31 / 29 / 29; Bancolombia 22 / 22 / 23 against 24 / 25 / 26).
  - The expanding median and boosting differ by at most 2 breaches (0 for the system at every cap, 1–2 for Bancolombia).
  - Larger buffer quantiles give fewer breaches and less margin, in both windows, at every cap and scope.
- **What changed** (75th-percentile system cap, all products → matched):
  - Mean margins fell by about 0.71 pp per quarter (carry-forward 2.3631 → 1.6523), and by 0.82 for Bancolombia.
  - The plans hold pymes on 29–32 of 45 dates instead of 8–9, and the cap binds on 44 dates instead of 32–36.
  - Breaches rose by 4–7 per model. Carry-forward / ridge / boosting / gross only / selected went from 24 / 22 / 20 / 28 / 23 to 29 / 26 / 25 / 35 / 28, and the models' ranking is unchanged.
  - The learned models' lead with frozen denominators no longer depends on growth (frozen-only flags 6–7 against 6).
  - At the 50th percentile, the rule closest to boosting in margin is now the recent median (25 breaches against 29). For Bancolombia at the 75th and 90th it is also the recent median (26 against 22 and 23). All differences are within 1.2 standard errors.
- **Answer to «¿Por qué cambió la asignación?», verified by tests.**
  - [Lesson 7, section 5](docs/learning/07-calibration.md#5-solve-it-at-30-september-2026): at 30 September 2026, removing overdrafts lowered the corporativo and empresarial rates by 2.23 and 2.30 points but pymes by only 1.08. Pymes' margin per point of arrears (0.0824) passed empresarial's (0.0570). The plan moved from 70.5% empresarial to 40.3% pymes, and the margin fell from 2.1395 to 1.6967 pp; the outcome is not yet published.
  - [Lesson 8, section 4](docs/learning/08-allocations.md#4-a-worked-decision-31-october-2023): at 31 October 2023, carry-forward moved from all empresarial to 3.2% pymes. The modeled margin went from 3.094261 to 2.057720 pp (0.000430 above all empresarial at the new margins), and the realized breach grew from 0.328956 to 0.460231 pp. Boosting's plan did not change.
- **Teaching.** Lesson 7 derives why disbursement weights divide each product's balance by its maturity, with a hand example, a check and its solution. Lessons 7–9 report every changed number against its all-products value and keep their worked examples, now solved with matched margins. Lesson 10 says the change was made.
- **Checks.** Eleven new tests (one skipped unless `FULL_REGENERATION=1`) cover:
  - product subtraction and its refusals;
  - release and product matching;
  - regeneration of both calibration reports, and equality with lesson 10's margins;
  - lesson 7's worked decision and check;
  - the matched report's generic properties;
  - the regression counts and every bridge plan;
  - Bancolombia's margins;
  - the conclusions fixed in advance;
  - lessons 8 and 9's worked decisions;
  - full regeneration of the matched allocation.

  The decision-date test now runs on the matched calibration and checks that per-bank margins refuse to run without the excluded rows.

The task and expectations as fixed before the run:

> Lesson 10 found that lesson 7's *Comercial ordinario* rates include overdraft drawings and business cards, which price revolving lines near the usury cap and repeat month after month in the amount weights. Formato 88 kept both outside commercial credit. Make the product-matched margins primary, and keep the current results as a sensitivity.
>
> - Add the product exclusion to `calibration.py` as a named, documented choice. Refetch or reuse the pinned product rows from the same `w9zh-vetq` release, and record the excluded products and their volume shares in the calibration report.
> - Regenerate lessons 7–9's results under the matched margins: the calibration report, the allocations at three caps for the system and Bancolombia, the buffered benchmark and the paired comparisons. Keep the current-margin files as a named sensitivity, so lessons 7–9's numbers stay reproducible.
> - Before running, fix in this file which conclusions are expected to hold, for example that the median buffer and boosting differ by at most 2 breaches at each cap and scope. Report every number that changes in lessons 7–9, and revise their text and worked examples. Lesson 10 already gives the matched results that the new calibration must reproduce (system 75th-percentile cap: 29 / 25 / 25 breaches).
> - Teach the change: why a revolving line's "disbursements" overweight it in an amount-weighted rate, with a hand example, a check and its solution, in lesson 7 or a short addendum.
> - **Expectations, fixed on 2026-12-07 before the recalibrated allocation was run.**
>   - *Design.* The product scope is a named calibration choice: `all_products` (lessons 7–9 as published) and `matched` (without "Sobregiro en cuenta corriente persona jurídica o persona natural" and "Tarjeta de crédito empresarial", primary from now on). The excluded rows are the pinned bridge snapshot's `outside_f88_products`, from the same `w9zh-vetq` release as the calibration snapshot. Company size, funding, expected loss, caps, forecasts, buffers and Formato 453 outcomes are unchanged. The all-products reports (`docs/calibration-2026-12-05.json`, `docs/allocations-2026-12-07.json`) stay as they are and remain reproducible.
>   - *Regression checks, which must hold exactly.*
>     - The matched primary margins equal lesson 10's matched margins at every decision, to 1e-6 pp, for the system and Bancolombia.
>     - Breaches over 45 decisions (carry-forward / boosting / expanding-median buffer) reproduce lesson 10's matched counts:
>
>       | Scope | 50th | 75th | 90th |
>       | --- | --- | --- | --- |
>       | System | 31 / 29 / 29 | 29 / 25 / 25 | 29 / 26 / 26 |
>       | Bancolombia | 24 / 22 / 23 | 25 / 22 / 23 | 26 / 23 / 25 |
>
>     - Perfect foresight never breaches. Every all-products report regenerates byte-identical.
>   - *Conclusions expected to hold.*
>     - Lesson 8: boosting breaches no more often than carry-forward at every cap and scope, and no forecast approaches perfect foresight.
>     - Lesson 9: the expanding-median buffer and boosting differ by at most 2 breaches at every cap and scope. The 75th and 90th percentile buffers trade margin for fewer breaches, monotonically in the quantile.
>   - *Expected to change.* Mean margins fall by about 0.7 pp per quarter (system) and 0.8 (Bancolombia). Corporativo loses its lead from October 2022 to June 2023. Plans hold pymes more often, and breach levels rise. Each change is reported against the all-products value.

## Done — explain an allocation in Spanish

[Lesson 11](docs/learning/11-spanish-assistant.md) answers a committee question in Spanish. A rule-based interpreter maps the question to a validated scenario, the solver reruns it from the recorded inputs, and Spanish templates explain the output with dated citations. No language model is used. The results are in [docs/assistant-eval-2026-12-07.json](docs/assistant-eval-2026-12-07.json).

- **Code.**
  - `scripts/scenario.py`: the schema, `check_fields` (unknown or mistyped fields are refused, never dropped), `normalize`, `validate` (coded `Refusal`s) and `run`. `run` reads the recorded margins, caps, forecasts and realized arrears of both product scopes and re-solves with `calibration.solve`. For `why_changed` it runs both scopes and records whether forecasts and cap are the same.
  - `scripts/interpret.py`: accent-insensitive rules for dates (ISO, dd/mm/yyyy, day–month–year, month and year), caps (percentile or signed value), models and buffers with their own percentile, bank, product scope, mapping, funding, loss and intent. Follow-ups inherit every field they do not mention. A stated choice the rules cannot read exactly is refused or asked about, never replaced by a default.
  - `scripts/explain.py`: Spanish templates and structured citations; `render` appends the sources.
  - `scripts/assistant_eval.py`: the faithfulness check (`unsupported_numbers`), the attribution check (`citation_problems`), comparison with the recorded plans, and the scored evaluation.
  - `scripts/sources_fetch.py` pins the five datasets' public metadata in [docs/sources-2026-12-07.json](docs/sources-2026-12-07.json), retrieved 2026-12-07 about 19:55 UTC; see [docs/data.md](docs/data.md#assistant-source-registry).
  - Commands: `python3 scripts/assistant_eval.py > docs/assistant-eval-2026-12-07.json` (offline, about a second) and `python3 scripts/sources_fetch.py docs/sources-2026-12-07.json` (network).
- **Fixtures.** [docs/assistant-questions-2026-12-07.json](docs/assistant-questions-2026-12-07.json) holds 30 questions. Development, q01–q20: 12 answerable, 7 refusals, 1 clarification. Held-out, q21–q30: 8 answerable, 1 refusal, 1 clarification. They include the committee question for October 2023 (q01), «¿Qué pasó después?» (q02) and «¿Por qué cambió la asignación?» (q03).
- **Results: every criterion fixed in advance holds.**
  - Status and scenario exact match: development 20/20; held-out 10/10, its first and only scoring.
  - Faithfulness and attribution: 12/12 development and 8/8 held-out answers.
  - `scenario.run` reproduces all 3,168 forecast-driven plans of each allocation report (worst share difference 6.3e-7, the same breaches). The plans the fixtures ask for match their recorded records: 8 development and 7 held-out, 0 mismatches.
  - The checks reject constructed faulty answers: a wrong or misrounded number, a wrong percentile, an unknown source, an invented passage, a passage quoted from the wrong field, no citation and a foreign publisher.
- **After the held-out scoring**, the explainer's wording was shortened without changing the interpreter or any number. For example, the shadow price is now defined once per answer. The evaluation file was regenerated, and every score above is unchanged.
- **Review of PR #12 (2026-12-07).** The review asked new questions and found that the interpreter could silently change a stated choice before it reached the solver:
  - a buffer's percentile was read as the cap (median buffer at the 5.477359% cap, 17.57% pymes, instead of the 90th-percentile buffer at 4.8%, 0% pymes);
  - a cap's minus sign was dropped;
  - an ISO date or a year alone in a follow-up kept the previous decision;
  - ARIMA ran the default models, and the JSON entry point dropped misspelled fields and crashed on `"models": 42`.

  The fix follows one rule: an omitted field takes its default, and a stated choice is used exactly, asked about or refused. The changes:
  - New refusal codes: `opcion_no_disponible`, `limite_ambiguo` (JSON with both caps), `campo_no_reconocido` and `campo_mal_formado`.
  - New clarification codes: `fecha_no_es_cierre`, `varias_fechas` and `limite_ambiguo`. `falta_fecha` now also covers a year without a month.
  - The interpreter now validates everything except the date before asking for it, so a refusal keeps precedence.

  A second review (same day) found two gaps. The assistant's own label «el colchón del cuantil p90» still became the median buffer at the 90th-percentile cap (17.57% pymes instead of 0%). «Menos 4,8 %» was accepted as +4.8%, and «− 4,8 %» raised a `ValueError`. Fixes:
  - The buffer pattern reads «cuantil p90», «percentil 90» and «p90».
  - Every dash and minus sign is normalized; «menos» and «negativo» negate a cap value.
  - A comparison («menos de», «por debajo de», «más de») is asked about.

  Seven regression tests (`ReviewRegressionTests`) assert the normalized scenario or the coded answer for every case. They include an omitted field against an unrecognized one, a round trip of every displayed model label (as printed and capitalized, at the default cap, a fixed cap and a percentile), and eight negative-cap spellings checked directly in `find_cap`. The fixture evaluation file regenerates byte-identical, and every score above is unchanged. [Lesson 11](docs/learning/11-spanish-assistant.md#6-evaluation-design-and-results) describes what the review found.
- **The answer to «¿Por qué cambió la asignación?»** at 31 October 2023 (75th-percentile system cap) is produced by the pipeline and tested. Margins went from 2,590 / 3,094 / 2,962 pp to 1,844 / 2,057 / 2,071 pp. Pymes overtook empresarial by 0,013 pp, with the same forecasts and cap. Carry-forward moved from 100 % empresarial to 96,8 % empresarial and 3,2 % pymes, its margin from 3,094 to 2,058 pp, and its excess over the cap from 0,329 to 0,460 pp. Boosting did not change. This matches the verified answer of the recalibration milestone.
- **Known limits.**
  - One author wrote both the fixtures and the rules, so the held-out score measures coverage of that author's phrasing. The review confirmed it: 10/10 on held-out questions, yet four kinds of error on new ones.
  - The number check matches values, not labels: «89 % pymes» passes because 89 is boosting's empresarial share. Lesson 11's check works through it; a model-based phraser would need claim-level checks.
  - Refusal and clarification messages quote recorded ranges but are not checked.
  - Attribution establishes provenance, not that the passage supports the claim.
  - Every pinned source is SFC; Banco de la República's IBR dataset returned HTTP 403.
- **Teaching.** [Lesson 11](docs/learning/11-spanish-assistant.md) covers:
  - structured outputs, the schema and the refusals;
  - the shadow price as a dual value, with its theorem reference and the hypothesis verified;
  - what the faithfulness and attribution checks do and do not guarantee;
  - the evaluation design, with a Clopper–Pearson bound on the held-out score;
  - the worked question and its two follow-ups, solved by hand;
  - a check with its solution.
- **Checks.** Nineteen new tests in `tests/test_assistant.py` cover:
  - both checks, on accepted and rejected answers;
  - the pinned sources;
  - date forms, cap follow-ups and refusal precedence;
  - the review's cases: buffer percentile against the cap, the round trip of every displayed label, negative-cap spellings, doubled caps, follow-up dates, unrecognized models and options, and unknown or malformed JSON fields;
  - reproduction of every recorded plan;
  - the October 2023 why-changed phrases;
  - lesson 11's worked question and check;
  - the evaluation's criteria and its byte-for-byte regeneration;
  - fixture coverage of this task.

The task and design as fixed before the run:

> Answer a committee question in Spanish with a scenario the solver can run, and an explanation grounded in its output and in dated public reports.
>
> - Define a validated scenario schema over what the pipeline can change: decision date, cap quantile or value, size mapping, product scope (matched or all products), funding and loss basis, forecast model, and system or a named bank. Reject values outside the recorded ranges and say why.
> - Keep the path from scenario to explanation callable without a language model. A scenario JSON runs `calibration.solve` with lesson 7 and 8 inputs and returns shares, margin, binding constraint, shadow price and, where the outcome is known, the realized breach. A model, if used, only maps the question to a scenario and phrases the answer. Record its responses as fixtures so the tests need no credentials.
> - Build a fixture set of at least 20 Spanish questions with the expected scenario and solver output, including questions that must be refused or need clarification. Score scenario accuracy, check that every number in the explanation appears in the solver output, and check that every citation resolves to a dated public passage (SFC or Banco de la República) with its retrieval date.
> - Write a lesson on structured outputs, faithfulness and attribution checks, with a worked question, a check and its solution. Start from the committee question «Al cierre de octubre de 2023, ¿qué asignación sugería cada modelo, qué restricción estaba activa y cuánto margen costaba reducir el riesgo?», with «¿Qué pasó después?» as the follow-up that introduces realized arrears.
> - Include «¿Por qué cambió la asignación?» among the fixtures. Its expected answer is the verified product-scope change: lesson 7, section 5 (30 September 2026, no outcome yet) and lesson 8, section 4 (31 October 2023, realized breach 0.328956 → 0.460231 pp), with every number taken from the two calibration and allocation reports.
>
> - **Evaluation design, fixed on 2026-12-07 before the interpreter or the explainer was written.**
>   - *Pipeline.* Question → `interpret` (rule-based, no language model) → scenario JSON → `scenario.validate` → `scenario.run` (lesson 7 margins, lesson 8–9 recorded forecasts, caps and outcomes, `calibration.solve`) → `explain` (Spanish templates) → text with citations. No model is used in this milestone. A model-based interpreter or phraser can be added later and scored on the same fixtures and checks.
>   - *Scenario fields and defaults.*
>     - `intent`: `allocation`, `outcome` or `why_changed` (the product-scope comparison).
>     - `decision`: a calibrated month-end from 2022-10-31 to 2026-09-30. Outcomes are known through 2026-06-30.
>     - `scope`: `system` or `bank_7` (Bancolombia).
>     - The cap: exactly one of `cap_quantile` (0.5, 0.75 or 0.9; default 0.75) and `cap_value_pct`. A value must lie within the range of the recorded cap candidates.
>     - `models`: lesson 8's five forecasts by default, or any subset of them and the expanding-median buffer.
>     - `product_scope`: `matched` by default, or `all_products`.
>     - `mapping`, `funding` and `loss` default to the primary configuration. Bancolombia admits only the primary configuration.
>     - A refusal takes precedence over a clarification. Codes: `fecha_fuera_de_rango`, `resultado_no_publicado`, `banco_no_calculado`, `configuracion_no_disponible_por_banco`, `limite_fuera_de_rango`, `fuera_de_alcance` (for example investment advice); clarification: `falta_fecha`.
>   - *Fixtures.* `docs/assistant-questions-2026-12-07.json` holds 30 Spanish questions, each with its expected status, reason and normalized scenario. Twenty form the development set. Ten form a held-out set, written at the same time and not used while writing the interpreter. Some follow-ups depend on an earlier question. The set includes «Al cierre de octubre de 2023, ¿qué asignación sugería cada modelo…?», «¿Qué pasó después?» and «¿Por qué cambió la asignación?».
>   - *Scores and pass criteria.*
>     - Status and scenario exact match, reported separately for the two sets. The development set must reach 20/20. The held-out set is scored once, and its first score is reported even if fixes follow; it passes at 8/10.
>     - Solver: `scenario.run` reproduces every recorded plan of both allocation reports (3,438 records each: shares within 2e-6, the same breach) and the recorded margins and caps.
>     - Faithfulness: every number in every generated explanation equals a value of the solver output, rounded to the decimals shown, or a part of the scenario (date, percentile). Required: 100%.
>     - Attribution: every citation names a pinned source published by the SFC or Banco de la República, with a retrieval date, and quotes a passage that occurs verbatim in that source's pinned title or description (`docs/sources-2026-12-07.json`). Required: 100%.
>     - The checks must reject constructed faulty explanations in unit tests: a wrong number, a misrounded number, an unknown source and a passage not in its source.
>   - *Known limit.* The same author wrote the fixtures and the interpreter, so even the held-out score measures coverage of one author's phrasing, not of a committee's.

## Done — two-segment backward experiment: closed

The search found no public series of commercial arrears by credit type, and no proxy that could be validated. The backward extension is closed. [Lesson 10, section 8](docs/learning/10-bridging-sources.md#8-closing-the-backward-extension) explains why, and [the data notes](docs/data.md#commercial-arrears-by-credit-type-source-audit) record every source checked on 2026-12-07.

- **Audit.**
  - `python3 scripts/credit_type_audit.py docs/credit-type-audit-2026-12-07.json` (network) records the machine-checkable evidence in [docs/credit-type-audit-2026-12-07.json](docs/credit-type-audit-2026-12-07.json):
    - every Formato 453 (`rvii-eis8`) unit and row, with its first and last month (rows updated 2026-11-17);
    - the labels, sizes and SHA-256 of the 31 archived workbooks before 2015 that lesson 6 did not use (June 2008 – December 2014);
    - the `w9zh-vetq` disbursement shares by credit type and size, from the pinned snapshots.
  - `findings` derives the conclusions from that evidence alone.
  - Sources checked by hand: the SFC's definitions (publicación 60956), `u2wk-tfe3`, the CUIF, the lending-rate datasets, a datos.gov.co catalog search (31 SFC datasets), Banco de la República's 2014 financial-stability and credit-risk reports and its loan statistics, and Formato 341, which is not public.
- **Findings.**
  - Formato 453 starts in January 2015 and has no row before it. It splits commercial credit by size, sector, product and currency, and no row names a credit type.
  - The 31 earlier workbooks have no commercial segment. Their only *COMERCIAL* label heads residential leasing, and none names a size segment or a credit type.
  - `u2wk-tfe3` (quarterly from 2006) splits commercial credit by collateral and risk rating, which Formato 88 cannot price. The CUIF starts in 2016. The rate datasets hold disbursements only. Banco de la República publishes balances without arrears, and its firm-level analysis uses the non-public Formato 341.
  - The two classifications differ. The SFC defines *preferencial o corporativo* by the client's ability to negotiate the rate. In `w9zh-vetq` (July 2022 – August 2026, without overdrafts and business cards, COP 1,115 trillion), 20.5% of preferential volume went to firms that are not large, and 54.3% of large-firm volume was ordinary.
  - No proxy can be validated, because no credit-type series exists on any overlap. The proposed mix of Formato 453 size segments does not exist before 2015.
- **Teaching.** Lesson 10, section 8:
  - derives the two-segment program's solution and shadow price in three cases;
  - shows that one arrears series for both segments makes the cap independent of the mix, so every plan is all the higher-margin segment or infeasible, and lessons 8–9's comparison vanishes;
  - works 31 October 2023 with size-free margins (50th-percentile cap: 79.8% empresarial, margin 2.011254, shadow price 0.155881; infeasible with one series);
  - gives a check with boosting's forecasts and its solution.
- **Open question.** Whether the median buffer still matches boosting in an earlier credit cycle remains unanswered. It would need a non-public source, such as Formato 341 under a data agreement, or a different allocation, for example across credit modalities, with its own source audit.
- **Checks.** Eight new tests in `tests/test_credit_type_audit.py` cover:
  - the findings recomputed from the recorded evidence;
  - the recorded conclusions and the workbook list against the archive manifest;
  - the type-by-size shares regenerated from the pinned snapshots;
  - synthetic evidence that must be flagged (a credit-type row, a pre-2015 month, a workbook naming a credit type or size);
  - the refusal of an exclusion larger than its cell;
  - lesson 10's section 8 example and check;
  - that equal forecasts never bind the cap.

The task as fixed before the search:

> Lesson 10 showed that Formato 88 (`yvb2-ppaa`, 2002–2022) can price only two commercial segments, preferential and ordinary credit, and that Formato 453 does not split arrears that way. Decide, with public evidence, whether an earlier two-segment comparison is possible, and run it if it is.
>
> - **Search first, and record the search.** Before any modeling, list in `docs/data.md` every public source checked for monthly commercial arrears by credit type (preferential or corporate against ordinary) before 2015, or by a proxy. Check SFC datasets on datos.gov.co, SFC archived reports and Banco de la República publications. Give each source's id or URL, retrieval date, fields, coverage and whether it splits arrears that way.
> - **Fix the design in this file before running.**
>   - The arrears series, or the proxy and why it is justified. An example would be a balance-weighted mix of Formato 453 segments, checked where both exist.
>   - The overlap test and its tolerance.
>   - The decision dates, caps, forecasts and margins (Formato 88 preferential and ordinary rates, with overdrafts outside as in lesson 10).
>   - The comparisons to report: breaches and margin for carry-forward, a learned forecast and the median buffer.
> - **If a series or a defensible proxy exists**, rebuild the two-segment margins and arrears, verify them on the overlap against the fixed tolerance, and run the allocation at the three caps with dated forecasts. Report breaches and margins against the 2022–2026 three-segment results, with the same paired comparison as lesson 8.
> - **If none exists**, record that in `docs/data.md` and in a lesson 10 addendum, and close the backward extension in this file.
> - **Teach.** A lesson section derives the two-segment program's solution and shadow price, explains why the result can or cannot be compared with lessons 8–9, and gives a hand example, a check and its solution.
> - **Checks.** Tests regenerate every reported number, cover the source refusals and the overlap check, and the full suite passes.

## Done — policy rate and activity as predictors of overdue pesos

The pre-registered rule is met, but the gain does not hold up. Adding the three-month policy-rate change and first-published ISE growth to ridge with system features lowers its exposure MSE, mostly on the six 2021–2022 reversal dates, and about 93% of that window gain is reproduced by refitting ridge without them at the penalties chosen with them. It does not predict overdue pesos better than carry-forward, the policy-rate coefficient is negative on every fitted date against the positive sign expected, and the allocation breaches the cap more often than boosting or the median buffer. [Lesson 12](docs/learning/12-macro-predictors.md) teaches the mechanisms, the dating, why one cycle is weak evidence, and the results. [The data notes](docs/data.md#macroeconomic-predictors-policy-rate-and-ise) record the sources.

- **Sources** (retrieved 2026-12-07, pinned by SHA-256 in [docs/macro-manifest-2026-12-07.json](docs/macro-manifest-2026-12-07.json); extract [data/reference/macro-2026-12-07.json.gz](data/reference/macro-2026-12-07.json.gz)).
  - Policy rate: Banco de la República's statistics pages returned a bot-manager challenge and datos.gov.co has no policy-rate dataset, so the series is the BIS compilation of the central bank's rate (`WS_CBPOL`, `D.CO`, daily, percent per year, 64 changes from 2014-01-01 to 2026-11-20). Three decisions were checked against the bank's announcements. The BIS query has no end date, so the CSV is committed as `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz` (17 KB, gzip with a fixed timestamp); replay reads it and refuses it if its SHA-256 differs from the manifest.
  - ISE: all 396 files on DANE's release archive (workbooks, bulletins, press releases, April 2014 – September 2026). All 150 releases are in the extract. For 148, the first-published year-over-year growth is computed from the release's seasonally and calendar adjusted total index. September 2014 and June 2015 have no workbook, so their growth is the value the release prints, at its one decimal: 4.3% (press release, 15 December 2014) and 3.1% (bulletin, 10 September 2015). Publication dates come from the bulletin cover (145), the press release (5), and are cross-checked against workbook footnotes (49 months); two press-release covers with a wrong year are rejected by a plausibility window. Delays are 44–78 days (median 49). First prints differ from the September 2026 vintage by 0.71 points on average (largest: April 2021, 29.2% against 25.1%).
  - Reading the archive needed three fixes: `xls.decrypt` opens the 2015–2017 workbooks that Excel write-protects with its default key ([MS-OFFCRYPTO] 2.3.6.2), years are assigned from the month sequence (January 2020's workbook labels 2020 as 2019), and DANE's TLS 1.3-only server is reached through the system curl when Python 3.9's LibreSSL cannot.
- **Run.** `python3 scripts/macro_eval.py "$snapshot" > docs/macro-predictors-2026-12-07.json` (about ten seconds) and `python3 scripts/macro_eval.py "$snapshot" --allocation > docs/macro-allocation-2026-12-07.json` (about two).
- **Forecast results** ([report](docs/macro-predictors-2026-12-07.json)), primary target, full panel, 103 dates:
  - Exposure RMSE at lags 2, 3, 4: 1.2311, 1.3277, 1.4363 with the macro features; 1.2312, 1.3370, 1.4526 for `ridge_system`; 1.2313, 1.3286, 1.4316 for carry-forward.
  - Mean per-date exposure MSE difference against `ridge_system`: −0.0003, −0.0249, −0.0469 pp² (balanced panel −0.0266 and −0.0443 at lags 3–4). At lag 3 the six reversal dates contribute −1.914 of the −2.566 pp² total; on the other 97 dates the mean is −0.0067 (lag 2: +0.0101, worse).
  - Against carry-forward: −0.0005, −0.0025, +0.0136 pp². The overdue (numerator) term of the MSE at lag 3 is 1.6374 against 1.6379 for carry-forward: no gain on overdue pesos.
  - Signs at lag 3: the rate coefficient is negative on all 76 fitted dates; growth is negative, as expected, on 69 of 76.
  - Penalty diagnostic (stored under each window in the report): on the six reversal dates at lag 3, validation chose λ = 0.0001 for `ridge_system` and 100 (four dates) or 10 (two) for the macro model. Refitting `ridge_system` at the macro model's λ recovers 1.779 of the 1.914 pp² gain (92.9%); 92.7% at lag 2 and 97.0% at lag 4, 92.4–96.8% on the balanced panel. Most of the window gain is heavier shrinkage toward carry-forward, not information in the features.
  - The two text-only ISE releases do not change any reported number: the earliest training feature date is in 2016.
- **Allocation check** ([report](docs/macro-allocation-2026-12-07.json)), run because the rule was met: system, 75th-percentile cap, 45 decisions (October 2022 – June 2026). Carry-forward's recorded plans are reproduced exactly. Breaches: 31 with the macro features, 27 `ridge_system`, 29 carry-forward, 25 boosting, 25 median buffer; mean margin 1.6550 against 1.6496 (boosting). Against boosting, breach rate +0.133 (Newey–West SE 0.074), margin +0.0054 pp (0.0025). The extra breaches follow rate rises (October 2022, February–June 2026), when the negative coefficient lowered the forecasts.
- **Conclusion.** Keep boosting and the median buffer as the allocation inputs. One possible explanation of the negative rate coefficient is that the feature tracks the central bank's reaction to the cycle; the sign alone cannot establish that, and the penalty diagnostic shows the window gain needs little of the features. Identifying the rate's effect on borrowers would need variation the public panel does not have, such as each bank's share of floating-rate loans.
- **Checks.** `tests/test_macro.py`, 33 tests (one skipped by default):
  - refusal of an ISE value before its release, on synthetic and real releases, and through `ridge.features`;
  - the dating of the newest release and of the rate change;
  - file-name, date, year-label and layout parsing; the plausibility window;
  - RC4 against a known-answer vector, a round trip with the default password, and refusal of any other password;
  - the lesson's worked example and check, including the penalty diagnostic's 1.779 of 1.914 pp² and part (e);
  - six cached releases reproducing their pinned digests and records;
  - the two releases without a workbook: 4.3% public from 2014-12-15 and 3.1% from 2015-09-10, read from the cached PDFs, and the feature on 2015-09-30 returning 3.1 rather than May's 3.33; the text reader on signed and unadjusted wording;
  - the committed BIS file: it matches the manifest and the extract, the build reads it with an empty download cache, a tampered copy is refused, and recompressing gives the same bytes;
  - the refit with each date's own tuned penalty reproducing `ridge_system` exactly;
  - both reports regenerated exactly.
  - With `FULL_REGENERATION=1` and the archive cached, the whole extract is rebuilt from the pinned files (all 33 passed on 2026-12-07 in 174 seconds).

The task as fixed before the work:

> Lesson 2's attribution found that most of carry-forward's squared error comes from changes in overdue pesos (1.638 of 1.765 pp², primary target, lag 3, full panel), and lesson 4's system-wide features helped ridge only slightly. Test whether two public macroeconomic predictors, dated by their release, improve the overdue forecast.
>
> - **Sources first.**
>   - Pin Banco de la República's monetary policy rate and DANE's *Indicador de Seguimiento a la Economía* (ISE), with their retrieval dates, units and publication dates. Record any vintage problem: the ISE is revised, so use the values as first published where the archive allows, and document what it does not.
>   - If an endpoint refuses automated access, as Banco de la República's statistics page did on 2026-12-07, record that and look for the same series on datos.gov.co or in an archived release before choosing a substitute.
> - **Fix in this file before fitting:** the two features, namely the three-month change in the policy rate and the latest published year-over-year ISE growth. Also fix their dating rule (a value enters at origin $t$ only if released by then), the model (lesson 3's ridge with lesson 4's system features as the baseline), the pairs, and the expected direction of each effect with its reasoning.
> - **Score** on lesson 3's pairs, primary target, lags 2–4, both panels: exposure and portfolio RMSE, underprediction share, exposure shortfall, and the overdue-component error of lesson 5. Report paired differences against ridge with system features, with the six 2021–2022 reversal dates shown separately.
> - **Check the allocation** only if the forecast improves: rerun lesson 8's 75th-percentile system comparison with the new forecast and report breaches and margin against boosting and the median buffer.
> - **Teach.** A lesson section explains why the policy rate and activity might lead overdue pesos, how publication lags date them, and why a correlation in one cycle is weak evidence. Include a hand-solvable feature-dating example, a check and its solution.
> - **Checks.** Tests refuse a feature value not yet released at the origin, regenerate every reported number, and the full suite passes.

### Design fixed before fitting (2026-12-07)

This design was written after the sources were pinned and before any model with the new features was fitted or scored.

- **Features.** Two are appended to the twelve of `ridge_system` (lesson 3's ten plus lesson 4's two system changes), for fourteen in all. Both are dated at the feature date $D$, the month-end at which the origin report becomes public: its `available_on` for a training pair, and the decision date for a forecast. The two dates coincide.
  - `policy_rate_change_3m_pp`: the policy rate in force on $D$ minus the rate in force on the month-end three months earlier, in percentage points. A rate is announced on the day the board decides it and takes effect the next business day, so the rate in force on $D$ was public on $D$. The rate is never revised.
  - `ise_growth_yoy_pct`: the year-over-year growth, in percent, of the seasonally and calendar adjusted total ISE for the newest reference month whose release date is on or before $D$. It is computed from that release's own index, so it is the value as first published.
- **Dating rule.** A value enters at $D$ only if it was public by $D$. A release whose publication date cannot be read from its bulletin or press release is skipped, so the previous release stays the newest; this can only make a value older, never earlier than its release. A feature function asked for a value released after $D$ raises an error.
- **Model.** Lesson 3's ridge with the same penalty grid, inner calendar validation (last twelve eligible origins), purge of unmatured labels, exposure weights and standardization. The baseline is `ridge_system`, refit by the same code on the same pairs.
- **Pairs.** Lesson 3's: carry-forward's scored pairs at each decision date from December 2017, primary target `forecast_3m`, lags 2, 3 and 4, full and balanced panels. A pair whose features are incomplete falls back to carry-forward, as in lesson 3.
- **Expected directions.** A rise in the policy rate should raise the predicted change in arrears (positive coefficient): most commercial loans are indexed to IBR or DTF, so debt service rises within a few months, and refinancing becomes harder. Faster activity growth should lower it (negative coefficient): firms' revenues and cash flow rise with activity. The report gives the sign of each coefficient in the last fit and the share of fitted dates on which it matches.
- **What counts as an improvement.** The forecast improves if the mean per-date exposure MSE difference against `ridge_system` is negative at lag 3 on the full panel and at least one other lag on the full panel. Only then is lesson 8's allocation rerun. Every other metric is reported whatever it shows.

## Next — score a language-model interpreter and phraser

Lesson 11's rule-based interpreter and phraser pass their fixtures, but one author wrote both. Score a language model on the same pipeline without making it a dependency of the tests.

- **Record, then score.** Run a model once on the 30 fixture questions, and save its scenario JSON and its Spanish phrasing as files under `docs/`, with the model name, date and prompt. Tests read only those files: no credentials or network.
- **Same checks.** Score the recorded scenarios with lesson 11's exact-match and refusal criteria, and the phrasing with its faithfulness and attribution checks. Report both against the rule-based pipeline.
- **Structured claims.** Make the phraser return claims as (model, segment, field, value) records, and check each one against the solver output at its key, not by matching numbers in text.
- **New questions.** Add at least ten questions written by someone other than the fixture author, with their expected scenarios fixed before any model sees them.
- **Teach.** A lesson section explains why recorded outputs make the evaluation reproducible, how claim-level checking differs from string matching, and what a small held-out set can and cannot show, with a hand-scored example, a check and its solution.
- **Checks.** Tests rescore every recorded output, reject a claim whose value differs from the solver's, and the full suite passes.

**Progress (2026-12-08, branch `assistant/llm-evaluation`).** Done, with tests:
- Structured claims: [scripts/claims.py](scripts/claims.py) checks each `(version, model, segment, field, value, decimals)` record at its key in `scenario.run`'s output, and requires every number in the text to equal a claim. The rule-based phraser now returns its claims (`explain.Writer`): 349 on the 20 answered fixture questions, all correct; its text and [the lesson 11 report](docs/assistant-eval-2026-12-07.json) are unchanged.
- Scorer: [scripts/llm_eval.py](scripts/llm_eval.py) scores a recorded run with lesson 11's criteria plus the claim checks, and the rule-based pipeline beside it. [tests/test_llm_eval.py](tests/test_llm_eval.py) (16 tests, with the recorder's) uses runs built from the rule-based pipeline and altered, to test logic only.
- [Lesson 13](docs/learning/13-llm-evaluation.md), sections 1–4: recorded runs, the pipeline, claim-level checking with a hand-scored example, and exact binomial bounds for a small held-out set, with a check and its solution.
- The second author's brief, in Spanish, and a template: [docs/second-author/](docs/second-author/brief-es.md). It describes what the assistant can answer and asks the author not to read the existing fixtures.

Waiting on:
- **Second author's questions: received and confirmed.** The owner supplied 20 questions on 2026-12-08, saved with their `author_intent` in [docs/second-author/questions-2026-12-08.json](docs/second-author/questions-2026-12-08.json). The file names the author as **Gemini, a language model**, not the person first planned. It is a different author from the fixtures', but lesson 13 must say so: model-written questions may be more regular than a committee's, the author wrote from the brief's list of options, and a language model writing the questions another language model answers may share its habits.
  - Expected answers were derived from `author_intent` alone, before the rule-based interpreter or any model saw the questions: 10 answerable (each validated and solved for every model it names), 7 refusals and 3 clarifications. For s11, s13, s14 and s15 the validator itself gives the expected refusal code.
  - Two codes are a judgement on the author's intent: s19 (a cap «un poco» looser, no value) is `clarify / limite_ambiguo`, the code for a percentage that is not clearly a cap; s20 (15 May 2024) is `clarify / fecha_no_es_cierre`.
  - The owner confirmed the expected answers on 2026-12-08; the file was committed then, before any model run, and is not to be edited.
- **A local model's weights.** The owner chose a local model. [scripts/llm_record.py](scripts/llm_record.py) is written: it calls an OpenAI-compatible server on localhost only (llama-server, `mlx_lm.server` or LM Studio, all installed), sends no key, uses temperature 0 and seed 0, builds both prompts from the code, and records prompts, raw replies, parsed JSON, the server's model list and the weights' origin (`--revision`). Four tests run it against a stand-in and a local stub server. The owner chose `mlx-community/Qwen4-35B-A3B-oQ4e-mtp`, already on disk at `~/.omlx/models/mlx-community/` (33 GB, revision `1818a053e7a73515b84be7661dd628c4db7e375f` in all 21 download records). Only oMLX serves its `qwen4_moe` architecture (`mlx_lm` 0.31 does not). Three things found on 2026-12-08:
  - oMLX 0.8.5 answers every request with HTTP 500 because its FastAPI and OpenTelemetry versions disagree; [scripts/omlx_launch.py](scripts/omlx_launch.py) starts it with that check fixed in-process.
  - The `safe` memory guard leaves 22 GB, too little; `balanced` is needed.
  - The model's repository includes Python code that oMLX must execute (`trust_remote_code`). The assistant did not enable that; the owner's own oMLX setup (`~/Documents/Qwen4/qwen4-local/mtp`, port 8916) already allows it and requires its own local key, which the recorder reads from `--api-key-env` and never records.
  So the owner starts the server and runs the recorder, once on the 30 fixtures plus the new questions:
  ```bash
  /opt/homebrew/Cellar/omlx/0.8.5/libexec/bin/python3.11 scripts/omlx_launch.py serve --base-path ~/Documents/Qwen4/qwen4-local/mtp --port 8916 --memory-guard balanced --headless
  python3 scripts/llm_record.py --base-url http://127.0.0.1:8916/v1 --model Qwen4-35B-A3B-oQ4e-mtp --revision mlx-community/Qwen4-35B-A3B-oQ4e-mtp@1818a053e7a73515b84be7661dd628c4db7e375f --api-key-env OMLX_API_KEY --out docs/llm-run-YYYY-MM-DD.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-....json
  ```
- Then: score, write lesson 13's results section, and add tests that rescore the committed run.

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

Run `python3 -m unittest discover -s tests -v` from the checkout. It runs 202 tests in about 90–150 seconds (196 pass, 6 skipped on 2026-12-08). The skipped tests regenerate the full boosting, archived-release, allocation (both product scopes), bridge and ISE extract results only when `FULL_REGENERATION=1` is set. On 2026-12-07 `FULL_REGENERATION=1 python3 -m unittest tests.test_allocation tests.test_bridge tests.test_calibration` passed 46 tests in about ten minutes. The networked coverage command needs access to datos.gov.co. No private data or previous chat history is required. The next task needs one recorded language-model run; the tests that score it read the recorded files and need no credentials or network.

`python3 scripts/archives.py replay` downloads 33.8 MB of archived SFC workbooks once into the ignored `data/raw/sfc-archive/`; the tests and the backtest read the committed panel and need no network. `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` reads the BIS policy rate from the committed `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz`, downloads DANE's ISE archive (396 files) once into the ignored `data/raw/ise-archive/`, then rebuilds the committed extract from the pinned files; DANE needs TLS 1.3, which the fetcher reaches through the system curl. `python3 scripts/calibration_fetch.py` queries three datos.gov.co datasets and needs network access; answers are cached under the ignored `data/raw/calibration-cache/`, and the committed snapshot makes everything else offline.
