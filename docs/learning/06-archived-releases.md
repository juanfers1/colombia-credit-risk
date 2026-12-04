# What could an analyst actually have seen? Backtesting on archived releases

Every earlier lesson used one file: the December 2026 snapshot of the SFC's Formato 453 data. It respects an *assumed* release lag, but every value in it is the latest revision. An analyst forecasting in September 2021 saw the workbook the SFC published then, not the 2026 corrections. This lesson rebuilds what was published month by month from 104 archived SFC workbooks. It then reruns the model comparison on the values available at each decision and checks whether the ranking holds.

## 1. Vintages, releases and information sets

A **release** is a document published once: here, the monthly workbook *Saldos de cartera por producto*. Each workbook reports one month-end $t$ for every bank. A **vintage** is the set of values as they stood on a given date. A value can be **revised**: the SFC later publishes a different number for the same bank, segment and month. The open-data snapshot contains only the latest vintage.

Write $x^{(v)}_{i,t}$ for the balance of bank–segment $i$ in month $t$ as it stood at date $v$. Two vintages matter:

- **First release.** $x^{\text{arc}}_{i,t}$ is the value printed in the archived workbook for month $t$. Its workbook states a generation timestamp $\gamma_t$ in cell B5 ("Fecha de Generación").
- **Revised.** $x^{\text{rev}}_{i,t}$ is the value in the December 2026 snapshot.

An **information set** $\mathcal F_d$ is everything a forecaster could use at decision date $d$ (a month-end). Lesson 2 assumed $\mathcal F_d=\{x^{\text{rev}}_{i,t}: t\le d-L\}$ for a lag of $L$ months. That set is *pseudo-real-time*: the timing is respected, but the values come from the future. The archived set is

$$
\mathcal F^{\text{arc}}_d(\delta)=\{x^{\text{arc}}_{i,t}: t\le d-L\},\qquad\text{provided }\gamma_t+\delta\le d\text{ for every such }t .
$$

Here $\delta\ge0$ is a release delay in days. The generation date is a **lower bound** on publication. A file cannot have been downloaded before it existed, but it may have been posted later. No SFC page records posting dates, so $\delta$ is unknown. The backtest uses $\delta=0$ (posted the day it was generated) and $\delta=31$ (one month later) as sensitivity bounds. A decision date is **feasible** if the condition holds. Otherwise the assumed lag was not available and the date is dropped. `feasible(decision, lag, released, delay)` in `scripts/realtime.py` implements the condition.

**The truth vintage is a separate choice.** A forecast for month $d+3$ is scored against an outcome $y_{i,d+3}$, either the first release or the revised value. Inputs answer the question "what could I see?". Truth answers "what am I trying to predict?". A risk cap set from a published report would be judged on the first release. A supervisor reviewing a breach later would see the revised value. The backtest crosses both input vintages with both truths.

## 2. The archive

The [archive page](https://www.superfinanciera.gov.co/publicaciones/61036/) was read at 2026-12-04 03:29 UTC. It lists dated workbooks back to 2008. The project uses the 104 months from January 2015 to August 2023, the overlap with the snapshot's reporting window. Older links are recorded but not used. No workbook after August 2023 is listed. Every file's URL, label, filename, format, size, SHA-256, retrieval time and generation stamp is in the [manifest](../archive-manifest-2026-12-04.json). The files total 33.8 MB. They are 35 legacy `.xls` files (up to January 2022) and 69 `.xlsx` files.

**What the generation stamps show.** All 24 workbooks for 2015 and 2016 were generated between 09:05 and 11:39 on 22 February 2017. They are later regenerations, not first releases. Their values were still public before the first decision date (December 2017), so they are valid inputs, but their stamps say nothing about the 2015–2016 release lag. From January 2017 on, the delay from month-end to generation has a median of 55 days, a minimum of 35 and a maximum of 206. The three-month lag allows 92 days (for a 31-day month). Nine months since 2017 exceed it: April 2018, November and December 2019, February to June 2020 and July 2021.

**What the Internet Archive adds.** The Wayback Machine holds captures of 58 of the files. For each one, the earliest capture whose SHA-1 digest equals the downloaded file is recorded as `identical_wayback_capture`. All 58 match. Most were captured on 13 October 2022, so the captures show the files have not changed since then. They do not date the first posting. Two captures of the archive page are more informative. On 8 March 2022 the newest month listed was November 2021, and on 13 October 2022 it was July 2022. Both are consistent with the generation stamps (17 January and 6 October 2022).

**Reading the files.** The `.xlsx` files are ZIP archives of XML, which `zipfile` and `xml.etree` read. The `.xls` files are BIFF8 workbooks inside an OLE2 *compound file*: a small FAT file system packed into one file. Its header gives the sector size and the sectors holding the *file allocation table* (FAT). The FAT is a linked list: entry $k$ names the sector after sector $k$, so a stream is read by following its chain until the end marker. Streams under 4,096 bytes live in a mini-stream with its own table. The workbook stream is a sequence of records $(\text{type},\text{length},\text{body})$. Text cells point into a shared string table. When a record would exceed 8,224 bytes, it continues in CONTINUE records. A string split across a boundary restates its width flag (8-bit or UTF-16) at the start of the CONTINUE record. Numbers come as 8-byte doubles or as compact 30-bit **RK** values. `scripts/xls.py` implements this in about 200 lines of standard-library Python, citing the [MS-CFB] and [MS-XLS] specifications.

**Check.** An RK value of 4,939 is $1001101001011_2$. Bit 0 says "divide by 100", bit 1 says "the remaining 30 bits are a signed integer". What number is stored?

**Solution.** $4939=4\cdot1234+3$, so both flag bits are set and the integer is $4939\gg2=1234$. The value is $1234/100=12.34$. `test_rk_numbers` checks this and the other three encodings.

**Every extraction is checked against the workbook's own published indicator.** `extract` finds the COMERCIAL block's corporativo, empresarial and pymes rows by their labels, not by fixed cell addresses, since rows move between years. It sums gross ($G$) and current ($C$) balances over the individual bank columns with prefix 01, excluding the 01-999 aggregate. It then compares $(\sum G-\sum C)/\sum G$ with *Indicador por Mora* in column E of the Total Sistema sheet. In 99 of the 104 workbooks every segment agrees within $10^{-6}$ basis points. The other five (January to March 2015, October 2016 and August 2017) agree within 0.96 bp, the largest gap being March 2015 corporativo. A workbook whose balance date differs from its listed month is rejected. For the two 2023 workbooks already pinned in the repository, the extracted bank sums agree with the [earlier reconciliation](../data.md#isolating-the-difference-between-releases) to within 0.01 COP.

## 3. How large are the revisions?

Matching the 6,953 archived bank–segment–month cells to the snapshot:

| Measure | Value |
| --- | ---: |
| Archived cells (all matched in the snapshot) | 6,953 |
| Snapshot cells absent from the archive | 5 |
| Cells where $G$ or $C$ changed by more than COP 1 | 292 (4.2%) |
| Cells whose ratio moved more than 1 bp / 100 bp | 268 / 70 |
| 99th percentile of absolute ratio revision | 103 bp |
| Monthly exposure-weighted mean absolute revision, median / maximum | 0.52 / 10.66 bp |

Revisions are rare but large. Over 95% of cells are unchanged, but the 268 cells revised by more than 1 bp moved by a median of 39 bp. Four banks account for 257 of the 292 changed cells: Banco Pichincha (146), Bancolombia (51), Banco de Occidente (36) and Davivienda (24). The five snapshot-only cells are bank 51's three segments in January 2021 (Ban100 S.A. in the snapshot; the archived workbooks call it Procredit, then Credifinanciera, then Bancien), Banco Pichincha corporativo in March 2022 and bank 66's pymes in May 2022. `revisions` in `scripts/realtime.py` regenerates the table, and a test checks it against the [recorded results](../realtime-2026-12-04.json).

## 4. Design of the comparison

For each target (the primary forecast at $d+3$ and the nowcast at $d$), each assumed lag $L\in\{2,3,4\}$ and each delay $\delta\in\{0,31\}$:

1. **Candidate dates** run from December 2017 to May 2023 for the primary target: 66 month-ends whose origin month $d-L$ and target month $d+3$ both have an archived workbook. Decisions after May 2023 have no archived outcome. This is the period with insufficient archive data.
2. **Feasible dates** keep candidates whose information set $\mathcal F^{\text{arc}}_d(\delta)$ exists.
3. **Two forecasts per model.** Each of carry-forward, direct ridge, boosting, gross only and the dated component selector is refit at every date twice. The first uses the revised panel, as before. The second uses the archived panel alone. Both runs use the same code (`components.forecasts` and `boosting.evaluate_boosting`), the same features, the same tuning windows and the same lag rule.
4. **Matched scoring.** At each date, only pairs that both input panels can forecast are scored. Every regime uses the same weight, the revised gross balance at the origin. A change in score therefore comes from predictions or outcomes, never from a different set of banks or weights.

Feasible primary-target dates:

| Lag | $\delta=0$ | $\delta=31$ | Infeasible at $\delta=0$ |
| ---: | ---: | ---: | --- |
| 2 | 39 | 0 | 27 dates |
| 3 | 56 | 38 | Jul–Aug 2018, Feb–Mar 2020, May–Sep 2020, Oct 2021 |
| 4 | 61 | 56 | Aug 2018, Mar 2020, Jul–Sep 2020 |

At $\delta=31$ the two-month lag never holds, so the optimistic case in earlier lessons was not achievable even once. The three-month default failed for most of 2020.

**Why a later release cannot enter an earlier decision.** Write the forecast as $\hat y_d=f(\mathcal D_d)$, where $\mathcal D_d$ is the set of archived rows the code reads. Two hypotheses make $\hat y_d$ a function of $\mathcal F^{\text{arc}}_d(\delta)$ alone. (H1) $\mathcal D_d$ contains only months $t\le d-L$. (H2) Every such month satisfies $\gamma_t+\delta\le d$. H2 is the feasibility filter. H1 is enforced by the dated feature and training-label checks of lessons 2–5. `test_later_release_cannot_change_an_earlier_forecast` verifies it end to end for all five models. It halves every current balance in October 2021, the first month beyond the lag-3 limit for 31 December 2021, and requires identical forecasts at that decision. Since the altered rows do enter the modeling table, an accidental read would change a forecast. A revision cannot leak in either: an archived row for month $t$ comes only from month $t$'s workbook, so archived inputs never contain a later correction.

## 5. Tracing one decision

Take Bancolombia (bank 7) pymes at the decision date 30 September 2021, lag 3, primary target.

- **Origin.** The newest month allowed is June 2021. Its workbook was generated on 26 August 2021, 35 days before the decision. July 2021's workbook was generated on 9 November 2021. It was unavailable, and the lag rule excludes it anyway.
- **What was published.** The June workbook reports $G=$ COP 11,667,576,706,642.1 and $A=G-C=$ COP 843,656,605,710.2. The ratio is $r^{\text{arc}}=7.23078\%$.
- **What the snapshot says now.** $G=$ COP 12,261,308,505,485.2 and $A=$ COP 828,312,772,048.7, so $r^{\text{rev}}=6.75550\%$. The revision lowered the ratio by 0.47528 pp. The ratio is a quotient, so both terms moved. Lesson 2's Shapley split attributes −0.12832 pp to the smaller numerator and −0.34695 pp to the larger denominator. Most of the revision came from about COP 594 billion of gross balance added later.
- **Forecast.** Carry-forward predicts the origin ratio: 7.23078% from what was published and 6.75550% from the snapshot.
- **Outcome.** December 2021, whose workbook was generated on 24 February 2022, is 6.00250% in both vintages ($A=$ COP 755,991,108,282.9, $G=$ COP 12,594,595,032,642.4).
- **Error.** Prediction minus outcome is +1.22827 pp with archived inputs and +0.75300 pp with revised inputs. The squared errors are 1.50866 and 0.56700 pp². The revision alone accounts for 0.94 pp² of this pair's loss. A pseudo-real-time backtest credits the forecaster with information they did not have.

**Check.** Move the decision one month later, to 31 October 2021. Which month is the origin under lag 3? Is the date feasible at $\delta=0$? What would a real analyst have had, and why does the backtest drop the date instead?

**Solution.** The origin is July 2021, whose workbook was generated on 9 November 2021, nine days after the decision. The date is infeasible, and it appears in the table above as Oct 2021. The analyst's newest report was June 2021, four months old. Using it would test a lag-4 rule on that date. The backtest keeps one rule per row of results and reports the gap, so a lag claim is never scored on dates where it fails. The lag-4 rows show the cost of the more cautious rule.

## 6. Results

Primary target, full panel, $\delta=0$, revised truth. The figures are exposure RMSE in percentage points (lower is better), with revised inputs → archived inputs on the same dates and pairs:

| Lag (dates, pairs) | Carry-forward | Direct ridge | Boosting | Gross only | Selected |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 (39, 2,619) | 1.3684 → 1.4083 | 1.3752 → 1.4109 | 1.3948 → 1.4268 | 1.3646 → 1.3915 | 1.3718 → 1.4089 |
| 3 (56, 3,746) | 1.4806 → 1.5163 | 1.4966 → 1.5243 | 1.5118 → 1.5442 | 1.4741 → 1.5059 | 1.4956 → 1.5229 |
| 4 (61, 4,066) | 1.5871 → 1.6189 | 1.6190 → 1.6516 | 1.6475 → 1.6556 | 1.5782 → 1.6086 | 1.6131 → 1.6463 |

These are not comparable with the 103-date figures in lessons 2–5, since the dates differ. Only the rows within this table are comparable.

**Archived inputs are worse for every model, at every lag.** At lag 3 the paired mean exposure MSE difference, archived minus revised inputs, is +0.107 pp² per date for carry-forward and between +0.082 and +0.099 for the learned rules. Archived inputs win on only 14–29% of dates. Scoring against the first release instead does not reverse this. At lag 3, carry-forward goes from 1.4884 to 1.5241 and gross only from 1.4823 to 1.5141. All ten lag-3 figures are about 0.008 higher than with revised truth. The revised value of month $t$ predicts even the *first release* of month $t+6$ better than month $t$'s own first release does. Some revisions therefore correct a balance that later reports already carry correctly.

**The ranking does not change.** At lag 3 the order is the same in both regimes: gross only, carry-forward, selected, ridge, boosting. The paired gain of gross only over carry-forward is −0.019 pp² per date with revised inputs and −0.032 with archived inputs, winning on 55% and 52% of dates. At lag 2 the gain grows from −0.010 to −0.047. The learned rules close part of their gap to carry-forward with archived inputs. The ridge excess at lag 3 falls from +0.048 to +0.024 pp², since carry-forward copies a mis-stated origin exactly, while a fitted correction partly offsets it. None overtakes carry-forward. Gross only remains a variant chosen after seeing this period's results. Lesson 5's selector, which chose it without hindsight, still loses.

**Downside.** At lag 3 the exposure shortfall (mean of $(y-\hat y)_+$) of carry-forward rises from 0.4268 to 0.4320 pp. Gross only rises from 0.4418 to 0.4446 pp. Ridge (0.4040), boosting (0.4026) and the selector (0.4161) stay below carry-forward with archived inputs, as before.

**Sensitivity.** At $\delta=31$ and lag 3 (38 dates), carry-forward is 1.4760 → 1.5158 and gross only 1.4708 → 1.5092, with the same ordering. The lag-3 nowcast (59 dates) moves from 1.0615 to 1.1072 for carry-forward and from 1.0599 to 1.1004 for gross only.

**Limits.** The archive ends in August 2023, so the 37 decisions from June 2023 to June 2026 are scored only on the revised snapshot. Release dates are bounded below by generation stamps, not observed. The 2015–2016 stamps record a 2017 regeneration. The weights stay revised in every regime, which isolates the forecast but is not what a risk manager would have weighted by at the time. The overlap between forecast windows still makes the 56 dates far fewer than 56 independent tests.

## 7. Check your understanding

1. Why is the generation stamp a lower bound and not an estimate of the release date? Which assumption would make the lag-3 results *optimistic*?
2. A colleague proposes scoring the archived-input forecasts on the archived pairs and the revised forecasts on the revised pairs, each with its own weights. What could change in the comparison that has nothing to do with the inputs?
3. In the Bancolombia trace, suppose the June revision had changed only the numerator, by the same −0.12832 pp. Recompute the carry-forward squared error with archived inputs.

**Solutions.**

1. The workbook existed from the stamp onward, but nothing records when it was posted. $\delta=0$ assumes posting on the stamp date, the earliest possible, so every feasibility verdict at $\delta=0$ is the most permissive one consistent with the evidence. A larger true delay removes dates, as the $\delta=31$ rows show.
2. The set of scored banks and their weights. A bank present in one vintage only (bank 51, Ban100 S.A., in January 2021, for example) would contribute to one score and not the other. The difference would then mix forecast quality with composition. Matching keys and fixing the weights removes that term.
3. The archived origin ratio would be $6.75550+0.12832=6.88382\%$. The error would be $6.88382-6.00250=0.88132$ pp and its square 0.77672 pp², only 0.21 pp² above the revised-input loss of 0.56700. Since loss is squared, the gross-balance part of the revision causes most of the 0.94 pp² gap.

Run `python3 scripts/archives.py replay` to re-extract the panel from the verified workbooks, and `python3 scripts/realtime.py "$snapshot"` (about six minutes on 18 cores) to regenerate the [recorded results](../realtime-2026-12-04.json).
