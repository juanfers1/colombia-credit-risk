# Joining two data sources: can Formato 88 extend the decisions backward?

Lessons 8 and 9 rest on 45 decisions from a single arrears cycle. The SFC publishes weekly lending rates back to 2002 in an older format, Formato 88, which could add earlier cycles. But that format records no company size, and lesson 7's margins assign rates to segments by size. Before joining the two sources, this lesson tests on 2022–2026 data, where both kinds of information exist, whether the size-free margins Formato 88 can provide lead to the same decisions. The test also turned up a scope difference between the two formats. That difference affects lessons 7–9 directly. The results are in [docs/bridge-2026-12-07.json](../bridge-2026-12-07.json).

Prerequisites: lesson 7's margins and solver, lesson 8's scoring, lesson 9's policies.

## 1. The older source, verified

| Property | Formato 88 (historical) | Current lending rates (lesson 7) |
| --- | --- | --- |
| Dataset | [`yvb2-ppaa`](https://www.datos.gov.co/d/yvb2-ppaa), *Tasas de Interés Activas – Informe Semanal* | [`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq) |
| Span | 3 May 2002 to 24 June 2022, weekly | 1 July 2022 onward, weekly |
| Rows | 732,673, all modalities; 139,684 commercial rows for banks | 24,754 aggregated cells (lesson 7) |
| Commercial detail | Type (*ordinario*, *preferencial o corporativo*, *de tesorería*) and term bucket | Type, company size, product, term, collateral and more |
| Amount unit | Thousands of COP: a June 2022 *ordinario* loan averaged 153 thousand units, which would be COP 153,000 in pesos and COP 153 million in thousands | COP |
| Last updated | 18 January 2024 (static) | 4 December 2026 |

Checked on 2026-12-07. [`scripts/bridge_fetch.py`](../../scripts/bridge_fetch.py) pins the commercial unit (11) and two lines of unit 12, aggregated by bank, week and type, as `data/reference/bridge-5f17716a9bbb.json.gz` (SHA-256 `5f17716a…`). The two formats do not overlap, so they can be compared only across the junction between June and July 2022.

## 2. The scope problem: what counts as "ordinario"

At the junction, the current format's *ordinario* rate jumps from 12.54% to 19.83%, and its monthly volume from COP 8.4 to 20.6 trillion. Its loan count rises from about 55,000 to 1.86 million. No rate cycle explains that. The current format's product field does:

| July 2022, *Comercial ordinario*, banks | COP trillion | Rate % E.A. | Loans |
| --- | ---: | ---: | ---: |
| Overdrafts (*Sobregiro en cuenta corriente persona jurídica o persona natural*) | 7.7 | 29.9 | 469,175 |
| Business credit cards (*Tarjeta de crédito empresarial*) | 0.9 | 14.8 | 1,223,596 |
| Everything else (term loans, factoring, leasing, construction…) | 12.0 | 13.8 | |

Formato 88 reported overdrafts (*descubiertos en cuenta corriente*) and business cards under unit 12, "other credit modalities", not in the commercial unit. Over July 2022–August 2026 the two products make up 37.9% and 4.2% of the current *ordinario* volume.

**Why this matters beyond the bridge.** An overdraft "disbursement" is a drawing on a revolving line. It is priced near the legal usury cap, and drawings repeat month after month, so the amount weights count the same credit many times over. Lesson 7 amount-weighted every product. Under the size mapping, large firms' overdrafts went into corporativo, which is why corporativo's margin looked highest from October 2022 to June 2023 (lesson 8, section 2). In October 2022 it was 3.27 pp per quarter with overdrafts and 1.92 without.

**With the scope matched, the junction is continuous.** The rates below exclude overdrafts and cards from the current *ordinario* and compare like lines. They are monthly, system-wide, amount-weighted, in % E.A.:

| Line | Apr 2022 | May | Jun (F88) | Jul (current) | Aug | Sep |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preferential | 8.60 | 9.76 | 10.81 | 12.17 | 13.94 | 13.90 |
| Ordinary, without overdrafts and cards | 10.97 | 11.92 | 12.54 | 13.76 | 15.17 | 15.77 |
| Overdrafts | 27.15 | 28.15 | 28.25 | 29.89 | 30.89 | 33.02 |
| Business cards | 10.66 | 11.70 | 12.56 | 14.79 | 15.22 | 15.64 |

Rates were rising by about one point a month during 2022. The June–July changes for the preferential, ordinary and overdraft lines (+1.36, +1.22 and +1.64) fall within the range of the other months of 2022. Business cards (+2.23) move more than in any other month, but they are excluded from the bridge. Volumes are noisier: the matched *ordinario* rose from COP 8.4 to 12.0 trillion, within the year's range of 4.3 to 19.6. Some products, such as factoring, may still be classified differently. The continuity check cannot settle that.

## 3. What was fixed in advance

The handoff recorded the test before any size-free plan was computed, and amended it after the scope problem was found, still before any plan:

- **Margins.** Three versions of lesson 7's margins, all with the same funding, expected loss, caps and forecasts:

  | Version | Segment rates |
  | --- | --- |
  | *current* | By company size, all products (lessons 7–9 as first published) |
  | *matched* | By company size, without overdrafts and business cards |
  | *size-free* | Corporativo at the preferential rate; empresarial and pymes both at the ordinary rate; without overdrafts and business cards |

  The size-free version is what Formato 88 can supply.
- **Plans.** Carry-forward, boosting and the expanding-median buffer (lesson 9), with perfect foresight as a bound. Each is re-solved with the recorded forecasts at the 45 scored decisions, for the system and Bancolombia, at three caps.
- **Criterion.** The bridge holds if two conditions are met:
  - (a) At the 75th-percentile system cap, at most 5 of the 135 date–policy breach indicators change.
  - (b) At every cap and scope, each pairwise difference in breaches among the three policies keeps its sign.

  The primary comparison is size-free against matched. Matched against current is reported as a sensitivity of lessons 7–9.

The product-matched rates are the pinned totals of lesson 7 minus the two products, fetched from the same release of `w9zh-vetq` (rows updated 2026-12-04T23:23:06). Removing a product subtracts its amount and its rate × amount from each cell:

$$
i^{\text{matched}}=\frac{\sum_c i_c a_c-\sum_{c\in E} i_c a_c}{\sum_c a_c-\sum_{c\in E}a_c},
$$

where $E$ is the set of overdraft and card cells. The code refuses a cell where more would be removed than was lent.

## 4. Why size-free plans never hold pymes

Under size-free margins, $m_{20}=m_{21}$. In every forecast used here, $\hat r_{21}>\hat r_{20}$. Take any feasible plan with $x_{21}>0$ and move that share to empresarial. The margin is unchanged, since $m_{20}=m_{21}$. The forecast arrears fall by $x_{21}(\hat r_{21}-\hat r_{20})>0$, so the plan stays feasible. Among plans that earn the most, the least risky therefore holds no pymes.

The first run exposed a gap in the solver. With equal margins, Decimal rounding let a plan that filled the cap with pymes win the tie on six plans. `calibration.solve` now breaks ties within $10^{-12}$ pp toward the plan with the lowest forecast arrears. This reproduces every recorded calibration and allocation plan and leaves the criterion's counts unchanged.

So the size-free problem is really a two-segment problem: corporativo against the rest at the ordinary rate. Under the matched size-based margins, pymes earns more than empresarial and is held on 29–31 of 45 dates.

## 5. A worked decision: 31 October 2023, 75th-percentile cap

The cap is $c=4.911214\%$ and carry-forward forecast 2.336118, 4.789792 and 8.588416% for the three segments. The realized ratios were 1.663123, 5.240170 and 9.347046%.

| Margins (pp/quarter) | Corporativo | Empresarial | Pymes |
| --- | ---: | ---: | ---: |
| Current | 2.589851 | 3.094261 | 2.962401 |
| Matched | 1.843938 | 2.057290 | 2.070746 |
| Size-free | 1.706101 | 2.088581 | 2.088581 |

**Matched.** Empresarial alone is feasible ($4.789792<c$) and earns 2.057290. Pymes earns 0.013456 more, so the plan fills the cap toward pymes:

$$
x_{21}=\frac{4.911214-4.789792}{8.588416-4.789792}=0.031965,\qquad m=2.057290+0.031965(0.013456)=2.057720 .
$$

The corporativo–pymes line earns only 1.937352. The realized ratio is $0.968035(5.240170)+0.031965(9.347046)=5.371445\%$, a breach of 0.460231 pp.

**Size-free.** Pymes earns exactly what empresarial earns, so by section 4 the plan is all empresarial: margin 2.088581, realized 5.240170%. That is a breach of 0.328956 pp, the same plan as with current margins.

The same forecasts and the same cap give a smaller breach without size, because the size-free margins cannot see the pymes premium that drew the matched plan into its riskiest segment.

**Check.** Boosting forecast 2.399134, 5.220952 and 8.791630%. Solve with size-free margins and score the plan.

**Solution.** Empresarial and pymes both exceed the cap, so the plan mixes corporativo with one of them. Both earn 2.088581, and the slope from corporativo is $0.382480/(5.220952-2.399134)=0.1355$ toward empresarial and $0.382480/(8.791630-2.399134)=0.0598$ toward pymes. So the binding line is corporativo–empresarial: $x_{20}=(4.911214-2.399134)/2.821818=0.890235$. The margin is $1.706101+0.890235(0.382480)=2.046598$ pp and the realized ratio 4.847534%, with no breach. These are the shares boosting chose under all three margins: on this date the binding line does not depend on how rates are assigned to segments. Lesson 8 prints 0.890234 for the same plan because it solves with unrounded forecasts. The bridge re-solves from the forecasts recorded to six decimals, as here.

## 6. Results

**The criterion fails.** Comparing size-free with matched, at the 75th-percentile system cap 33 of 135 breach indicators change (the limit was 5). The pairwise order of the policies changes at 4 of 6 scope–cap combinations. The decisions do not survive the loss of company size.

At the 75th-percentile cap, breaches over 45 decisions, with the mean modeled margin of the carry-forward plan:

| Scope | Margins | Carry-forward | Boosting | Median buffer | Perfect foresight | Carry-forward margin (pp/quarter) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| System | Current | 24 | 20 | 21 | 0 | 2.3631 |
| System | Matched | 29 | 25 | 25 | 0 | 1.6523 |
| System | Size-free | 24 | 23 | 23 | 0 | 1.6304 |
| Bancolombia | Current | 21 | 17 | 17 | 0 | 2.9425 |
| Bancolombia | Matched | 25 | 22 | 23 | 0 | 2.1190 |
| Bancolombia | Size-free | 15 | 13 | 12 | 0 | 1.9750 |

- **Size-free against matched.** At the 75th-percentile cap, 29–31 of 45 system plans change, and 10–13 breaches per policy. The size-free plans hold no pymes, against 29–31 dates for the matched plans. Valued at the matched margins, they earn 0.025–0.028 pp per quarter less for the system and 0.080–0.086 for Bancolombia.
- **Matched against current (the lessons 7–9 sensitivity).** Removing overdrafts and cards lowers margins by about 0.71 pp per quarter for the system and 0.82 for Bancolombia. Plans shift toward pymes, and at the 75th-percentile cap breaches rise by 4–5 per policy for the system. At the 50th and 90th percentiles they rise by up to 8. This fails the same criterion: 30 of 135 breach changes.
- **What survives every version.** At the 75th-percentile system cap, the median buffer and boosting breach equally under matched (25 and 25) and size-free margins (23 and 23), and nearly equally under current (21 and 20). Lesson 9's conclusion does not depend on the margin version. The breach levels and the plans' composition do.

## 7. What follows

- **Formato 88 cannot extend the three-segment comparison.** Without company size, empresarial and pymes share a price, and the decision becomes a different problem. The earlier period can support a two-segment experiment: preferential against ordinary credit. That needs its own arrears split, which Formato 453 does not provide by credit type. Section 8 records the search for one: none exists, and the backward extension is closed.
- **The calibration should exclude overdrafts and business cards.** They price revolving drawings, not new term loans, and Formato 88 kept them apart. Doing so changes lesson 7's margins and lesson 8's breach counts, though not lesson 9's comparison. The next milestone made that change: lessons 7–9 now use the *matched* margins as primary, and the *current* margins of this lesson are their all-products sensitivity. The recalibrated allocation reproduces this lesson's matched breach counts exactly.

**Limits.**

- The continuity check covers rates; volumes are noisy, and some products, such as factoring, may still be classified differently.
- Only the system and one bank are tested.
- The criterion's threshold of 5 is an analytical choice. The result is far past it under every comparison.

Run `python3 scripts/bridge.py data/reference/bridge-5f17716a9bbb.json.gz > docs/bridge-2026-12-07.json` to regenerate the report offline in about a second. `python3 scripts/bridge_fetch.py` refetches both sources from datos.gov.co.

## 8. Closing the backward extension

Section 7 left one possibility open. Formato 88 prices two commercial credit types before 2015: *preferencial o corporativo* (call it $P$) and *ordinario* ($O$). A two-segment backtest would allocate between them. This section states what that backtest needs, reports the search for it, and shows why the one series that does exist cannot replace it. The source audit is in [the data notes](../data.md#commercial-arrears-by-credit-type-source-audit), and its machine-checkable evidence is in [docs/credit-type-audit-2026-12-07.json](../credit-type-audit-2026-12-07.json).

### What the backtest needs

At each decision $d$, the two-segment program is

$$\max_{x\in[0,1]}\; m_P\,x + m_O\,(1-x)\quad\text{s.t.}\quad \hat r_P\,x + \hat r_O\,(1-x)\le c .$$

Here $x$ is the share in $P$. The margins $m_P, m_O$ (pp per quarter) would come from Formato 88's rates, which exist. The forecasts $\hat r_P, \hat r_O$ and the realized ratios $r_P, r_O$ at $d+3$ (%) must be arrears ratios, overdue over gross balance, **of the loans those rates price**. The rates are available; the arrears are not.

### Solving it

Call the higher-margin segment $H$ and the other $L$, so $m_H > m_L$. The objective rises with the share in $H$, so the plan holds as much $H$ as the cap allows. The constraint reads $x_H(\hat r_H-\hat r_L)\le c-\hat r_L$. Three cases follow:

1. $\hat r_H\le c$. All $H$ is feasible and earns the most: $x_H=1$. The cap is slack, so its shadow price is $\lambda=0$.
2. $\hat r_L \le c < \hat r_H$. The cap binds:
$$x_H=\frac{c-\hat r_L}{\hat r_H-\hat r_L},\qquad \text{margin}=m_L+x_H(m_H-m_L),\qquad \lambda=\frac{d\,\text{margin}}{dc}=\frac{m_H-m_L}{\hat r_H-\hat r_L}.$$
3. $\min(\hat r_H,\hat r_L)>c$. No plan is feasible.

The two ends of case 2 are kinks, where the derivative formula's hypothesis fails: lesson 11 needs $\hat r_L<c<\hat r_H$ strictly. At $c=\hat r_L$ the plan is all $L$, with $x_H=0$ and margin $m_L$. Raising $c$ adds margin at the rate $(m_H-m_L)/(\hat r_H-\hat r_L)$, and lowering it leaves no feasible plan. At $c=\hat r_H$ the formula gives $x_H=1$, as case 1 does. Raising $c$ adds nothing, and lowering it costs margin at the case-2 rate. The margin is therefore concave and piecewise linear in $c$, and $\lambda$ is only a one-sided derivative at each kink. There the optimal dual values are the supergradients of the margin (Bertsimas and Tsitsiklis, 1997, section 5.2): any $\lambda\ge(m_H-m_L)/(\hat r_H-\hat r_L)$ at $c=\hat r_L$, and any $\lambda$ from $0$ to that rate at $c=\hat r_H$.

When $\hat r_H<\hat r_L$, $H$ is both safer and better, so case 1 or 3 applies. This is lesson 1's derivation with two segments, and [lesson 11, section 3](11-spanish-assistant.md#3-from-scenario-to-numbers) gives the theorem behind $\lambda$. `calibration.solve` handles two segments unchanged.

**The one-series shortcut fails.** The only commercial arrears that could reach before 2015 would be a total, one ratio for all commercial credit, and even that is not in the archive (see below). Using it for both segments sets $\hat r_P=\hat r_O=\hat r$. The constraint becomes $\hat r\le c$, whatever $x$ is. The plan is then all $H$ with $\lambda=0$, or infeasible. The cap never trades margin for risk, every forecast answers only the yes-or-no question "$\hat r\le c$?", and every plan holds the same segment. Lessons 8 and 9 compare *which* mix each forecast chooses on the binding line, and that comparison vanishes.

### Hand example

Use section 5's size-free margins at 31 October 2023: corporativo $m_L=1.706101$ and empresarial $m_H=2.088581$, so $m_H-m_L=0.382480$. This is the two-segment problem the size-free plans solve. Carry-forward forecast $\hat r_L=2.336118$ and $\hat r_H=4.789792$.

- **75th-percentile cap, $c=4.911214$.** Case 1: $\hat r_H<c$, so the plan is all empresarial with $\lambda=0$.
- **50th-percentile cap, $c=4.293728$.** Case 2:
$$x_H=\frac{4.293728-2.336118}{4.789792-2.336118}=\frac{1.957610}{2.453674}=0.797828,\qquad \text{margin}=1.706101+0.797828(0.382480)=2.011254,$$
$$\lambda=0.382480/2.453674=0.155881 \text{ pp of margin per point of cap}.$$

Now give both segments one series, empresarial's $\hat r=4.789792$. At the 75th percentile the plan is still all empresarial, by coincidence. At the 50th it is infeasible, because $4.789792>4.293728$. The two-segment plan held 20.2% corporativo instead. The single series has erased what makes corporativo the safe segment.

### What the search found

Section 7 asked for an arrears series split like Formato 88: *preferencial o corporativo* against *ordinario*.

- **No public series splits commercial arrears by credit type at any date.**
  - Formato 453 (`rvii-eis8`) starts in January 2015. It splits commercial credit by firm size, sector, product and currency, and no row names a credit type.
  - The 31 archived workbooks from June 2008 to December 2014 contain no commercial segment at all; their only *COMERCIAL* label heads residential leasing.
  - The other sources (CUIF, municipal balances, Banco de la República's reports and statistics) either start after 2015, split commercial credit by collateral or risk rating, or publish balances without arrears.
- **The categories differ by definition.** The SFC calls a client *preferencial o corporativo* when it "posee los elementos necesarios para entrar a pactar una tasa de interés": the class describes how a loan was priced. Formato 453's *corporativo* is a portfolio segment of firms. In the current rate data, July 2022 to August 2026, 20.5% of preferential volume went to firms that are not large, and 54.3% of large-firm volume was ordinary. A shared word does not make shared loans.
- **No proxy can be validated.** Validating a proxy needs a true credit-type series on some overlap, and none exists. The proxy proposed in the handoff, a mix of Formato 453 size segments, does not exist before 2015 either.

**Conclusion.** Public data cannot support a two-segment backtest before 2015. The question it was meant to answer, whether the median buffer still matches boosting in an earlier credit cycle, stays open. Answering it needs a source that is not public, such as Formato 341 under a data agreement, or a different allocation altogether, for example across credit modalities. Neither belongs to this project's public-data scope as it stands.

### Check

Use boosting's forecasts at the same date, $\hat r_L=2.399134$ and $\hat r_H=5.220952$, with the size-free margins above.

1. Solve the two-segment program at the 50th-percentile cap ($c=4.293728$). Give $x_H$, the margin and $\lambda$.
2. Give both segments boosting's empresarial forecast, 5.220952. At which of the three caps (4.293728, 4.911214, 5.477359) is the plan feasible, and what is it?

### Solution

1. Case 2: $x_H=(4.293728-2.399134)/(5.220952-2.399134)=1.894594/2.821818=0.671409$. The margin is $1.706101+0.671409(0.382480)=1.962902$ pp, and $\lambda=0.382480/2.821818=0.135544$. That is the same shadow price as at the 75th percentile (section 5's check), because the binding pair is the same and $\lambda$ depends only on the pair.
2. The constraint is $5.220952\le c$. It fails at 4.293728 and 4.911214 and holds at 5.477359, where the plan is all empresarial with $\lambda=0$. With two segments, boosting held 32.9%, 11.0% and 0% corporativo at the three caps. With one series it holds nothing at two caps, then everything in empresarial.

The test `test_lesson_10_two_segment_example` in `tests/test_credit_type_audit.py` checks these numbers with `calibration.solve`.

