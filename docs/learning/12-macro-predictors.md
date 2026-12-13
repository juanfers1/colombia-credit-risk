# Do the policy rate and economic activity predict overdue pesos?

**Question.** [Lesson 2](02-forecast-evaluation.md#6-results) found that most of carry-forward's squared error comes from changes in overdue pesos, the numerator of the arrears ratio. [Lesson 4](04-gradient-boosting.md#2-system-wide-recent-changes) gave ridge the system's own recent changes and gained little. Both sets of features describe the banks themselves. This lesson adds two descriptions of the economy around them: how much Banco de la República has moved its policy rate, and how fast activity is growing. It dates each value by the day it was published, fixes the design before fitting, and scores ridge with and without them on the pairs of [lesson 3](03-ridge-regression.md). Read lessons 3 and 4 first.

## 1. Why these two might lead overdue pesos

**The policy rate.** Banco de la República's board sets an overnight rate, $i(D)$ in percent per year, at which it lends to banks. Banks' own funding costs follow it, and so do the reference rates most commercial loans are priced on, IBR and DTF. A loan "indexed to IBR + 4" pays the reference rate plus four points, reset every one to three months. When the board raises $i$, the interest bill on such a loan rises within a few months, while the firm's revenue does not. How much of the commercial book floats this way is not in the public data used here. A firm that was just covering its payments falls behind. Tighter credit also makes it harder to refinance a maturing loan. The feature is the three-month change

$$
\Delta_3 i(D) = i(D) - i(D^{-3}),
$$

in percentage points, where $D^{-3}$ is the month-end three months before $D$. **Expected sign: positive.** A rise should precede more overdue pesos.

**Activity.** DANE's *Indicador de Seguimiento a la Economía* (ISE) is a monthly index $I_m$ of the economy's output, an early monthly counterpart of quarterly GDP. The feature is its year-over-year growth in percent,

$$
g_m = 100\left(\frac{I_m}{I_{m-12}} - 1\right),
$$

computed on the seasonally and calendar adjusted series, so that a month with more working days does not look like growth. Firms' sales move with activity. **Expected sign: negative.** Faster growth should precede fewer overdue pesos.

Neither mechanism is certain. A central bank raises rates when the economy is running hot, when firms are doing well, so the two features move together and a regression may split their effects in either way. The effect of a rate rise on overdue pesos also takes time, and three months may be too short or too long. Section 4 explains why one cycle of data can hardly tell these stories apart.

## 2. Dating each value by its publication

A feature enters a forecast only if it was public when the forecast was made. [Lesson 2](02-forecast-evaluation.md) dates every SFC report $t$ at $\text{avail}(t) = $ the end of month $t+L$. The macroeconomic features are evaluated at that same feature date, $D = \text{avail}(t)$: for a training pair it is the date its origin report became public, and for a forecast it is the decision date. The two coincide by construction (`baseline.split` refuses a table where they don't).

**The policy rate is public the day it takes effect.** The board announces a decision at the end of its meeting, and the new rate applies from the next business day. The rate in force on $D$ was therefore known on $D$. It is never revised.

**The ISE is published late and revised.** DANE releases month $m$ six to eleven weeks after it ends, and every release recomputes the whole history: new source data arrive, and the seasonal adjustment is re-estimated. The value an analyst saw in December 2022 for October 2022 is the **first-published** value, not today's. Let $\rho_m$ be the release date of reference month $m$, and $g_m^{(m)}$ its growth as computed from that release's own index. At feature date $D$ the feature is

$$
x_{\text{ISE}}(D) = g_{m^*}^{(m^*)}, \qquad m^* = \max\{\,m : \rho_m \le D\,\}.
$$

`macro.newest_release` finds $m^*$, and `macro.ise_growth` returns $g_{m^*}^{(m^*)}$ only if $\rho_{m^*} \le D$; asked for a release after $D$, it raises an error. A release whose date cannot be read from any source is dropped, so the previous release stays the newest. That can only make the feature older, never earlier than its publication.

## 3. Sources and evidence

Both series were retrieved on 7 December 2026 and are pinned by SHA-256 in [the macro manifest](../macro-manifest-2026-12-07.json). `python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz` rebuilds the committed extract from the cached files and refuses any file whose digest changed.

- **Policy rate.** Banco de la República's statistics pages answered with a bot-manager challenge on 7 December 2026, as they did earlier that day, and no policy-rate dataset exists on datos.gov.co. The same series is published daily by the Bank for International Settlements, which compiles it from the central bank (dataset `WS_CBPOL`, series `D.CO`, "1 day repo rate", in percent per year). It holds 64 rate changes from 1 January 2014 to 20 November 2026. Three decisions were checked against the bank's own announcements: the rise to 3.0% decided on 17 December 2021 (in force in the BIS series from 18 December), the start of the tightening cycle from 1.75% in September 2021, and the rise to 13.25% decided on 28 April 2023 (in force from 2 May). The query has no end date, so a later download would add days and a different digest; the file used is committed in compressed form and replayed from there.
- **ISE.** DANE's archive page lists, for every month since April 2014, the release's workbooks, its technical bulletin and, until 2018, a press release. All 396 files were downloaded. Two months have no workbook on the page, September 2014 and June 2015. For those two the growth is read from the release's own text, at the one decimal it prints: September 2014's press release gives 4.3% for the seasonally adjusted series ("un aumento de 4,3 %"), and June 2015's bulletin and press release give 3.1%. All 150 releases enter the extract, 148 computed from a workbook index and 2 as printed. The rounding of those two is at most 0.05 point, smaller than the revisions below. Two layouts occur. Until September 2020 (except March 2018) the total index is a vertical table with year and month in the first two columns and one column per series. In March 2018 and from October 2020 it is a horizontal table, with years and months across two header rows and activities down the rows, the total in the last row. The index base changes from 2005 to 2015 in 2018; a growth rate computed within one release is unaffected. Workbooks from 2015 to 2017 are write-protected: Excel encrypts them with a fixed default key and opens them without asking for anything. `xls.decrypt` implements that scheme ([MS-OFFCRYPTO] 2.3.6.2, [MS-XLS] 2.2.10) and checks it against each file's own verifier.
- **Release dates.** Each bulletin's cover prints its publication date ("Bogotá D.C., 15 de agosto 2024"). From August 2014 to June 2019 the workbook also prints one in a footnote ("Fecha: noviembre 4 de 2014"). The extract keeps every date it reads and uses the bulletin's when present: 145 dates come from bulletins and 5 from press releases. Wherever two sources give a date, they agree, except two press releases with a wrong year on the cover (December 2014's says 17 March 2014). A date is used only if it falls after the reference month ends and within six months, which rejects those two. Every release then has a date: DANE published 44 to 78 days after the month ended, with a median of 49.
- **Revisions.** The January 2020 workbook labels its 2020 rows "2019". The reader therefore assigns years from the sequence of months and records any label that disagrees. Comparing each month's first-published growth with the September 2026 release, the mean absolute revision is 0.71 percentage points (median 0.60). The largest is April 2021, first published at 29.2% and now 25.1%. Using today's series instead of first prints would have given the model information no analyst had.

## 4. Why one cycle is weak evidence

Both features take **the same value for every bank–segment at a feature date**. That fact alone limits what the data can say about their coefficients.

**Claim.** Take a weighted least-squares fit, without penalty, of $y_{i,t} = a + b\,z_t + e_{i,t}$, where $z_t$ is common to all pairs of origin month $t$ and the weights $w_{i,t}$ sum to one within each month (lesson 3's weights). Its estimates $(\hat a, \hat b)$ equal those of ordinary least squares on the $M$ monthly points $(z_t, \bar y_t)$, where $\bar y_t = \sum_i w_{i,t}\, y_{i,t}$ is the month's exposure-weighted mean change.

**Proof.** The weighted loss is $\sum_t \sum_i w_{i,t}(y_{i,t}-a-b z_t)^2$. Its derivative in $a$ is $-2\sum_t\sum_i w_{i,t}(y_{i,t}-a-bz_t) = -2\sum_t(\bar y_t - a - b z_t)$, using $\sum_i w_{i,t}=1$. Its derivative in $b$ is $-2\sum_t z_t\sum_i w_{i,t}(y_{i,t}-a-bz_t) = -2\sum_t z_t(\bar y_t - a - bz_t)$, because $z_t$ leaves the inner sum. These are exactly the normal equations of OLS on $(z_t,\bar y_t)$. $\square$

So however many banks the panel holds, the coefficient on a common feature is learned from one point per month. With lesson 3's bank-specific features in the model the equality is no longer exact, but the limit remains: within a month $z_t$ is a constant, so every piece of evidence about $b$ comes from differences between months. The ridge penalty shrinks the estimate and adds no information.

The months are not independent either. Each label spans $h = L+3$ report months, so consecutive origins share most of their outcome window. Roughly, $M$ monthly points with overlapping $h$-month windows carry the information of about $M/h$ non-overlapping ones. By 2026 the training origins span about ten years, some 120 months; with $h=6$ that is about 20 points. The policy rate went through six episodes in those years: the end of the 2015–2016 rise, cuts from December 2016 to April 2018, cuts in 2020, the rise from 1.75% to 13.25% between October 2021 and May 2023, cuts from December 2023 to May 2025, and a new rise in 2026. A coefficient that fits that sequence may describe these episodes rather than a stable relation. This is why the design fixes the features and the improvement rule before fitting: with so few effective observations, trying several features and keeping the best would almost guarantee a spurious winner.

**A hand example.** Three months, one bank–segment pair each with weight 1, and a common feature $z = (0, 1, 2)$ with changes $\bar y = (0, 1, 1)$. OLS gives $\bar z = 1$, $\bar y = 2/3$, $\hat b = \sum (z-\bar z)(\bar y - \bar{\bar y}) / \sum (z - \bar z)^2 = \bigl((-1)(-2/3) + 0 + (1)(1/3)\bigr)/2 = 1/2$ and $\hat a = 2/3 - 1/2 = 1/6$. Adding a second bank in each month with the same changes, both weights $1/2$, leaves $\bar y_t$ and therefore $(\hat a,\hat b)$ unchanged: twice the pairs, no new information about $b$.


## 5. A worked example: the decision of 31 October 2022

Take the decision at the end of October 2022 with the primary lag $L=3$. The newest SFC report is July 2022, public on $D = $ 31 October 2022, which is also the feature date.

- **Policy rate.** The rate in force on 31 October 2022 was 11.0% (the rise decided on 28 October took effect that day). Three month-ends earlier, on 31 July 2022, it was 7.5%. So $\Delta_3 i(D) = 11.0 - 7.5 = 3.5$ points.
- **ISE.** August 2022 was released on 18 October 2022, before $D$. September 2022 was released on 15 November 2022, after $D$, so it cannot be used. Thus $m^* = $ August 2022. That release's adjusted index was 122.2211 for August 2022 and 112.4157 for August 2021, so $g = 100(122.2211/112.4157 - 1) = 8.7224\%$. Today's series gives 8.529% for the same month: an analyst on 31 October 2022 saw 8.72, not 8.53.

The feature vector therefore ends in $(3.5,\ 8.7224)$. `macro.feature_function(macro.load())(date(2022, 10, 31))` returns these two values, and a test checks them.

## 6. Design, fixed before fitting

The [handoff at commit af74d06](https://github.com/juanfers1/colombia-credit-risk/blob/af74d06/HANDOFF.md#design-fixed-before-fitting-2026-12-07) recorded the design on 7 December 2026, after the sources were pinned and before any model with these features was fitted. Its rules are:
- the two features above, appended to the twelve of `ridge_system`;
- lesson 3's ridge, with the same penalty grid and inner validation;
- lesson 3's pairs: carry-forward's scored pairs from December 2017, primary target, lags 2–4, both panels;
- the expected signs: positive for the rate change, negative for growth;
- one improvement rule: the mean per-date exposure MSE difference against `ridge_system` must be negative at lag 3 on the full panel and at one other lag on the full panel. Only then is the allocation rerun.

## 7. Results

`python3 scripts/macro_eval.py "$snapshot"` writes [the report](../macro-predictors-2026-12-07.json). Primary target, full panel, 103 decision dates (exposure RMSE and portfolio RMSE in pp, shortfall in pp, overdue term in pp²):

| Lag | Model | Exposure RMSE | Portfolio RMSE | Under-prediction share | Exposure shortfall | Overdue term of MSE |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 2 | carry-forward | 1.2313 | 0.4102 | 0.441 | 0.3532 | 1.4148 |
| 2 | ridge + system | 1.2312 | 0.4276 | 0.390 | 0.3348 | 1.4113 |
| 2 | ridge + system + macro | 1.2311 | 0.4213 | 0.415 | 0.3546 | 1.4143 |
| 3 | carry-forward | 1.3286 | 0.4375 | 0.434 | 0.3874 | 1.6379 |
| 3 | ridge + system | 1.3370 | 0.4778 | 0.384 | 0.3630 | 1.6570 |
| 3 | ridge + system + macro | 1.3277 | 0.4552 | 0.411 | 0.3840 | 1.6374 |
| 4 | carry-forward | 1.4316 | 0.4918 | 0.435 | 0.4242 | 1.9070 |
| 4 | ridge + system | 1.4526 | 0.5442 | 0.393 | 0.4031 | 1.9542 |
| 4 | ridge + system + macro | 1.4363 | 0.4990 | 0.403 | 0.4146 | 1.9171 |

The "overdue term" is lesson 5's numerator part of the exposure MSE: the error that comes from mispredicting overdue pesos, with gross held at its origin value.

**The rule is met.** Against `ridge_system`, the mean per-date exposure MSE difference is −0.0003 pp² at lag 2, −0.0249 at lag 3 and −0.0469 at lag 4 on the full panel, and −0.0266 and −0.0443 at lags 3 and 4 on the balanced panel. That is all the rule asks, and it is where the good news ends.

- **Most of the gain falls in six dates.** At lag 3 on the full panel the new model beats `ridge_system` on all six reversal dates (September 2021 to February 2022), by 1.914 pp² in total, and those six account for three quarters of the 2.566 pp² summed over all 103 dates. On the other 97 dates the mean difference is −0.0067 pp² at lag 3, −0.0260 at lag 4, and +0.0101 at lag 2, where the macro model is worse.
- **It roughly ties carry-forward.** Against carry-forward the mean per-date difference is −0.0005, −0.0025 and +0.0136 pp² at lags 2, 3 and 4. In the reversal window its exposure MSE is within 0.07 pp² of carry-forward's on every date. The macro terms mostly undo the rises that ridge extrapolated, rather than adding a forecast of their own.
- **Overdue pesos are not predicted better.** The overdue term at lag 3 is 1.6374 pp², against 1.6379 for carry-forward. The question this lesson asked, whether these predictors explain the overdue part of the error, gets a no.
- **The policy-rate coefficient has the wrong sign everywhere.** On all 76 fitted dates at lag 3 (full panel) its standardized coefficient is negative, against the positive sign expected; growth has the expected negative sign on 69 of 76. In the last fit (30 June 2026) they are −0.127 and −0.077. In this panel, rates rose when arrears were about to fall. One possible explanation is a central bank that tightens in good times: in 2021–2022 it tightened during a recovery while relief programmes were ending. The model would then have learned the bank's reaction to the cycle rather than the effect of the rate on borrowers. The sign alone cannot establish that mechanism. A coefficient in a ridge fit with correlated features and about 20 effective observations (section 4) can take either sign for other reasons, and the next check shows that the window gain needs very little of the macro coefficients at all.

### Is the gain the features or the penalty?

At each decision, validation chooses the penalty $\lambda$ for each model separately ([lesson 3, section 4](03-ridge-regression.md#4-choosing-the-penalty-without-the-future)). Adding two columns changes every validation loss, so it can change the chosen $\lambda$. And $\lambda$ moves every coefficient, not only the new ones. In the orthonormal case of lesson 3, each coefficient is its unpenalized value divided by $1+\lambda$, so $\lambda = 100$ leaves about 1% of each correction and the forecast is close to carry-forward. The new model's gain could therefore come from the extra columns, or only from the heavier shrinkage they led validation to choose.

The two are separated by a counterfactual. On each window date, refit `ridge_system`, without the macro columns, at the penalty the macro model chose, on the same training months, and score it on the same pairs. The share of the macro model's gain that this refit also achieves is the part explained by the penalty alone. The refit borrows a choice made with the macro columns, so it is an attribution, not a forecaster anyone could have run. `penalty_diagnostic` in [macro_eval.py](../../scripts/macro_eval.py) computes it, and the report stores it under each window.

Lag 3, full panel, exposure MSE in pp²:

| Decision | $\lambda$ chosen, system | $\lambda$ chosen, macro | `ridge_system` | macro | `ridge_system` at macro's $\lambda$ |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2021-09-30 | 0.0001 | 100 | 0.9033 | 0.5613 | 0.5611 |
| 2021-10-31 | 0.0001 | 100 | 0.8798 | 0.6232 | 0.6232 |
| 2021-11-30 | 0.0001 | 100 | 1.1079 | 0.7423 | 0.7429 |
| 2021-12-31 | 0.0001 | 100 | 0.9684 | 0.6013 | 0.6051 |
| 2022-01-31 | 0.0001 | 10 | 1.3677 | 1.0793 | 1.1532 |
| 2022-02-28 | 0.0001 | 10 | 1.1380 | 0.8440 | 0.9010 |

The macro model's gain over the window is 1.914 pp². The refit recovers 1.779 pp² of it, 92.9%: nearly all of it on the four dates at $\lambda = 100$, and 74% and 81% on the two at $\lambda = 10$. The share is 92.7% at lag 2 and 97.0% at lag 4 on the full panel, and 92.4%, 92.6% and 96.8% on the balanced panel. So between 3% and 8% of the window gain depends on the macro columns themselves. The rest is what any heavily shrunk ridge would have done: stay near carry-forward while the lightly penalized `ridge_system` extrapolated the rises of 2020–2021. This is also why the new model roughly ties carry-forward in the window. The diagnostic does not say why validation preferred heavier penalties once the columns were added.

**Hand check.** On 30 September 2021, `ridge_system`'s exposure MSE is 0.9033 and the macro model's 0.5613, a gain of 0.3420. The refit gives 0.5611, so it recovers $0.9033 - 0.5611 = 0.3422$, slightly more than the whole gain.

## 8. The allocation check

The rule was met, so the design requires lesson 8's system allocation to be rerun at the 75th-percentile cap. `python3 scripts/macro_eval.py "$snapshot" --allocation` writes [the allocation report](../macro-allocation-2026-12-07.json). It solves the plans with the new forecast on the same 45 decisions, October 2022 to June 2026, and the same margins and caps. Carry-forward's plans, recomputed by the same steps, reproduce the recorded ones exactly.

| Plan | Breaches of 45 | Mean breach (pp) | Mean margin (pp per quarter) |
| --- | ---: | ---: | ---: |
| carry-forward | 29 | 0.2947 | 1.6523 |
| ridge + system | 27 | 0.2702 | 1.6506 |
| ridge + system + macro | 31 | 0.3222 | 1.6550 |
| boosting | 25 | 0.2860 | 1.6496 |
| median buffer | 25 | 0.2756 | 1.6494 |

Against boosting, the breach rate is 0.133 higher, six more breaches in 45 decisions (Newey–West standard error 0.074), and the margin 0.0054 pp higher (0.0025). Against the median buffer the breach rate is also 0.133 higher (0.072) and the margin 0.0056 pp higher (0.0025). The extra breaches come where the rate rose. On 31 October 2022, after a 3.5-point rise, the model forecast each segment 0.5 to 0.65 point below `ridge_system`. It moved from 33% to 49% pymes and breached the cap by 0.52 point; boosting and `ridge_system` held about 67% empresarial and did not breach. Four of the eight decisions where its breach outcome differs from boosting's or `ridge_system`'s fall in February–June 2026, when the rate rose again. A forecast that wins on squared error by cancelling another model's mistakes can still make worse decisions.

## 9. What this shows and what it does not

The evidence is one design on one decade of data, checked against a rule written in advance. It shows that, for this panel, adding the two features to ridge lowered its squared error, mostly in one six-month window, without predicting overdue pesos better than carry-forward and with a coefficient whose sign contradicts the mechanism that motivated it. Refitting ridge without the features at the penalties chosen with them recovers about 93% of the window gain, so most of the gain is a change in shrinkage rather than information in the features. With about 20 effectively independent observations (section 4), the result is consistent with a model fitting the policy cycle of 2016–2026 rather than learning how rates affect borrowers, a possible explanation that this evidence cannot confirm. It does not show that the policy rate has no effect: identifying that effect needs variation not driven by the cycle itself, such as differences in how exposed each bank's borrowers are to floating rates, which this public panel does not record. Boosting and the median buffer remain the better allocation inputs.

## Check your understanding

Take the decision at the end of December 2021, lag 3. (a) What is the feature date? (b) Compute $\Delta_3 i$ from the rates in force. (c) Which ISE release is the newest one public on that date, and what growth does it give? The release for October 2021 came out on 17 December 2021, with adjusted index 115.1846 for October 2021 and 105.5967 for October 2020; November 2021 came out on 18 January 2022. (d) Would a model trained in 2026 with a negative rate coefficient raise or lower its forecast on that date? (e) On 31 December 2021 at lag 3, how much of the macro model's gain over `ridge_system` does the penalty refit of section 7 recover?

### Solution

(a) The newest SFC report is September 2021, public on 31 December 2021, so $D=$ 31 December 2021. (b) The rate in force on 31 December 2021 was 3.0% (the rise decided on 17 December), and on 30 September 2021 it was 1.75%, so $\Delta_3 i = 1.25$ points. (c) November 2021 was released after $D$, so $m^* = $ October 2021 and $g = 100(115.1846/105.5967 - 1) = 9.0797\%$. Today's series says 9.919%. (d) Both features push the forecast down. The coefficients apply to standardized features, so what matters is each value against its training average: a rate change of +1.25 is above the average change (near zero over 2016–2026), and growth of 9.08% is far above the average of about 2.5%, and both coefficients are negative. The model would forecast lower arrears, which is right in this window, where arrears fell. It is the same reasoning that went wrong in October 2022. (e) The gain is $0.9684 - 0.6013 = 0.3671$ pp² and the refit recovers $0.9684 - 0.6051 = 0.3633$, or 99%. On this date the forecast improvement needs almost nothing from the macro coefficients.

## Commands

```bash
snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json data/reference/macro-2026-12-07.json.gz
python3 scripts/macro_eval.py "$snapshot" > docs/macro-predictors-2026-12-07.json
python3 scripts/macro_eval.py "$snapshot" --allocation > docs/macro-allocation-2026-12-07.json
python3 -m unittest tests.test_macro
```

The fetch reads the policy rate from the committed `data/reference/bis-ws-cbpol-d-co-2026-12-07.csv.gz` and checks its digest. It downloads DANE's releases into data/raw/ise-archive the first time, checking each against the manifest, and rebuilds from there afterwards. The evaluation takes about ten seconds and the allocation check about two.
