# Public data and feasibility checkpoint

Primary source: Superintendencia Financiera de Colombia, Distribución de cartera por producto, [catalog and dictionary](https://www.datos.gov.co/d/rvii-eis8) and [JSON endpoint](https://www.datos.gov.co/resource/rvii-eis8.json).

Checked on 2026-12-03. The unfiltered dataset then contained 113,418 records and 141 distinct month-ends from January 2015 through September 2026. Use the fixed end date to compare results. The source can revise history.

The modeling panel uses tipo_entidad = 1 (banks), renglon = 5, and unicap 19 (corporativo), 20 (empresarial), or 21 (pymes). Keep positive gross balances and nonmissing current balances in [0, gross]. Use the reporting code, segment and month as the key. Reporting codes describe the public panel and may require mapping around mergers. Validate the candidate target (gross minus current) / gross against the applicable SFC reporting instructions before fitting a model.

| Segment | Distinct bank-months | Bank codes | Codes with all 141 months |
| --- | ---: | ---: | ---: |
| Corporativo | 3,052 | 26 | 18 |
| Empresarial | 3,189 | 26 | 19 |
| Pymes | 3,414 | 29 | 20 |

Across the segments: 9,655 unique keys and 29 bank codes. Eighteen codes have all months for all three segments. There are 9,404 observations with the same bank and segment at month t+3; 8,426 also have all twelve preceding months t−12 through t−1. These are historical coverage counts, before feature availability and economic-definition checks.

For later work: [SFC monthly releases](https://www.superfinanciera.gov.co/publicaciones/60950/) and [Banco de la República stability reports](https://www.banrep.gov.co/es/estabilidad-financiera/informes-especiales). Record each document's publication date when using it in a backtest. Public product balances identify arrears on outstanding portfolios. Margins and risk limits must be supplied separately as research assumptions.

## Refresh check, 13 December 2026

Checked on 2026-12-13 at 03:20 UTC, to score the decisions of July–September 2026 (HANDOFF, "refresh to the latest SFC release"). Each needs the arrears ratio three months after it, so the first, July, needs October 2026.

- **Nothing new is published.** The unfiltered dataset still has 113,418 records, and its last month-end is still 30 September 2026. The months June to September 2026 hold 820, 819, 813 and 816 rows.
- **No month was revised.** The catalog's `rowsUpdatedAt` is 2026-11-17 21:15 UTC, before the snapshot was retrieved on 2026-12-03. Re-running the panel query (`python3 scripts/coverage.py --save DIR`) returned the same 9,655 rows, with SHA-256 `a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c`, the committed snapshot's. Identical bytes mean identical balances, so no ratio changed.
- **Results are unchanged.** The forecasts, calibration, allocations, findings and demo stay as committed. The three decisions remain in `pending_plans`.

To repeat the check:

```sh
python3 -c "import json,urllib.request as u; print(json.load(u.urlopen('https://www.datos.gov.co/resource/rvii-eis8.json?%24select=max(fecha_corte),count(*)')))"
python3 scripts/coverage.py --save "$(mktemp -d)"   # compare the printed snapshot sha256
```

When October 2026 appears, extract it with `python3 scripts/coverage.py --save DIR --through 2026-10`. Every analysis then reads its window from the new snapshot ([the window follows the snapshot](#the-window-follows-the-snapshot)).

## December 2026 measurement audit

The extraction includes every reporting line within the date, bank-type and segment filters. All 9,655 input rows had line 5. The audit selects line 5 (the segment's own reporting line) and counts other lines separately to avoid adding future subtotals. Zero reported rows failed balance validation. A future reported row with an unusable balance is counted separately and excluded from valid calendar pairs.

For the four aging buckets use columns 5, 8, 12 and 14 (1–3, 3–6, 6–12 and over 12 months). Let B be their sum and A be gross minus current. A three-month-and-older bucket measure uses columns 8, 12 and 14 over gross. A strict day-count boundary requires the reporting instructions. Column 16 explicitly counts clients with more than 30 days in arrears. A borrower rate also needs a matching denominator of distinct clients. Combining client counts across banks or products can count the same person more than once. [SFC dictionary](https://www.datos.gov.co/api/views/rvii-eis8)

| Check on source decimal values | Rows |
| --- | ---: |
| A equals B exactly | 8,541 |
| Difference greater than zero and at most COP 1 | 1,013 |
| Absolute difference above COP 1 | 101 |
| Unusable or absent buckets | 0 |

Bank 7 has 251 nonzero differences and 55 above COP 1. Using binary floats and the test `abs((G-C)-sum(buckets)) > 1` reproduces the review's 122 flags. The decimal calculation gives 101. The largest absolute gap relative to gross is 3.99803 basis points (one basis point is 0.01 percentage points), corporativo, bank 7, March 2015. A exceeds B by COP 5,470,114,269.48. The source does not identify a cause. Retain both constructions and flag exceptions. The COP 1 threshold describes numerical size and carries no regulatory significance.

## Check against dated SFC releases

Use the archived July and August 2023 workbooks under [Saldos de cartera por producto](https://www.superfinanciera.gov.co/publicaciones/61036/). On the Total Sistema tab, column E is the aggregate for institution type 01. E302, E312 and E322 give Indicador por Mora for corporativo, empresarial and pymes. On Bancos, use columns whose institution prefix is 01 for comparisons by bank. The combined column on that tab also covers other institution types. Gross and current amounts are reported in pesos.

| Month | Segment | Published (%) | Snapshot sum(A) / sum(G) (%) | Snapshot minus published (bp) |
| --- | --- | ---: | ---: | ---: |
| Jul 2023 | Corporativo | 2.324597 | 2.336118 | +1.1522 |
| Jul 2023 | Empresarial | 4.759361 | 4.789792 | +3.0431 |
| Jul 2023 | Pymes | 8.612338 | 8.588416 | −2.3922 |
| Aug 2023 | Corporativo | 1.830492 | 1.841130 | +1.0638 |
| Aug 2023 | Empresarial | 4.945517 | 4.988762 | +4.3245 |
| Aug 2023 | Pymes | 8.588492 | 8.564456 | −2.4036 |

### Isolating the difference between releases

Within each archive, sum gross and current balances over individual bank columns with prefix 01 on the Bancos sheet. Blank balances contribute zero. The benchmark is the separately published *Indicador por Mora* cell on Total Sistema, column E. For these six cases, the largest absolute difference between $(\sum G-\sum C)/\sum G$ in the workbook and the published cell is $1.03\times10^{-9}$ basis points.

To isolate Banco de Occidente, start with the archived bank-level totals. Replace only bank 23's gross and current balances with their later values and recompute the ratio. This updates the numerator and denominator together. The six changes reproduce the signed differences in the preceding table to four decimals. The largest residual between this substituted ratio and the snapshot ratio is below $4.4\times10^{-13}$ basis points.

**Worked check.** In August 2023, the empresarial bank balances in the workbook yield 4.9455169013541%, and the published cell gives 4.9455169013520%. Substituting bank 23 moves the ratio up by 4.3244604843 basis points to 4.9887615062%. This accounts for the observed gap using a single bank's changed balances. The evidence identifies which inputs changed. It does not document the administrative reason or establish the target definition for every reporting date.

**Why the attribution works.** Let $P$ denote the published share, $W$ the reconstructed workbook share, $H$ the workbook share after substituting bank 23, and $S$ the later snapshot share. Adding and subtracting $W$ and $H$ gives $S-P=(W-P)+(H-W)+(S-H)$. The first term checks the formula within one publication. The second measures the effect of substituting the bank. The last captures remaining differences between vintages. Multiplying each term by 10,000 expresses the identity in basis points. The comparison command reports all three.

### Replay from a clean checkout

The canonical 2026 JSON snapshot is committed as gzip alongside the two original SFC workbooks. Both commands run offline from the repository root with standard Python:

```sh
snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
python3 scripts/coverage.py --replay "$snapshot"
python3 scripts/compare_archives.py "$snapshot"
```

The [manifest](coverage-2026-12-03.json) records the retrieval query, timestamp and SHA-256 of the uncompressed JSON bytes. The reader verifies that digest after decompression. The archive comparison checks each workbook against its pinned SHA-256. To compare with a future SFC vintage, run `python3 scripts/coverage.py --save data/raw` and pass the returned JSON path to the comparison command. Live extraction and separate caches remain available.

## Dated modeling table

`scripts/modeling_table.py` turns the frozen snapshot into one sorted row per reported bank, segment and month-end. Each row keeps the source balances, both overdue numerators, validity flags and the three-calendar-month label, with the dates on which the row and its label are assumed to have become public. From the repository root:

```sh
python3 scripts/modeling_table.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
```

This writes `data/processed/modeling-table-lag3-542103f08b87.csv` (ignored by Git, 2.5 MB) and prints the [manifest](modeling-table-2026-12-03.json). The CSV's SHA-256 is `542103f08b8782cb784931a601989ffbf69d783cbde34b1435b3315907854676`, and a test regenerates it from the committed snapshot. Pass `--lag-months 2` or `--lag-months 4` for the sensitivity tables. Amounts are exact decimal pesos as published. Ratios are rounded to 12 decimal places. Bucket gaps in basis points are rounded to six decimal places. A gap that rounds to zero is written as `0.000000` even when the exact peso gap is slightly negative; `bucket_gap_cop` keeps the exact signed value.

### What the source documents and what it does not

The units are the SFC's own labels: unicap 19, 20 and 21 read "CARTERA COMERCIAL CORPORATIVO", "EMPRESARIAL" and "PYMES", and line 5 repeats the segment name. The data come from Formato 453, *Distribución de saldo por productos*. Its instructions, as amended by [Circular Externa 031 de 2020](https://normograma.com/keralty/compilacion/docs/circular_superfinanciera_0031_2020.htm), make it monthly and due within five calendar days after the transmission deadline of the CUIF financial statements. [Circular Externa 002 de 2026](https://normograma.com/keralty/compilacion/docs/circular_superfinanciera_0002_2026.htm) repeals the format from 1 July 2028, when the MURIC loan reporting module replaces it. The series may therefore end or change definition then.

**Open limitation.** I could not locate the body of the instructions that assigns debtors to the three units or defines the day boundaries of the buckets. The commercial reference model in Annex 3 of the [Circular Básica Contable y Financiera](https://www.superfinanciera.gov.co/publicaciones/15466/) classifies commercial debtors by asset size. Nothing found here establishes that Formato 453's units follow that classification, or any sales-size rule, so the table uses the source labels only. Bucket columns are labelled in months. Column 16 is labelled "Número de clientes Mora > 30 días", which suggests that the first bucket starts after 30 days. That is an inference from labels, not a documented day count.

### Targets

- **Primary target:** `ratio_residual` = (G − C)/G. In both 2023 archives, the bank-level sums of G and C reproduce the published *Indicador por Mora* to within 1.03 × 10⁻⁹ basis points, so this is the published definition.
- **Sensitivity measure:** `ratio_3m_plus` = (columns 8 + 12 + 14)/G, the share in buckets of three months and older.
- **Bucket exceptions:** 101 rows have |(G − C) − buckets| > COP 1, all in the balanced panel. They stay in the table with `bucket_gap_over_1_cop` set. The primary target does not use the buckets, so these rows train normally. For the sensitivity measure, report results with and without rows whose origin or label is flagged (`target_bucket_gap_over_1_cop` marks the label).
- **Excluded observations:** a row with G ≤ 0, a current balance outside [0, G] or an unreadable amount stays in the table with `valid_balance` = 0 and blank ratios. It can be neither a feature row nor a label. There are none in the current snapshot. The tests cover the case.

### Release dates and the availability assumption

No SFC page lists release dates for this series. The evidence is indirect:

| Evidence | Month-end | Date | Days after month-end |
| --- | --- | --- | ---: |
| Last-modified time inside the archived July 2023 workbook | 2023-07-31 | 2023-10-09 | 70 |
| Last-modified time inside the archived August 2023 workbook | 2023-08-31 | 2023-11-09 | 70 |
| datos.gov.co `rowsUpdatedAt`, newest month in the dataset | 2026-09-30 | 2026-11-17 | 48 |

A workbook cannot have been published in its final form before its last modification. The two archives were therefore public no earlier than 70 days after month-end. The open-data portal shows that September 2026 was loaded within 48 days, but it keeps no history of earlier loads.

The table assumes that month-end *t* is public on the last day of month *t* + 3: 92 days for July. `available_on` dates the row and `target_available_on` dates its label. `usable_for_training(row, as_of)` accepts a labelled pair only if its label is public by `as_of`. A two-month lag would date July 2023 at 61 days, earlier than the archive evidence allows. It is the optimistic sensitivity case.

Labelled pairs usable for training at three forecast origins:

| Assumed lag | 2019-12-31 | 2022-12-31 | 2025-12-31 |
| --- | ---: | ---: | ---: |
| 2 months | 3,609 | 6,013 | 8,597 |
| 3 months (default) | 3,540 | 5,943 | 8,524 |
| 4 months | 3,471 | 5,874 | 8,451 |

**Horizon consequence.** With a three-month lag, the newest report at a decision date *d* is for month *d* − 3. Its three-calendar-month target is the month-end *d* itself. The current target therefore nowcasts the month that is ending. A forecast three months beyond the decision date needs a six-report-month target. The [measurement lesson](learning/01-balances-to-decisions.md) works through this. The project scores both and treats the forecast three months after the decision date as primary, because the optimizer's risk cap applies at the end of the allocation quarter. [Lesson 2](learning/02-forecast-evaluation.md) records the decision and scores carry-forward on both targets.

**Vintage.** All values come from the December 2026 vintage. Release dates are respected, but the values an analyst saw at the time may differ, as bank 23's revision of 2023 figures shows. Backtests on this table are pseudo-real-time and must not be described as real-time validation. The [archived releases](#archived-monthly-releases) below give the first-published values for 2015–2023.

### The window follows the snapshot

Every analysis reads its window from the snapshot it is given. Let $m^*$ be the newest month-end among the snapshot's reporting rows (`coverage.last_month`). Then:

- the window runs from January 2015 to $m^*$;
- a bank belongs to the balanced panel if it reports every month of that window in all three segments;
- a label at month $t+h$ is "beyond snapshot" when $t+h>m^*$;
- the decisions run from December 2017 to $m^*-3$ (`baseline.decision_months`), since the forecast target is three months ahead.

For the committed snapshot $m^*$ is September 2026: 141 months, 18 balanced banks, and 103 decisions ending in June 2026. `LAST_MONTH` in `scripts/coverage.py` only sets the default end of a new extraction. `python3 scripts/coverage.py --save DIR --through 2026-10` extracts through October instead. No other constant needs editing.

**A partly published month is refused.** If the SFC loads a month in pieces, a snapshot taken midway would move $m^*$ forward with only some banks in it. Then the scores would use a month whose system ratio is not the real one. So `coverage.last_month` checks the newest month before any score uses it. For each segment $s$, let $G_{t-1}$ be the previous month's gross by bank. The share kept is

$$k_s(t)=\frac{\sum_{i\text{ reports a positive gross in }t} G_{i,s,t-1}}{\sum_i G_{i,s,t-1}}.$$

The newest month passes if, in every segment, $k_s(m^*)$ is at least the lowest $k_s(t)$ of any earlier month in the same snapshot. Banks do stop reporting, so the bar is the snapshot's own worst month, not 100%. In the committed snapshot that worst month is February 2020, after Multibank (61) stopped reporting: 99.895% in empresarial, 99.964% in pymes and 99.969% in corporativo. September 2026 kept 100% in every segment. A month that fails raises `IncompleteRelease` in the baseline, the forecasts and the allocation. It is accepted only if someone records the reason in `coverage.EXPLAINED_DROPS`, for example a merger with its source. `python3 scripts/coverage.py --replay FILE` prints the newest month's shares beside the historical minimum, with `"complete"`. Saving and describing a partial snapshot are allowed, so it can be kept as evidence: `--save` still writes it and reports `"complete": false`, and `scripts/modeling_table.py` still builds its table. Only scoring refuses it.

The rule catches missing reporters, not reporters whose balances were loaded only in part. It also cannot catch a partial release that keeps exactly the banks of the previous month.

**Downloads keyed by revision.** `scripts/calibration_fetch.py` and `scripts/bridge_fetch.py` cache each query's answer together with the dataset's `rowsUpdatedAt` at the time. A cached answer is reused only when the live revision matches. Otherwise it is fetched again, so old rows cannot be filed under a new revision stamp. Caches written before this change carry no revision and are fetched again. The committed results do not read this cache; they replay the snapshots in `data/reference/`.

**What a newer snapshot can change.** Adding month $m^*+1$ adds labels and decisions. It can also remove a bank from the balanced panel if that bank does not report the new month. Membership is decided over the whole window, so the bank then leaves every decision's balanced-panel score, including old ones. The full panel never loses rows. A refresh therefore compares the balanced-panel membership of the two snapshots and reports any bank that left.

**Worked example.** Take a snapshot ending in October 2015, with bank 1 reporting January–October in all three segments and bank 2 only January–September. The window is January–October, so only bank 1 is balanced. Bank 1's August row has its label in November, after $m^*$, so it is "beyond snapshot". Add November for bank 1 alone: that label becomes "observed", and bank 2 is still out. `tests/test_window.py` runs this case, and also the committed snapshot with September 2026 removed: there the decisions end in May 2026.

**Check.** A snapshot ends in December 2026. (a) What is the last decision date? (b) A bank reports every month through November 2026 but not December. Is it in the balanced panel? (c) In November the empresarial gross was 100, of which that bank held 0.5. History's lowest share kept in empresarial is 0.99895. Is December accepted?

**Solution.** (a) September 2026, three months before December. (b) No. The window runs to December 2026, and the bank lacks that month. Its rows stay in the full panel. (c) No. December keeps $99.5/100=0.995<0.99895$ of empresarial, so `last_month` raises `IncompleteRelease`. The bank must be confirmed as having stopped reporting, with the reason recorded in `EXPLAINED_DROPS`, before December is scored.

### Coverage of the full and balanced panels

| Panel | Rows | Bank codes | Labelled pairs | Label not reported | Label beyond snapshot | Rows after a reporting gap | Bucket gaps > COP 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 9,655 | 29 | 9,404 | 29 | 222 | 6 | 101 |
| Balanced (18 codes) | 7,614 | 18 | 7,452 | 0 | 162 | 0 | 101 |

"Beyond snapshot" covers July to September 2026, whose labels fall after the September 2026 cut-off. "Not reported" labels come from series that stop or pause: for example, Multibank (61) ends in January 2020, and J.P. Morgan's corporativo series (64) has gaps of 9 and 7 months. `months_since_previous_report` exposes each gap, and missing months never receive rows. Restricting to the balanced panel removes every reporting gap. It also drops 1,952 labelled pairs (21% of them) from 11 bank codes. Together these banks held about 1.3% of the panel's gross balance in December 2025. The balanced panel therefore barely changes an exposure-weighted score, but it changes an equal-pair score and excludes the small and newer banks a model would otherwise learn from.

## Archived monthly releases

The [archive page](https://www.superfinanciera.gov.co/publicaciones/61036/), read on 2026-12-04 at 03:29 UTC, links one workbook per month. The [manifest](archive-manifest-2026-12-04.json) pins the 104 months from January 2015 to August 2023 with URL, filename, format, size, SHA-256, retrieval time, generation stamp and any identical Wayback Machine capture. It also records the 31 older links not used and the Wayback queries. No workbook after August 2023 is listed.

- **Extraction.** `scripts/archives.py` reads `.xlsx` with `zipfile` and the 35 legacy `.xls` files with the standard-library BIFF8 reader in `scripts/xls.py`. It keeps the corporativo, empresarial and pymes rows of the COMERCIAL block for every bank column with prefix 01 and rejects a workbook whose balance date differs from its listed month. The result, 6,953 bank–segment–month records, is committed as [archive-panel-2026-12-04.json.gz](../data/reference/archive-panel-2026-12-04.json.gz) and verified against the manifest digest on load.
- **Checks.** Rebuilding *Indicador por Mora* from the bank columns matches the Total Sistema cell within $10^{-6}$ bp in 99 workbooks and within 0.96 bp in the other five. The July and August 2023 bank sums equal the [earlier reconciliation](#isolating-the-difference-between-releases) within COP 0.01.
- **Release evidence.** Cell B5 of the Bancos sheet records when each workbook was generated, a lower bound on its publication. The 2015–2016 workbooks were all regenerated on 2017-02-22. From 2017 the median delay after month-end is 55 days (range 35–206), and nine months exceed the three-month lag. The 58 Wayback captures are byte-identical to the downloads, but most date from October 2022 and do not date first posting.
- **Revisions.** 292 of 6,953 cells differ from the December 2026 snapshot by more than COP 1, concentrated in Banco Pichincha, Bancolombia, Banco de Occidente and Davivienda. Five snapshot cells have no archived counterpart.
- **Replay.** `python3 scripts/archives.py replay` downloads the workbooks once (33.8 MB) into the ignored `data/raw/sfc-archive/`, verifies each SHA-256, re-extracts them and compares the panel digest with the manifest. On 2026-12-04 it reproduced `d600e3c7…` in five seconds from the cache. `python3 scripts/archives.py inventory` lists the page's current links.

[Lesson 6](learning/06-archived-releases.md) explains the vintages, the reader, the feasibility rule and the backtest on these releases.

## Calibration inputs

The [calibration manifest](calibration-manifest-2026-12-05.json) pins one snapshot, [calibration-17e9e8d16307.json.gz](../data/reference/calibration-17e9e8d16307.json.gz) (1.2 MB), fetched on 2026-12-05 with `python3 scripts/calibration_fetch.py`. Each source is a server-side SoQL aggregate whose query is recorded:

| Source | Dataset | Content kept | Span | Rows |
| --- | --- | --- | --- | ---: |
| Lending rates (historical) | [`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq) | Weekly disbursed amount and amount × rate by bank, credit type (*ordinario*, *preferencial o corporativo*) and company size | Jul 2022 – Aug 2026 | 24,754 |
| CUIF | [`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w) | Eleven accounts by bank, all currencies: commercial gross and category A balances, their allowances, written-off commercial loans, interest expense and interest-bearing liabilities | Jan 2016 – Sep 2026 | 40,609 |
| CDT rates | [`axk9-g2nh`](https://www.datos.gov.co/d/axk9-g2nh) | Monthly issued amount and amount × rate by bank, branches (900) and treasury (910) | Jan 2018 – Dec 2026 | 5,040 |

- **Publication.** The latest-weeks lending dataset (`qzsc-9esp`) showed the week ending 2026-11-27 on 2026-12-04, and CDT rates for 2026-12-02 were present on 2026-12-04; both are assumed public one month after month-end. The CUIF's September 2026 month was loaded on 2026-11-17 (48 days), and it gets the three-month lag used for Formato 453.
- **Quality.** 3,383 CUIF (month, bank, account) keys appear more than once (3,066 twice and 317 three times, 3,700 extra rows across the eleven accounts), all with identical values; they collapse, and a conflicting duplicate would raise. Year-to-date income and expense accounts are differenced into monthly flows, with January its own flow. None of the interest or liability accounts used ever appears with an explicit zero, so an account missing from a month the bank reported counts as zero; for example, bank 67 omits 510300 interest in 23 months between January 2023 and September 2026.
- **Units.** Rates are effective annual percentages. CUIF values are pesos. The CDT amount unit is not documented on the portal and only weights the rate.
- **Regulation.** The reference model used to interpret allowances as 12-month expected losses is Annex 1 of Chapter XXXI of the Circular Básica Contable y Financiera, pinned by SHA-256 in the manifest.
- **Portal behaviour.** Large aggregates take 5–45 seconds each, and parallel requests were reset. The fetch caches every answer under the ignored `data/raw/calibration-cache/` and retries with backoff, so an interrupted run resumes.

- **Product scope.** The primary report, [calibration-matched-2026-12-07.json](calibration-matched-2026-12-07.json), subtracts overdrafts and business credit cards from the lending-rate cells. It uses the product rows pinned in the [Formato 88 bridge snapshot](#formato-88-bridge-inputs), which come from the same `w9zh-vetq` release, and records their volume shares: 37.9% and 4.2% of *ordinario* firm volume. The all-products report, [calibration-2026-12-05.json](calibration-2026-12-05.json), regenerates byte for byte with `--products all_products`.

[Lesson 7](learning/07-calibration.md) derives the margin, the size-to-segment mapping, the product scope and the caps from these inputs.

## Formato 88 bridge inputs

`python3 scripts/bridge_fetch.py` pins [bridge-5f17716a9bbb.json.gz](../data/reference/bridge-5f17716a9bbb.json.gz) (2.3 MB, SHA-256 `5f17716a9bbb940f42b3ab62f062dc13b5336ce98bd9c1d446d00b004d32314b`), fetched on 2026-12-07. Both parts are server-side SoQL aggregates, fetched through the calibration query and cached under the ignored `data/raw/calibration-cache/`:

| Part | Dataset | Content kept | Span | Rows |
| --- | --- | --- | --- | ---: |
| `formato88` | [`yvb2-ppaa`](https://www.datos.gov.co/d/yvb2-ppaa), *Tasas de Interés Activas – Informe Semanal* (Formato 88) | Weekly amount and amount × rate by bank, capture unit and type: commercial unit 11 (*ordinario*, *preferencial o corporativo*, *de tesorería*) and the unit 12 overdraft and business-card lines | May 2002 – Jun 2022 | 87,726 |
| `outside_f88_products` | [`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq) | The two *Comercial ordinario* products Formato 88 reported outside commercial credit, by date, bank, type, size and product | Jul 2022 – Aug 2026 | 24,179 |

- **Scope.** The current format includes overdrafts ("Sobregiro en cuenta corriente persona jurídica o persona natural", 37.9% of *ordinario* volume from July 2022 to August 2026) and business cards ("Tarjeta de crédito empresarial", 4.2%) in *Comercial ordinario*. Product-matched rates subtract them from the calibration totals, and the product rows come from the same release (rows updated 2026-12-04T23:23:06).
- **Units.** Formato 88 amounts are in thousands of COP. The bridge compares rates, which are effective annual percentages in both formats, and uses amounts only as weights.
- **Fields.** Formato 88 has no company size, product or collateral field. Its last update was 18 January 2024.
- **Portal behaviour.** A full product breakdown of `w9zh-vetq` timed out repeatedly. Fetching only the two excluded products was reliable.

[Lesson 10](learning/10-bridging-sources.md) checks the junction and tests the size-free mapping.

## Assistant source registry

`python3 scripts/sources_fetch.py docs/sources-2026-12-07.json` pins the public metadata of the five datasets the assistant cites. It reads `https://www.datos.gov.co/api/views/<id>.json` for `rvii-eis8`, `w9zh-vetq`, `mxk5-ce6w`, `axk9-g2nh` and `yvb2-ppaa`.

- **Retrieved.** 7 December 2026, about 19:55 UTC. Each entry records its own retrieval time and the portal's `rows_updated_at`.
- **Fields.** URL, publisher, title, description, the role the dataset plays in the project, and the pinned snapshot that uses it.
- **Publisher.** Every entry is published by "Superintendencia Financiera de Colombia - SUPERFINANCIERA, Bogotá D.C.". No Banco de la República source is cited, because its IBR dataset returned HTTP 403 (see the handoff).
- **Use.** A citation passes the attribution check only if it quotes its source's pinned title or description verbatim. The metadata may change on the portal; the registry fixes what was there on the retrieval date.

[Lesson 11](learning/11-spanish-assistant.md#5-attribution-every-citation-resolves-to-a-dated-public-passage) describes the check.

## Commercial arrears by credit type: source audit

Formato 88 (`yvb2-ppaa`, 2002–2022) prices commercial lending in three credit types: *ordinario*, *preferencial o corporativo* and *de tesorería*. A two-segment backtest before 2015 would also need, for the same two categories, gross and overdue balances each month: the arrears ratio a plan is forecast and scored on. On 7 December 2026 we searched for such a series, or for a proxy that could be validated. **None exists in the public sources checked.** `python3 scripts/credit_type_audit.py docs/credit-type-audit-2026-12-07.json` records the machine-checkable evidence in [credit-type-audit-2026-12-07.json](credit-type-audit-2026-12-07.json). It needs network access, and the archived workbooks are cached under the ignored `data/raw/sfc-archive/`.

**Definitions.** The SFC's notes to its rate report ([publicación 60956](https://www.superfinanciera.gov.co/publicaciones/60956/), read 2026-12-07) define commercial credit as everything that is not housing, consumer or microcredit. Within it:
- *preferencial o corporativo* is a loan of more than 30 days to a client who "posee los elementos necesarios para entrar a pactar una tasa de interés", that is, one who can negotiate the rate;
- *tesorería* is the same kind of client at 30 days or less;
- *ordinario* is the residual.

The classification describes a disbursement's pricing. Formato 453's *corporativo*, *empresarial* and *pymes* are portfolio segments by firm. Their assignment rule is not published ([open limitation](#dated-modeling-table)). The current rate data show that the two classifications differ. In `w9zh-vetq` disbursements from July 2022 to August 2026, without overdrafts and business cards (COP 1,115 trillion):
- 20.5% of *preferencial o corporativo* volume went to firms that are not large;
- 54.3% of large-firm volume was *ordinario*.

The word *corporativo* in both sources does not make them the same loans.

| Source | Id or URL, retrieved 2026-12-07 | Fields | Coverage | Arrears by credit type? |
| --- | --- | --- | --- | --- |
| SFC, *Distribución de cartera por producto* (Formato 453) | [`rvii-eis8`](https://www.datos.gov.co/d/rvii-eis8), rows updated 2026-11-17 | Gross, current and overdue balances by age bucket, clients in arrears and ratings, by entity, capture unit and row | Monthly, January 2015 – September 2026; no row before 2015 | **No.** Commercial credit is split by firm size (corporativo, empresarial, pymes, microempresa), sector (official, financial, construction), product (factoring, financial leasing) and foreign currency. No row names a credit type. |
| SFC, archived *saldos de cartera por producto* workbooks | [Archive page 61036](https://www.superfinanciera.gov.co/publicaciones/61036/), the 31 links before 2015 listed in the [archive manifest](archive-manifest-2026-12-04.json) | Gross, current and overdue balances by product, for consumer, housing, residential leasing and microcredit | June 2008 – June 2011 in one file, quarterly to December 2012, monthly 2013–2014 | **No.** They contain no commercial segment at all. The only *COMERCIAL* label heads residential leasing. No workbook names a size segment or a credit type. |
| SFC, *Saldo de las captaciones y colocaciones por municipios* | [`u2wk-tfe3`](https://www.datos.gov.co/d/u2wk-tfe3) | Loan balances by entity and municipality; commercial loans by risk category A–E and by collateral (*garantía idónea* or other); allowances | Quarterly, March 2006 – September 2026 | **No.** It splits commercial credit by collateral, which Formato 88 does not report, and by risk rating, not by days past due. |
| SFC, CUIF financial statements | [`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w) | Accounts by entity and currency | Monthly, January 2016 – September 2026 | **No.** Commercial loans are reported in total and by risk category, and the series starts after 2015. |
| SFC, lending-rate datasets | [`yvb2-ppaa`](https://www.datos.gov.co/d/yvb2-ppaa), [`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq), [`qzsc-9esp`](https://www.datos.gov.co/d/qzsc-9esp), [`9qzn-d9we`](https://www.datos.gov.co/d/9qzn-d9we) | Rate, amount and number of disbursements by credit type (and, from July 2022, size and product) | 2002 – 2026 | **No.** They hold disbursements, not balances or arrears. |
| Other SFC datasets on datos.gov.co | Catalog search for *cartera*, *mora*, *calidad de cartera*, *cartera vencida*, *preferencial*, *crédito comercial*, *indicador de calidad*, *tipo de crédito*, *formato 341* and *cartera por modalidad*: 31 SFC datasets | Pensions, insurance, cards, complaints, rates, inclusion | — | **No.** Only `rvii-eis8` holds arrears. |
| Banco de la República, *Reporte de Estabilidad Financiera*, September 2014, and *Informe especial de riesgo de crédito*, March 2014 | [ref_sep_2014.pdf](https://www.banrep.gov.co/sites/default/files/publicaciones/archivos/ref_sep_2014.pdf), [iepref_mar_4_2014.pdf](https://www.banrep.gov.co/sites/default/files/publicaciones/archivos/iepref_mar_4_2014.pdf) | Analysis of credit risk, of households and of the private corporate sector | Semiannual and occasional | **No.** Neither report mentions *preferencial*. Firm-level analysis uses Formato 341, which is not public, and *sector corporativo* means all private firms. |
| Banco de la República, loan statistics | [Cartera](https://www.banrep.gov.co/en/node/50331) | Gross loans by type (commercial, consumer, housing, microcredit) and net loans, weekly and monthly | From 2002 | **No.** Balances only, no arrears, and commercial credit is not split. The Spanish statistics page answered with a bot-manager block and was not retried. |
| SFC Formato 341, *Informe individual por deudor* | Defined in the Circular Básica Contable y Financiera | Loan-level ratings, allowances and borrower data | Quarterly | **Not public.** Supervisors and Banco de la República use it; it is not published as data. |

**Why no proxy qualifies.**
- A proxy needs a real credit-type series somewhere to be validated against. None exists at any date: Formato 453 has never split arrears by credit type, and the rate data hold disbursements only.
- The proxy suggested in the handoff, a balance-weighted mix of Formato 453 size segments, cannot be built before 2015, because those segments start in January 2015 in both the open data and the archive. It would also assume the very size-to-type mapping the cross-tabulation above contradicts.
- The pre-2015 sources that do split commercial credit, by collateral in `u2wk-tfe3`, have no matching rates in Formato 88.
- A single total commercial series would give both segments the same arrears ratio, which removes the risk trade-off the allocation studies. [Lesson 10, section 8](learning/10-bridging-sources.md#8-closing-the-backward-extension) shows why.

The backward extension is therefore closed.

## Macroeconomic predictors: policy rate and ISE

Retrieved 2026-12-07 for [lesson 12](learning/12-macro-predictors.md). `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` downloads every file once into the ignored `data/raw/ise-archive/`, pins it by SHA-256 in [the manifest](macro-manifest-2026-12-07.json), and writes the committed extract. With the manifest present it refuses any file whose digest changed.

| Series | Source, retrieved 2026-12-07 | Unit and frequency | Coverage | Publication date | Revisions |
| --- | --- | --- | --- | --- | --- |
| Monetary policy rate | BIS central bank policy rates, `WS_CBPOL`, series `D.CO` ([API](https://stats.bis.org/api/v1/data/WS_CBPOL/D.CO?format=csv&startPeriod=2014-01-01)), compiled from Banco de la República ("1 day repo rate") | Percent per year, daily, the rate in force | 2014-01-01 to 2026-11-20, 64 changes | Announced at the board meeting, in force from the next business day: public on every day it is in force | None |
| *Indicador de Seguimiento a la Economía* (ISE) | DANE, [current release](https://www.dane.gov.co/index.php/estadisticas-por-tema/cuentas-nacionales/indicador-de-seguimiento-a-la-economia-ise) and [release archive](https://www.dane.gov.co/index.php/estadisticas-por-tema/cuentas-nacionales/indicador-de-seguimiento-a-la-economia-ise/historicos-ise-comunicados-y-boletines): 396 workbooks, bulletins and press releases | Index (base 2005, then 2015), monthly; the seasonally and calendar adjusted total is used | Releases for April 2014 – September 2026, all 150; 148 from a workbook index, and September 2014 (4.3%) and June 2015 (3.1%) as printed in the release text, which is all the page offers | Printed on the bulletin cover (145 releases) or press release (5), 44–78 days after the month ends (median 49); workbook footnotes (49 months, 2014–2019) agree | Every release revises the history; first prints differ from the September 2026 vintage by 0.71 points of annual growth on average |

**Access.** Banco de la República's statistics pages (for example `/es/estadisticas/tasa-de-politica-monetaria`) returned a bot-manager challenge on 2026-12-07, and a datos.gov.co catalog search for the policy rate and the ISE found neither (it lists Banco de la República's IBR, DTF and UVR, and the SFC's money-market rates by bank). The BIS series was therefore used. Three decisions were checked against the bank's own announcements: 3.0% decided on 17 December 2021 (in force in the BIS series from 18 December), the September 2021 start of tightening from 1.75%, and 13.25% decided on 28 April 2023 (in force from 2 May). The BIS query has no end date, so a later download adds days and changes the file. The CSV used here is therefore committed, gzip-compressed with a fixed timestamp, as `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz` (17 KB); the manifest names it, and the fetcher replays from it and refuses it if its SHA-256 differs from the pinned one. DANE's server accepts only TLS 1.3, which Python 3.9 built on LibreSSL 2.8 cannot negotiate, so the fetcher falls back to the system `curl` for it.

**Reading the releases.**
- The 2015–2017 workbooks are write-protected with Excel's default key. `xls.decrypt` implements RC4 encryption version 1.1 ([MS-OFFCRYPTO] 2.3.6.2; clear-text records per [MS-XLS] 2.2.10) and checks the key against each file's verifier.
- Two layouts occur: a vertical table (year and month in the first columns) until September 2020 except March 2018, and a horizontal table (years and months across, activities down) in March 2018 and from October 2020. Years are assigned from the order of the months; the January 2020 workbook labels its 2020 rows "2019", which is recorded in the extract.
- Growth is computed from each release's own index, $100(I_m/I_{m-12}-1)$. Releases before 2018 round the index to one or two decimals. At an index near 150, rounding each value by at most 0.05 moves growth by less than 0.07 point.
- September 2014 and June 2015 have no workbook. `printed_growth` reads the seasonally adjusted growth the release prints in words and keeps its one decimal: 4.3% (press release `CP_ISE_sep2014.pdf`, published 15 December 2014) and 3.1% (bulletin `bol_ISE_jun2015.pdf`, published 10 September 2015; the press release agrees). Each record names its source in `growth_from`, and the extract lists both under `problems`. Without them, the feature on 30 September 2015 would have returned May 2015's 3.33% instead of June's 3.1%.
- A date is accepted only if it falls after the reference month and within six months. This rejects two press-release covers with a wrong year (December 2014's prints 17 March 2014; October 2015's prints 4 January 2015); their bulletins give 17 March 2015 and 4 January 2016.
