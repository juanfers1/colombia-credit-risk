# What does a peso of commercial lending earn? Calibrating the allocation from public data

Lesson 1 allocated COP 100 billion between two groups using assumed margins of 1% and 2%. This lesson replaces those numbers with public data: what Colombian banks charged on new commercial loans, what their funding cost, and what the regulator's reference model expects them to lose. It then solves the same problem with real numbers at 30 September 2026. Every input is dated, so an allocation at decision $d$ uses only what was public by then.

## 1. Three prices of a loan, with units

For a segment $s$ (corporativo 19, empresarial 20, pymes 21) and a decision at the end of month $d$:

- **Lending rate** $i_s$: the effective annual (*efectiva anual*, E.A.) interest rate on new commercial loans, in % per year. Effective annual means compounded: COP 100 at 21.55% E.A. becomes COP 121.55 after a year, however often interest is paid. Source: the SFC's *Tasas de interés activas por tipo de crédito – Histórico* ([`w9zh-vetq`](https://www.datos.gov.co/d/w9zh-vetq)). Each row is a weekly cell of disbursements with its own amount-weighted rate. The data start in July 2022, so every input here starts then.
- **Funding cost** $f$: what the bank pays for the money it lends, in % E.A. The *average* cost is interest paid on deposits, bank credit and money-market operations over interest-bearing liabilities, from the CUIF financial statements ([`mxk5-ce6w`](https://www.datos.gov.co/d/mxk5-ce6w)). The *marginal* cost is the rate on newly issued term deposits (CDT) from [`axk9-g2nh`](https://www.datos.gov.co/d/axk9-g2nh). An existing book is mostly funded at the average. A loan that grows the book must be funded at the margin.
- **Expected loss** $\ell_s$: the share of exposure the bank expects to lose to default over 12 months, in % of the balance. Write $PD$ for the probability of default within 12 months, $LGD$ for the fraction lost after a default, and $EAD$ for the exposure then. Expected loss is $PD\times LGD\times EAD$, and $\ell = PD\times LGD$ per peso exposed.

**Where expected loss comes from.** The SFC's commercial reference model ([Circular Básica Contable y Financiera, Chapter XXXI, Annex 1](../calibration-manifest-2026-12-05.json); `cap31-anexo-1-rc.docx`, SHA-256 `7da27530…`, retrieved 2026-12-04) assigns each borrower a PD for migrating to default "en los próximos 12 meses". It sets an LGD of 55% for unsecured commercial loans, rising to 80% and then 100% the longer a loan stays in default. It requires the resulting expected losses to be booked as provisions. A bank's allowance on its commercial book is therefore a 12-month expected loss computed with the regulator's own matrices. The CUIF reports it per bank.

Two allowance ratios answer different questions:

| Basis | CUIF accounts | September 2026 decision | Measures |
| --- | --- | ---: | --- |
| Performing | 149505 / 141005: allowance on category A loans over their balance | 0.898% | Expected loss of a loan that has not deteriorated, which is how a new loan starts |
| All | (149500 + 148710) / 141000: total commercial allowance over gross | 4.601% | Also carries loans already in default, near 100% provisioned |

The performing basis is the primary input. Category A held 92% of the commercial book at the CUIF month used, June 2026. The performing ratio has stayed between 0.89% and 1.03% at every year-end from 2016 to 2025. The all-allowance ratio is an upper sensitivity.

**When each source is public.** The weekly lending rates reach the companion "latest two months" dataset about a week after the week ends (the week ending 27 November 2026 was published by 4 December). CDT rates are daily, and the newest day had appeared two days later. Both are assumed public at the end of the following month: $L=1$. The CUIF's newest month, September 2026, was loaded on 17 November, 48 days later, as with Formato 453. It gets the project's three-month lag, $L=3$. The `newest_month` field of every decision in the [results](../calibration-2026-12-05.json) shows which months it used.

## 2. Company size is not a segment

Lending rates are reported by company size (*gran*, *mediana*, *pequeña*, *microempresa*) and credit type (*preferencial o corporativo*, *ordinario*, *tesorería*, *especial*, *productivo*). The arrears data use Formato 453 segments (corporativo, empresarial, pymes). The SFC does not publish a correspondence. The reference model does size firms by assets: large above 15,000 legal monthly minimum wages (SMMLV), medium 5,000–15,000, small below 5,000. The primary mapping follows those classes:

| Mapping | Corporativo (19) | Empresarial (20) | Pymes (21) |
| --- | --- | --- | --- |
| `by_size` (primary) | Large firms | Medium firms | Small and micro firms |
| `by_credit_type` (sensitivity) | Preferential/corporate credit, any size | Ordinary credit, large and medium | Ordinary credit, small and micro |

Both use only *ordinario* and *preferencial o corporativo* loans. Treasury loans run under 30 days, while special and productive credit are small programs with their own rules. Under the alternative mapping the September 2026 corporativo rate is 14.17% instead of 16.54%, because preferential credit is priced well below ordinary credit to large firms.

The rate for a segment at decision $d$ is the amount-weighted mean over months $d-3$ to $d-1$:

$$
i_s=\frac{\sum_{w}\bar\imath_w M_w}{\sum_w M_w},
$$

where $w$ runs over the weekly cells mapped to $s$, $\bar\imath_w$ is the cell's published rate and $M_w$ its disbursed amount. If each cell's rate is itself amount-weighted over its loans, $\bar\imath_w M_w=\sum_{k\in w}i_k m_k$. The formula is then the amount-weighted mean over all loans: cells can be pooled without the original rows.

## 3. From annual rates to a three-month margin

The allocation horizon is one quarter, so each annual rate is converted. An E.A. rate $a$ compounds to $(1+a)^{1/4}-1$ over three months. The margin per peso is

$$
m_s=\big[(1+i_s)^{1/4}-1\big]-\big[(1+f)^{1/4}-1\big]-\tfrac14\ell_s .
$$

**Why a quarter of the annual expected loss.** If default arrives at a constant hazard, $PD_3=1-(1-PD)^{1/4}$. This is concave in $PD$ and lies above $PD/4$. Their ratio is $1.006$ at $PD=1.63\%$, the default probability implied by $\ell=0.898\%$ and $LGD=55\%$. Using $\ell/4$ understates the quarterly loss by about 0.6% of itself, or 0.001 pp of margin. The margin ignores fees, operating costs, capital and taxes. It is a spread net of expected loss, not a profit.

**What moves an allocation.** Let $x_s\ge0$ with $\sum_s x_s=1$ be the shares of a fixed stock. Adding the same constant $c$ to every $m_s$ changes the objective by $\sum_s x_s c=c$ for *every* feasible $x$, so the maximizing $x$ does not change. A common funding cost, or an expected loss equal across segments, sets the *level* of margin but not the *plan*. Only differences between segments matter: lending-rate spreads and segment-specific losses.

## 4. Caps from history

The cap $L$ limits the scenario arrears share $\sum_s x_s r_s$, where $r_s$ is the segment's arrears ratio forecast at $d+3$. Here it is carried forward from month $d-3$, the project's primary comparator. Candidate caps are the 50th, 75th and 90th nearest-rank percentiles of the pooled commercial arrears ratio over every month public by $d$: 138 months, from January 2015 to June 2026, for the September 2026 decision. A cap at the 75th percentile asks the portfolio to stay no riskier than the system was in three months out of four. That choice is an analytical decision, so the report solves all three.

## 5. Solve it at 30 September 2026

Inputs (CUIF and Formato 453 as of June 2026, rates June–August 2026):

| Segment | $i_s$ (% E.A.) | Quarterly rate | $r_s$ (%) | $m_s$ (pp per quarter) |
| --- | ---: | ---: | ---: | ---: |
| Corporativo | 16.5437 | 3.9016 | 1.9828 | 1.9807 |
| Empresarial | 17.5578 | 4.1269 | 5.7267 | 2.2060 |
| Pymes | 17.7897 | 4.1782 | 8.5262 | 2.2573 |

Average funding is 6.9599% E.A., or 1.6963% per quarter. A quarter of the performing loss is 0.2245 pp. The 75th-percentile cap is 4.6216%.

**A theorem that makes it hand-solvable.** The feasible set $P=\{x\in\mathbb R^n: x\ge0,\ \sum x_s=1,\ \sum x_s r_s\le L\}$ is bounded, since every share lies in $[0,1]$. A bounded, nonempty polyhedron has a vertex, and a linear objective attains its maximum over it at a vertex: the fundamental theorem of linear programming (Bertsimas and Tsitsiklis, *Introduction to Linear Optimization*, 1997, section 2.6). At a vertex of $P\subset\mathbb R^n$, $n$ linearly independent constraints hold with equality. Only two constraints are not of the form $x_s=0$, so at least $n-2$ shares are zero. So it suffices to compare single segments and pairs on the cap line. `solve` in `scripts/calibration.py` enumerates exactly those.

Corporativo alone is feasible, since 1.98 ≤ 4.62, but earns least. Moving from corporativo toward a riskier segment buys margin at the rate $(m_t-m_{19})/(r_t-r_{19})$ per point of arrears: 0.0602 toward empresarial and 0.0423 toward pymes. Empresarial is the better use of the risk budget, so the cap binds on the corporativo–empresarial line:

$$
x_{20}=\frac{4.6216-1.9828}{5.7267-1.9828}=0.7048,\qquad m=1.9807+0.7048(0.2253)=2.1395\text{ pp}.
$$

On COP 100 billion that is about COP 2.14 billion of margin net of expected loss over the quarter. Relaxing the cap by one point adds 0.0602 pp, about COP 60 million: the shadow price. The pymes margin is highest, but its arrears ratio makes each peso of margin cost more of the cap.

**Check.** Using the alternative mapping, corporativo earns 1.4474 pp and empresarial 2.2090 pp, with the same arrears and cap. Does the plan change? What happens to the shadow price?

**Solution.** The shares depend only on which line binds and on the arrears ratios. The slope toward empresarial is $(2.2090-1.4474)/3.7440=0.2034$. Toward pymes it is $(2.3813-1.4474)/6.5434=0.1427$. Empresarial still wins, so $x_{20}=0.7048$ again. The margin falls to $1.4474+0.7048(0.7616)=1.9842$ pp, and the shadow price rises to 0.2034. The cap is worth more because the safe segment now earns less.

## 6. Which assumptions matter over 48 decisions

The [report](../calibration-2026-12-05.json) repeats the calculation at every month-end from October 2022 to September 2026, under two mappings, two funding measures and three loss bases, at all three caps. At the 75th-percentile cap:

- **Funding and the loss basis.** These move every margin equally, so by section 3 they never change a plan. With the all-allowance loss and marginal CDT funding, at least one segment's margin is negative on 18 dates under the size mapping and on all 48 under the credit-type mapping. The optimal plan's own margin is negative on 11 and 18 dates. The level is fragile even where the plan is not.
- **Mapping.** The primary plan mixes corporativo and empresarial on 27 dates, holds corporativo alone on 9, empresarial alone on 3, and includes pymes on 9. Under the credit-type mapping, corporativo is cheaper credit and loses ground: corporativo–empresarial on 35 dates, empresarial alone on 9, empresarial–pymes on 4, and corporativo never alone.
- **Segment losses.** Scaling the performing loss by each segment's arrears ratio relative to the pooled ratio, $\ell_s=\ell\,r_s/\bar r$, keeps the exposure-weighted loss unchanged. Since $\bar r=\sum_s w_s r_s$ with balance weights $w_s$, $\sum_s w_s\ell_s=\ell$. This assumption changes the plan most: all-corporativo on 35 of 48 dates, because pymes then carries an expected loss of 2.25% against 0.52% for corporativo. Whether expected loss differs across segments as much as arrears do is the key unknown. The CUIF does not split allowances by segment.

**A loss check, and its limit.** Over the 12 months to June 2026, the written-off commercial stock (account 812010) grew by 0.32% of the gross balance a year earlier. Sales and recoveries reduce that stock, and the growth was negative in some windows, so it is only a lower bound on write-offs. It cannot validate the 0.90% expected loss.

**Limits.**
- Rates are for new disbursements, so they price the marginal loan, not the existing book.
- Funding and expected loss are system averages. Per-bank versions exist in the code (`funding_rate(..., bank=)` and `expected_loss_rate(..., bank=)`) but are not yet reported.
- The size mapping is an assumption, tested against one alternative.
- The carry-forward arrears forecast is the comparator from lessons 2–6, not a learned model.
- Margins exclude operating cost and capital.

Run `python3 scripts/calibration.py data/reference/calibration-17e9e8d16307.json.gz "$snapshot"` to regenerate the report offline. `python3 scripts/calibration_fetch.py` refetches the three sources and writes a new pinned snapshot.
