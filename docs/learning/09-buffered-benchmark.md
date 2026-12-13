# Did boosting learn when to be cautious? A buffered carry-forward benchmark

Lesson 8 found that boosting breached the arrears cap on 25 of 45 decisions, against 29 for carry-forward, for 0.0026 pp less margin per quarter. Every model underpredicted while arrears rose, and boosting less than carry-forward. That leaves two explanations. Boosting may have learned when arrears were about to rise. Or any forecast that sits a little higher would have done as well. This lesson tests the second explanation with a benchmark anyone could have run: carry-forward plus a buffer taken from its own past errors. It first fixes how plans are dated, so that every plan can be computed at its decision. The results are in [docs/allocations-matched-2026-12-07.json](../allocations-matched-2026-12-07.json), with lesson 7's primary margins, which leave out overdrafts and business cards. The lesson was first published with all products; that run is [docs/allocations-2026-12-07.json](../allocations-2026-12-07.json), and section 5 compares the two.

Prerequisites: the allocation and its scores (lessons 7 and 8), quantiles (lesson 7, section 4) and release dating (lessons 2 and 6).

## 1. A plan must be computable at its decision

In lesson 8, a model forecast bank–segment pair $i$ only if $i$ reported at both $d-3$ and $d+3$. Whether a bank reports at $d+3$ is not known at $d$. So a later fact chose which banks entered the plan. The fix splits the work in two:

1. **Plan at $d$.** Forecast every pair $i\in P_s$ with a valid report at $d-3$, aggregate to segments with origin weights, and solve. The code is `plan_inputs` in [scripts/allocation.py](../../scripts/allocation.py), with `unscored=True` passed through `realtime.forecasts` to the forecasters.
2. **Score after $d+3$ is published.** Measure the plan on $I_s\subseteq P_s$, the pairs that do report (`segment_outcomes`).

**The test.** Delete every Formato 453 record after month $d-3$, recompute the plan inputs at $d$, and compare them with those computed from the full snapshot. The inputs are the forecasts of every model, the buffers of section 3, the margins and the caps. If anything published later leaked in, they would differ. They are identical for 30 September 2026 (`DecisionDateTests`), whose 74 origin pairs have no outcome yet, and for 31 October 2023.

**What changed.** Forecasts moved on 16 of the 45 scored dates, by at most 0.00045 pp, because 1–2 small pairs had no report at $d+3$. Across the 1,350 scored comparisons (45 dates, 5 models, 3 caps, system and Bancolombia), no breach changed. This check was run with the all-products margins, and lesson 8's tables did not change. The plans for July–September 2026 are now recorded under `pending_plans`. They will be scored when October–December 2026 is published.

## 2. A uniform buffer is a tighter cap

Add the same $b$ (in pp, possibly negative) to every segment forecast. For any shares with $\sum_s x_s=1$,

$$
\sum_s x_s(\hat r_s+b)=\sum_s x_s\hat r_s+b\sum_s x_s=\sum_s x_s\hat r_s+b .
$$

So $\sum_s x_s(\hat r_s+b)\le c$ holds exactly when $\sum_s x_s\hat r_s\le c-b$. The two programs have the same feasible set and the same objective, so they have the same solutions. The shadow price is the same too, because the slope $(m_t-m_s)/(r_t-r_s)$ uses only differences of forecasts. A buffer is not a new model: it is a dated cap $c_d-b_d$. The plan is infeasible when even the safest segment exceeds it, $\min_s\hat r_s>c_d-b_d$. That never happened here, for any rule, cap or scope, including the three pending decisions. The test `test_a_uniform_buffer_is_a_tighter_cap` checks the identity on positive and negative buffers.

## 3. The buffer rule, fixed before the run

This rule was written into the handoff on 2026-12-07, before any buffered plan was computed.

**Past errors.** For every past decision $d'$, carry-forward's segment error is

$$
e_{s,d'}=r_{s,d'+3}-\hat r^{\,\text{carry}}_{s,d'+3}\quad\text{(pp)},
$$

aggregated as in lesson 8: origin-weighted forecasts and realized ratios over the pairs that report at both ends. A positive error is underprediction. The panel starts in January 2015, so the first error belongs to the decision of 30 April 2015 (`carry_errors`).

**Dating.** The outcome of decision $d'$ is the month $d'+3$, published three months later, at $d'+6$. An error is usable at decision $d$ only if $d'+6\le d$. The decision of 31 October 2023 can use the errors of 97 decisions, April 2015 to April 2023, three segments each: 291 values.

**Quantile.** The buffer $b_d$ is the nearest-rank quantile $q$ of the usable errors pooled across segments (lesson 7's `quantile`), for $q\in\{0.5, 0.75, 0.9\}$. The median is a bias correction: on half of past segment-dates, carry-forward erred upward by at least this much. The 75th and 90th percentiles add caution.

**Window.** The primary rule uses every usable error (expanding window). The sensitivity uses only the 24 most recent usable decisions. Bancolombia's buffer uses its own segment errors under the same rules.

**What the history looked like.** Carry-forward's mean error by decision year was positive in 2016–2018 (+0.37, +0.66 and +0.36 pp), when arrears rose. It was negative in 2020–2022 (−0.26, −0.37 and −0.40), when they fell, and positive again in 2023 (+0.62). Before the first scored decision, errors were positive about half the time (48.5%). So the expanding median buffer is small: between −0.015 and +0.106 pp over the 45 decisions. The 75th percentile ranges from 0.40 to 0.61 pp and the 90th from 0.99 to 1.09. The recent window follows the cycle: its median was −0.40 pp in October 2022, −0.33 in October 2023, +0.32 in October 2024 and +0.51 in April 2025.

## 4. A worked decision: 31 October 2023 again

The cap is $c=4.911214\%$. Carry-forward forecast 2.336118, 4.789792 and 8.588416% for corporativo, empresarial and pymes. The margins are $m_{19}=1.843938$, $m_{20}=2.057290$ and $m_{21}=2.070746$ pp. The buffers at this date were $b=0.020005$ (median) and $0.512123$ (75th percentile) pp. Buffers come from forecast errors alone, so they do not depend on the margins.

**Median buffer.** By section 2, solve carry-forward against the cap $4.911214-0.020005=4.891209\%$. Empresarial, at 4.789792%, is still under it, so as in lesson 8 the plan fills the remaining room toward pymes: $x_{21}=(4.891209-4.789792)/(8.588416-4.789792)=0.026698$. It earns 2.057649 pp. The realized ratio is $0.973302(5.240170)+0.026698(9.347046)=5.349816\%$, a breach of 0.438602 pp, a little less than carry-forward's 0.460231.

**75th-percentile buffer.** Solve carry-forward against the cap $4.911214-0.512123=4.399091\%$. Empresarial is above it and corporativo below. From corporativo, empresarial buys $0.213352/2.453674=0.0870$ pp of margin per point and pymes $0.226808/6.252298=0.0363$, so the plan lies on the corporativo–empresarial line:

$$
x_{20}=\frac{4.399091-2.336118}{4.789792-2.336118}=\frac{2.062973}{2.453674}=0.840769,\qquad x_{19}=0.159231 .
$$

The margin is $1.843938+0.840769(0.213352)=2.023318$ pp. The realized ratio is $0.159231(1.663123)+0.840769(5.240170)=4.670593\%$, under the cap. Boosting, which mixed 0.890234 empresarial, earned 2.033871 pp. The buffer avoided the same breach with 0.010553 pp less margin. With all products the shares were the same and the margins 3.013943 and 3.038894 pp. Both plans sit on the corporativo–empresarial line, where the forecasts alone set the shares.

**Check.** What is the smallest buffer that would have avoided the breach on this date?

**Solution.** While $b\le c-4.789792=0.121422$, empresarial fits under the tightened cap and the plan holds empresarial and pymes, whose realized ratios both exceed $c$: a breach. For larger $b$ the plan is on the corporativo–empresarial line, as for the 75th-percentile buffer. Lesson 8's check showed that this line stays under the cap when $x_{20}\le 0.908037$, using the realized ratios 1.663123 and 5.240170. With buffer $b$, $x_{20}=(c-b-2.336118)/2.453674$. Setting $(2.575096-b)/2.453674\le 0.908037$ gives $b\ge 2.575096-2.228027=0.347069$ pp, which is above 0.121422, so the case holds. The median buffer (0.020) was too small and the 75th percentile (0.512) large enough. No rule fixed in advance knew that 0.347 was the right amount on this date. The answer is the same as with all-products margins, since the binding line is the same.

## 5. Results over 45 decisions

System-wide segments, primary margins, cap at the 75th percentile:

| Policy | Breaches | Mean breach (pp) | Mean margin (pp/quarter) | Frozen breaches | Infeasible |
| --- | ---: | ---: | ---: | ---: | ---: |
| Passive mix, not optimized (section 8) | 0 | 0 | 1.5542 | not computed | 0 |
| Carry-forward | 29 | 0.2947 | 1.6523 | 35 | 0 |
| Boosting | 25 | 0.2860 | 1.6496 | 31 | 0 |
| Buffer, expanding median | 25 | 0.2756 | 1.6494 | 29 | 0 |
| Buffer, expanding 75th | 11 | 0.0723 | 1.6231 | 9 | 0 |
| Buffer, expanding 90th | 2 | 0.0069 | 1.5942 | 0 | 0 |
| Buffer, recent median | 23 | 0.3878 | 1.6471 | 27 | 0 |
| Buffer, recent 75th | 12 | 0.1946 | 1.6276 | 11 | 0 |
| Buffer, recent 90th | 8 | 0.1097 | 1.6083 | 8 | 0 |
| Perfect foresight | 0 | 0 | 1.6442 | 20 | 0 |

The expanding median buffer breached in 2 months of 2022, 11 of 2023, 10 of 2024, 1 of 2025 and 1 of 2026. Boosting breached in 2, 10, 10, 2 and 1, almost the same months.

**The comparison set in advance: boosting against the rule closest to it in margin.** For the system that rule is the expanding median buffer at the 75th and 90th percentiles, and the recent median at the 50th. The expanding median is shown at every cap:

| Cap | Boosting: breaches, margin | Expanding median: breaches, margin | Paired breach difference | Paired margin difference (pp) |
| --- | --- | --- | ---: | ---: |
| 50th percentile | 29, 1.6095 | 29, 1.6102 | +0.000 ± 0.031 | +0.0007 ± 0.0009 |
| 75th percentile | 25, 1.6496 | 25, 1.6494 | +0.000 ± 0.031 | −0.0003 ± 0.0009 |
| 90th percentile | 26, 1.6802 | 26, 1.6791 | +0.000 ± 0.031 | −0.0011 ± 0.0006 |

The differences are buffer minus boosting, with Newey–West standard errors at lag 5 (lesson 8, section 6). The expanding median breaches exactly as often as boosting at every cap, though not always on the same dates, for a few ten-thousandths of a point of margin. At the 50th percentile the recent median, 0.0004 pp from boosting in margin, breached 25 times against 29: a difference of −0.089 ± 0.095.

**Bancolombia** (its own margins, forecasts and errors, system caps). At the 75th percentile, boosting breached 22 times with a margin of 2.1132 pp. The expanding median buffer breached 23 times with 2.1141 pp: a paired breach difference of +0.022 ± 0.047 and a margin difference of +0.0009 ± 0.0022 pp. At the 50th and 90th percentiles the expanding median breached 23 and 25 times against boosting's 22 and 23. The rule closest in margin is the expanding median at the 50th percentile and the recent median at the 75th and 90th. The recent median breached 26 times at both, a difference of +0.089 ± 0.073 and +0.067 ± 0.079.

**The trade-off.** Ordered by margin at the 75th percentile, each policy gives breaches against margin:

- gross only 35 at 1.6555;
- carry-forward 29 at 1.6523;
- selected 28 at 1.6505;
- ridge 26 at 1.6503;
- boosting 25 at 1.6496;
- expanding median 25 at 1.6494;
- recent median 23 at 1.6471;
- recent 75th 12 at 1.6276;
- expanding 75th 11 at 1.6231;
- recent 90th 8 at 1.6083;
- expanding 90th 2 at 1.5942.

The larger buffers buy far fewer breaches at a real cost: the expanding 75th gives up 0.029 ± 0.003 pp against carry-forward and cuts the breach rate by 0.40 ± 0.10. Perfect foresight, at 0 breaches and 1.6442, shows how much of that cost comes from not knowing which dates need caution. A buffer is cautious on every date. The ideal is cautious only when it matters.

**What the product scope changed.** With all products, the same table read: carry-forward 24 breaches at 2.3631, boosting 20 at 2.3608, the expanding median 21 at 2.3603, the expanding 75th 6 at 2.3331, the expanding 90th 0 at 2.3034, and perfect foresight 0 at 2.3510. The expanding median then differed from boosting by at most one breach at every cap, and it was the rule closest in margin everywhere. Under the primary margins every level falls by about 0.71 pp and breaches rise, because the plans hold more pymes and the cap binds more often (lesson 8, section 5). The comparison between boosting and the expanding median does not change.

## 6. What this shows and what it cannot

- **Boosting's advantage is matched by a common shift re-estimated each month.** The median buffer is the same for all three segments, but it moves over time: from −0.015 to +0.106 pp across the 48 decisions. Frozen at its first value, 0.020005 pp, it gives 27 breaches and 1.6512 pp instead of 25 and 1.6494 (`tests/test_passive.py` re-solves this). Over these 45 decisions, a rule anyone could have computed from carry-forward's own published errors matches boosting's breaches and margin. For the system it breaches exactly as often at every cap; for Bancolombia it breaches one or two times more. This holds under both product scopes. There is no evidence that boosting learned *when* to be cautious beyond being slightly higher on average.
- **It does not show that boosting learned nothing.** With 45 overlapping decisions in a single arrears cycle, the standard errors are 0.03–0.05 on breach rates. They cannot separate a common shift from a small amount of timing. Earlier decisions from a different cycle would help, but lesson 10 showed that Formato 88 cannot supply them for three segments.
- **The recent window is the risky choice.** Its median was negative at first, below carry-forward, because arrears had fallen in 2020–2022. It became cautious only after 2024 errors were published. For the system it did slightly better than the expanding median at the 75th percentile (23 breaches against 25). For Bancolombia it did worse (26 against 23), and the rule would have hurt if the cycle had turned the other way.
- **Choices fixed in advance, and their limits.** The three quantiles and both windows were fixed before the run, and all six results are reported. The rule itself was written after lesson 8 showed a downward bias in 2022–2026. The buffer only uses errors public at each decision, so that knowledge cannot enter a plan. It may still have shaped the question.

**Limits.**

- All of lesson 8's limits apply: one cycle, a hypothetical book that performs like the system segment, no operating cost or capital, and revised data.
- Errors are pooled across segments, so the buffer does not distinguish a risky segment from a safe one. A per-segment buffer would no longer be a cap change and could reorder the segments.
- The quantile rule ignores the overlap of past errors, which share months like the scored decisions. It is a rule, not an estimated probability of breach.

## 7. Reading the demo chart

`python3 scripts/demo.py` draws section 5's main rows in [the demo page](../demo/index.html): one point per policy at the 75th-percentile cap. The hollow point is section 8's passive mix, which does not solve the program; at 0 breaches and 1.5542 pp it sits below perfect foresight, as the proposition below requires.

**The axes.** The horizontal position is the number of the 45 decisions whose realized arrears exceeded the cap, so left is safer. The vertical position is the mean over those decisions of the modeled quarterly margin, in percentage points, so up earns more. Both are computed per decision, then counted or averaged: a point is a whole policy, not a decision.

**What moves a point.** Every policy solves the same linear program at each decision: maximize $\sum_s x_s m_s$ subject to $\sum_s x_s = 1$, $x \ge 0$ and $\sum_s x_s r_s \le c$. Here $m_s$ is segment $s$'s margin, $c$ the cap, and $r_s$ the arrears ratio the policy plugs in. Only $r$ differs between policies: a forecast, a forecast plus a buffer, or for perfect foresight the realized ratio $\rho_s$. A larger $r$ tightens the constraint, so the plan holds less of the riskier, higher-margin segments. It moves down, because it earns less, and left, because its realized arrears $\sum_s x_s \rho_s$ fall. The dashed path on the chart is that movement as carry-forward's buffer grows.

**Why perfect foresight is not the top corner.** The best corner would be top left: no breaches and the most margin. Perfect foresight sits at zero breaches, but below carry-forward. That is not a flaw of the bound.

*Proposition.* At any decision, a plan $x$ whose realized arrears stay within the cap earns at most perfect foresight's margin. Equivalently, a plan that earns more than perfect foresight at a decision breaches at that decision.

*Proof.* Perfect foresight's plan $x^*$ maximizes $\sum_s x_s m_s$ over the set $F = \{x : \sum_s x_s = 1,\ x \ge 0,\ \sum_s x_s \rho_s \le c\}$. The solver is exact: with one budget row and one risk row an optimum lies at a vertex, and it enumerates all of them (lesson 7, section 5). If $\sum_s x_s \rho_s \le c$, then $x \in F$, so $\sum_s x_s m_s \le \sum_s x^*_s m_s$. The contrapositive is the second statement. ∎

Averaging over the 45 decisions: a policy that never breaches has mean margin at most perfect foresight's 1.6442 pp. A policy above that line earns its extra margin only on the dates it breaches. No point can sit above perfect foresight at zero breaches. Carry-forward's extra mean margin, $1.652256-1.644209=0.008047$ pp, is paid for with 29 breaches. In the file, 676 plans earn more than perfect foresight at their decision, across every policy, cap and date, and all 676 breach (`tests.test_demo`).

(The breach flag in `scripts/allocation.py` allows a tolerance of $10^{-9}$ pp above the cap, so a plan within that tolerance could exceed perfect foresight by at most its shadow price times $10^{-9}$. No plan in the file is in that position.)

**A worked decision: 31 October 2023, cap 4.911214%.** The segment margins are 1.843938, 2.057290 and 2.070746 pp for corporativo, empresarial and pymes, and the realized ratios three months later are 1.663123, 5.240170 and 9.347046%. The values are as stored in `docs/allocations-matched-2026-12-07.json`, to six decimals.

| Policy | Shares $x_{19}, x_{20}, x_{21}$ | Margin (pp) | Realized arrears (%) | Breach |
| --- | --- | ---: | ---: | --- |
| Carry-forward | 0, 0.968035, 0.031965 | 2.057720 | 5.371445 | yes |
| Perfect foresight | 0.091963, 0.908037, 0 | 2.037670 | 4.911214 | no; the cap binds |
| 90th-percentile buffer | 0.384573, 0.615427, 0 | 1.975241 | 3.864534 | no |

Carry-forward earns $2.057720-2.037670=0.020050$ pp more than perfect foresight on this date and breaches. The buffer does not breach and earns $2.037670-1.975241=0.062429$ pp less. That is the price of caution on a date when less caution would have sufficed: perfect foresight's 0.908037 of empresarial was safe, the buffer's 0.615427 more than safe.

**Check.** (a) From the shares and realized ratios above, compute carry-forward's realized arrears and perfect foresight's margin. (b) A policy with 0 breaches over the 45 decisions shows a mean margin of 1.6500 pp. What does the proposition say about it?

**Solution.** (a) $0.968035 \times 5.240170 + 0.031965 \times 9.347046 = 5.072668 + 0.298778 = 5.371446\%$, above $c = 4.911214\%$. The table's 5.371445 differs in the last digit because the file rounds shares and ratios to six decimals, but the solver used them unrounded. Perfect foresight earns $0.091963 \times 1.843938 + 0.908037 \times 2.057290 = 0.169574 + 1.868095 = 2.037669$ pp, the table's 2.037670 up to the same rounding. (b) It is impossible. Each of its plans lies within the cap, so each earns at most perfect foresight's margin on that date, and the mean is at most 1.6442. A report showing it has an error: its margins or its breaches were computed on different inputs.

## 8. A plan that does not optimize

Every policy above solves the linear program, so each moves the book wherever margin is highest until the forecast reaches the cap. An outside review (2026-12-13) pointed out that this table had no policy that does not move at all. The simplest is the **passive mix**: at decision $d$, keep the system's own segment shares in the newest public report, month $d-3$. It needs no forecast and no solver. `python3 scripts/passive.py > docs/passive-2026-12-13.json` scores it from committed files, with the same margins, realized arrears and caps.

| Cap | Passive mix: breaches, margin (pp) | Carry-forward | 90th-percentile buffer | Perfect foresight |
| --- | --- | --- | --- | --- |
| 50th percentile | 3, 1.5542 | 31, 1.6132 | 2, 1.5499 | 0, 1.6013 |
| 75th percentile | 0, 1.5542 | 29, 1.6523 | 2, 1.5942 | 0, 1.6442 |
| 90th percentile | 0, 1.5542 | 29, 1.6818 | 2, 1.6286 | 0, 1.6767 |

The passive mix earns the same at every cap, because the cap never changes it. At the 75th percentile its realized arrears stayed at least 0.66 pp under the cap on every date. Carry-forward moved on average 49% of the book away from it (half the sum of absolute share changes), and up to 86%.

**Why an optimized plan breaches so often.** When the cap binds, the plan sits exactly on it: $x\cdot\hat r=c$, where $\hat r$ is the forecast the policy used (with its buffer, if any).

*Proposition.* If $x\cdot\hat r=c$, the plan breaches if and only if $x\cdot(\rho-\hat r)>0$, where $\rho$ is the realized ratio. That is, it breaches exactly when the forecast was too low on the plan's own mix.

*Proof.* $x\cdot\rho-c=x\cdot\rho-x\cdot\hat r=x\cdot(\rho-\hat r)$. ∎

So an optimizer that fills the cap turns every shortfall on its chosen mix, however small, into a breach. The breach count then measures how often the forecast was too low on that mix, not by how much. In the file, the cap binds for 44 of carry-forward's 45 plans, and all 44 breach exactly when this sign is positive. The same holds for boosting and the 90th-percentile buffer. The remaining plan of each (April 2023, all empresarial) left room on its own forecast, 1.20 pp for carry-forward and boosting and 0.20 pp for the 90th-percentile buffer, whose buffer added 1.00 pp, and did not breach. In a period of rising arrears, forecasts that do not anticipate the rise come in low on more than half the dates, hence 29 of 45. A buffer $b$ breaches only when the shortfall exceeds $b$. The passive mix breaches only when the shortfall exceeds its room, $c-x\cdot\hat r$.

**What this changes.** The "caution" of section 5 is room left under the cap. A buffer leaves room by tightening the cap. The passive mix leaves room by not moving. Optimizing buys margin with that room: carry-forward earns 0.098 pp more than the passive mix for 29 breaches, and the 90th-percentile buffer earns 0.040 pp more for 2. Whether any of that is worth it depends on how far a real book can move in a month. A real book usually cannot shift half its corporate loans into pymes within a month, yet this simulation allows it. HANDOFF queues that question.

**Worked decision: 31 October 2023, cap 4.911214%.** The newest report, July 2023, gives the system mix 0.678347 corporativo, 0.131757 empresarial and 0.189896 pymes. With section 7's margins and realized ratios, the passive plan earns $0.678347(1.843938)+0.131757(2.057290)+0.189896(2.070746)=1.915119$ pp. Its realized arrears are $0.678347(1.663123)+0.131757(5.240170)+0.189896(9.347046)=3.593570\%$, 1.317644 pp under the cap. Carry-forward earned 2.057720 pp and breached by 0.460231. To get from the passive mix to its plan, carry-forward moved 0.836278 of the book.

**Check.** A plan fills a cap of 5.0%: $x=(0,0.9,0.1)$ with forecast $\hat r=(2.0,4.8,6.8)$. The realized ratios are $\rho=(1.9,4.9,7.0)$. (a) Does it breach, and by how much? (b) The passive mix is $(0.68,0.13,0.19)$. What is its room under the cap on the forecast, and on the outcome?

**Solution.** (a) $x\cdot\hat r=0.9(4.8)+0.1(6.8)=5.0$, so the cap binds. $x\cdot(\rho-\hat r)=0.9(0.1)+0.1(0.2)=0.11>0$: it breaches by 0.11 pp, even though corporativo's ratio fell. (b) $0.68(2.0)+0.13(4.8)+0.19(6.8)=3.276$, so its forecast room is 1.724 pp. On the outcome, $0.68(1.9)+0.13(4.9)+0.19(7.0)=3.259$, so its room is 1.741 pp. The same forecast errors that broke the binding plan leave it far from the cap.

## 9. A book that can only move so fast

Every plan so far may move the whole book at every decision: carry-forward moved up to 78% in one month. A bank cannot sell most of its corporate loans and lend the proceeds to small firms within a month. This section adds that limit and re-solves the 45 decisions. Prerequisites: section 8 and the linear program of lesson 7.

**The limit.** Let $p$ be the plan of the previous month. The share of the book that moves is $\tfrac12\lVert x-p\rVert_1=\tfrac12\sum_s|x_s-p_s|$: what leaves some segments, which equals what enters the others, since both plans sum to one. The new program is

$$\max_x \sum_s m_s x_s \quad\text{s.t.}\quad \sum_s x_s=1,\ x\ge0,\ \sum_s r_s x_s\le c,\ \tfrac12\sum_s|x_s-p_s|\le\delta .$$

The first plan starts from the system mix published at the first decision, section 8's passive mix for 31 October 2022: 0.638874, 0.151312 and 0.209814. Each later plan starts from the one before.

**The absolute values are linear constraints.** *Claim.* For any $z\in\mathbb R^3$, $\sum_s|z_s|\le t$ holds exactly when $\sigma\cdot z\le t$ for all eight sign vectors $\sigma\in\{-1,1\}^3$. *Proof.* $\sigma\cdot z\le\sum_s|\sigma_s z_s|=\sum_s|z_s|$ for every $\sigma$, with equality when $\sigma_s$ is the sign of $z_s$. So the largest $\sigma\cdot z$ is $\sum_s|z_s|$, and it is at most $t$ exactly when all eight are. ∎ The program therefore stays linear, with eight more rows.

**Solving it exactly.** Substitute $x_{19}=1-x_{20}-x_{21}$. Every constraint becomes a half-plane in $(x_{20},x_{21})$: two signs, the budget, the cap and the eight mobility rows, twelve lines in all. The feasible set is a bounded polygon, and a linear objective over a nonempty bounded polygon attains its maximum at a corner (Bertsimas and Tsitsiklis, 1997, section 2.6). A corner is where two of the lines cross and every constraint holds (section 2.2). `scripts/mobility.py` enumerates the 66 crossings in exact fractions, keeps the feasible ones, and takes the best. Ties go to the least forecast arrears, as in lesson 7's solver. With $\delta$ removed, it reproduces all 18 unrestricted policy-and-cap results of the file, plan by plan.

**When no plan within $\delta$ meets the cap.** If the forecast rises or the cap falls, the previous plan may be above the cap with no plan within $\delta$ below it. The plan then moves as far toward safety as $\delta$ allows: it minimizes $\sum_s r_s x_s$ within $\delta$. The decision is marked infeasible. This is a choice: the alternative, refusing to plan, does not describe a book that already exists.

**Calibrating $\delta$ from public data.** A real bank's mix does move: loans mature, new ones are made, and firms change size band. The Formato 453 snapshot gives each bank's gross balance by segment every month. For each bank and report month $t$, take $\tfrac12\lVert w_t-w_{t-1}\rVert_1$, where $w_t$ is the bank's own mix. Weight it by the bank's gross balance at $t-1$, so large banks count more. To use only what was public at the first decision, use report months January 2015 to July 2022: 2,090 bank-months.

| Weighted quantile | $\delta$ (share of the book per month) |
| --- | ---: |
| Median | 0.005716 |
| 90th percentile (primary) | 0.018763 |
| 99th percentile | 0.054956 |

These changes include firms moving between size bands, which is not a lending decision. They overstate how much a bank chooses to move, so the limits are generous rather than strict. The 90th percentile is primary: a pace that a bank reaches in one month in ten.

**Worked decision: 31 October 2022, carry-forward, $\delta=0.018763$.** The margins are 1.917803, 2.208635 and 2.451220 pp, the forecasts 1.368534, 3.673318 and 7.579272%, and the cap 4.950049%. At the starting mix the forecast is 3.020375%, 1.93 pp under the cap, so the cap is not the obstacle. The highest-margin move is out of corporativo, the lowest margin, into pymes, the highest. *Claim:* with the cap slack, no plan within $\delta$ gains more than $\delta(m_{\max}-m_{\min})$, provided the lowest-margin segment holds at least $\delta$. *Proof:* write $z=x-p$. The positive parts sum to some $u\le\delta$ and the negative parts sum to $-u$, so $\sum_s m_s z_s\le u\,m_{\max}-u\,m_{\min}\le\delta(m_{\max}-m_{\min})$. Equality holds when $\delta$ moves from the lowest to the highest margin. ∎ So $x=(0.638874-0.018763,\ 0.151312,\ 0.209814+0.018763)=(0.620111,\ 0.151312,\ 0.228577)$. The margin rises by $0.018763\times(2.451220-1.917803)=0.010009$, from 2.073728 to 2.083736 pp. The forecast rises to 3.136907%. Without the limit, the same decision moved to 0, 0.673132 and 0.326868: 64% of the book in one month.

**Results at the 75th-percentile cap.** Breaches of 45, then mean quarterly margin in pp:

| Policy | $\delta$ = median | 90th percentile | 99th percentile | No limit |
| --- | --- | --- | --- | --- |
| Carry-forward | 13, 1.5954 | 21, 1.6042 | 30, 1.6239 | 29, 1.6523 |
| Gradient boosting | 10, 1.5934 | 19, 1.6015 | 27, 1.6212 | 25, 1.6496 |
| Median buffer | 11, 1.5933 | 19, 1.6016 | 26, 1.6213 | 25, 1.6494 |
| 75th-percentile buffer | 2, 1.5790 | 2, 1.5825 | 12, 1.6011 | 11, 1.6231 |
| 90th-percentile buffer | 0, 1.5615 | 0, 1.5637 | 2, 1.5773 | 2, 1.5942 |
| Perfect foresight | 9, 1.5960 | 8, 1.6037 | 2, 1.6217 | 0, 1.6442 |
| Passive mix (section 8) | 0, 1.5542 | | | |

Three results:
- **A speed limit reduces breaches but does not remove them.** At the primary pace, carry-forward breaches 21 times instead of 29. The plan still moves toward the cap every month. It gets there more slowly, then cannot retreat in time when the forecast or the cap turns. Of its 21 breaches, 7 come in months where no plan within $\delta$ met the cap.
- **The buffer still decides.** The 90th-percentile buffer breaches 0 times at the median and primary pace, and earns 0.0095 pp more than the passive mix at the primary pace. Boosting and the median buffer stay within one breach of each other at every pace.
- **Perfect foresight now breaches.** *Claim:* a perfect-foresight plan breaches exactly at the decisions marked infeasible. *Proof:* it plans with the realized ratios $\rho$. If some plan within $\delta$ has $\rho\cdot x\le c$, the chosen plan is one of them and does not breach. If none does, every plan within $\delta$, the chosen one included, has $\rho\cdot x>c$. ∎ Knowing one quarter ahead is not enough when the book cannot move fast: a planner who chases each month's best plan can be trapped by the next.

**Limits.**
- Each plan optimizes one month at a time. A planner aware of the speed limit would keep room for months when it must retreat. Section 10 measures what that is worth.
- The starting mix and the pace are the system's, not a particular bank's.
- All of section 8's limits apply.

**Check.** Margins $m=(1,2,3)$, forecasts $r=(2,5,9)\%$, previous plan $p=(0.6,0.2,0.2)$, $\delta=0.1$. (a) Solve with cap $c=5\%$. (b) Solve with $c=3\%$. (c) With $c=5\%$ and no limit, what is the best plan?

**Solution.** (a) At $p$ the forecast is $1.2+1.0+1.8=4.0\%$, 1 pp of room. Moving $\delta$ from corporativo to pymes adds $0.1\times(9-2)=0.7$ pp of forecast, which fits. By the claim it is the best move: $x=(0.5,0.2,0.3)$, margin $1.6+0.1\times2=1.8$, forecast 4.7%. (b) The safest move within $\delta$ takes 0.1 from pymes, the riskiest, to corporativo, the safest. It gives $x=(0.7,0.2,0.1)$ with forecast $1.4+1.0+0.9=3.3\%>3\%$, so the decision is infeasible and the plan is $(0.7,0.2,0.1)$. (c) All empresarial: forecast exactly 5%, margin 2. Mixing corporativo and pymes to reach the cap gives $x_{21}=(5-2)/(9-2)=3/7$ and margin $4/7+9/7=13/7<2$. `tests/test_mobility.py` checks all three.

## 10. What planning ahead is worth

Section 9's plans look one month ahead and get trapped near the cap. This section measures how much a planner who sees further could earn. It is an upper bound on the value of information under the speed limit, not a policy anyone can run. Prerequisites: section 9.

**Two benchmarks that need no forecast.**
- **Fixed mix.** Hold the mix published at the first decision, 0.638874, 0.151312 and 0.209814, for all 45 decisions. It never moves. At the 75th-percentile cap it breaches 0 times with 1.570457 pp: more than the 90th-percentile buffer under the primary pace (1.5637) and more than the updated passive mix (1.5542, which follows the system toward corporativo). This depends on the cap. At the 50th-percentile cap the same mix breaches 25 times.
- **The full-horizon oracle.** Plan all 45 months at once, knowing every realized ratio, under the same limit $\delta$ from the same start.

**The multi-period program.** With shares $x_1,\dots,x_T$ and $x_0$ the starting mix:

$$\max \sum_{t=1}^T m_t\cdot x_t \quad\text{s.t., for each }t:\quad \mathbf 1\cdot x_t=1,\ x_t\ge0,\ \rho_t\cdot x_t\le c_t+v_t,\ v_t\ge0,\ \tfrac12\lVert x_t-x_{t-1}\rVert_1\le\delta .$$

The excess $v_t$ lets a month exceed its cap when no path can avoid it. The program is solved twice: first for the least total excess $v^*=\min\sum_t v_t$, then for the most margin subject to $\sum_t v_t\le v^*$. With section 9's substitution and its eight rows per month, the 45-month program has 135 variables and 450 rows. That is too many corners to enumerate.

**The simplex method.** It walks from corner to corner, always uphill, until no neighbour is better.
- Write each row as an equation with a *slack*, $a\cdot x+s=b$, $s\ge0$.
- A *basis* is one variable per row. Set the others to zero and solve: if every basic value is nonnegative, the point is a corner (Bertsimas and Tsitsiklis, 1997, section 2.3).
- Express the objective in the nonbasic variables, $z=z_0+\sum_j d_jx_j$. If every *reduced cost* $d_j\le0$, no move improves $z$, and the corner is optimal (section 3.1).
- Otherwise, raise one $x_e$ with $d_e>0$. It can rise until the first basic variable reaches zero: the *ratio test*, the smallest $b_r/a_{re}$ over rows with $a_{re}>0$. That variable leaves the basis and $x_e$ enters: a *pivot*.
- Choosing the lowest-numbered improving column, and breaking ties in the ratio test by lowest number, is *Bland's rule*. It cannot cycle, so the method ends (section 3.4).
- When some $b<0$, the all-slack basis is not a corner. Phase 1 first maximizes minus the sum of artificial variables added to those rows. It reaches zero exactly when the program is feasible (section 3.5).

`scripts/lp.py` does this in exact fractions. `tests/test_mobility.py` checks it on a textbook problem, on a problem that needs phase 1, on an infeasible one, and against section 9's corner enumeration on 300 random single-month problems. The full oracle takes under two seconds.

**Example by hand.** Maximize $3x+5y$ subject to $x\le4$, $2y\le12$, $3x+2y\le18$. Start with the slacks basic: $x=y=0$, $z=0$. Both reduced costs are positive. Bland enters $x$. The ratio test gives $\min(4/1,\ 18/3)=4$: $x=4$, and the first slack leaves. Now $z=12+5y$, and $y$ enters. The ratios are $12/2=6$ and $(18-12)/2=3$, so $y=3$, $z=27$. In terms of the nonbasic slacks, $z=27+\tfrac92s_1-\tfrac52s_3$, so $s_1$ enters. Raising it lowers $x=4-s_1$ and $s_2=6-3s_1+s_3$, so the ratios are $\min(4/1,\ 6/3)=2$ and $s_2$ leaves. Then $x=2$, $y=6$ and $z=36-\tfrac32s_2-s_3$. Every reduced cost is negative, so $z=36$ is optimal.

**A theorem that makes the bound meaningful.** *Claim.* Suppose the oracle's least total excess is zero. Then no policy that starts from $x_0$, moves at most $\delta$ a month and never breaches earns more total margin than the oracle, whatever information it uses. *Proof.* Such a policy's path satisfies every row with $v_t=0$. So it is feasible for the second solve, whose maximum is the oracle's margin. ∎ Here the least excess is zero at every pace and cap, so the oracle bounds every breach-free policy.

**Results under the primary pace, $\delta=0.018763$.** Perfect foresight over a rolling window of $H$ decisions plans months $t,\dots,t+H-1$, implements month $t$, and re-plans. $H=1$ is section 9's one-month plan, and it reproduces those results at every pace and cap.

| Cap | Fixed mix | $H=1$ | $H=3$ | $H=6$ | $H=12$ | Full horizon |
| --- | --- | --- | --- | --- | --- | --- |
| 50th percentile | 25, 1.5705 | 9, 1.5731 | 0, 1.5717 | 0, 1.5722 | 0, 1.5730 | 0, 1.5758 |
| 75th percentile | 0, 1.5705 | 8, 1.6037 | 0, 1.6042 | 0, 1.6049 | 0, 1.6053 | 0, 1.6074 |
| 90th percentile | 0, 1.5705 | 5, 1.6286 | 0, 1.6297 | 0, 1.6301 | 0, 1.6297 | 0, 1.6315 |

Breaches of 45, then mean quarterly margin in pp. The median and 99th-percentile paces are in `docs/mobility-2026-12-13.json`. At the median pace, three decisions of lookahead are not enough: 4 breaches remain at the 75th-percentile cap, and the 50th needs the full horizon.

What it shows:
- **The value of information here is small.** At the 75th-percentile cap, the oracle earns $1.607382-1.570457=0.036925$ pp a quarter over the fixed mix. That is 3.7 basis points, the most any breach-free policy could add from that start at this pace.
- **Lookahead matters more than precision.** Knowing the outcomes of the next three decisions removes every breach at the primary pace. Perfect knowledge of one decision leaves eight.
- **The rolling margins are not monotone in $H$.** $H=1$ earns more than $H=3$ at the 50th-percentile cap by breaching nine times. Only breach-free policies are bounded by the claim.
- **No implementable policy in this project reaches the fixed mix at this cap without breaching.** The best breach-free one, the 90th-percentile buffer, earns 0.0068 pp less. At the 50th-percentile cap the fixed mix fails badly, so "hold still" is not a rule either.

**Limits.**
- Every number assumes section 9's starting mix and pace, the primary margins, and one cycle.
- With $H$ decisions of lookahead, perfect foresight sees outcomes up to $H+2$ months past the decision. It is an unreachable benchmark, not a target.
- An implementable multi-period planner needs forecasts for several future months and for the cap. HANDOFF queues it.

**Check.** Margins $m=(1,2,3)$ and forecasts $r=(2,5,9)\%$ in both months, start $p=(0.6,0.2,0.2)$, $\delta=0.1$. The cap is 5% in month 1 and 3.4% in month 2. (a) Section 9's one-month planner moves to $(0.5,0.2,0.3)$ in month 1. Show that month 2 must breach. (b) Show that month 1's forecast must be at most 4.1% for month 2 to meet its cap. (c) The solver's two-month plan is $x_1=(37/70,\ 3/10,\ 6/35)$ and $x_2=(22/35,\ 3/10,\ 1/14)$. Check that it moves at most $\delta$ each month and meets both caps. Compare its total margin with the plan that holds $p$ in month 1, then moves $3/35$ from pymes to corporativo.

**Solution.** (a) The fastest way to lower the forecast moves from pymes (9%) to corporativo (2%), 7 pp per unit of book. From $(0.5,0.2,0.3)$, at 4.7%, the lowest reachable forecast is $4.7-0.7=4.0\%>3.4\%$. (b) By the same rate, month 2's forecast is at least month 1's minus $0.7$, so month 1's must be at most $3.4+0.7=4.1\%$. (c) Month 1 moves $1/10$ into empresarial, from corporativo ($5/70$) and pymes ($2/70$). Month 2 moves $7/70=1/10$ from pymes to corporativo. The forecasts are $(74+105+108)/70=4.1\%$, within 5%, and $(88+105+45)/70=3.4\%$, exactly the cap. The margins are $115/70$ and $101/70$, a total of $216/70=3.0857$. Holding $p$ earns $1.6$, then $1.6-2\cdot\tfrac{3}{35}=1.4286$, a total of $3.0286$. The oracle earns more in total because it does not use month 1's room on pymes, which it would have to unwind. `tests/test_mobility.py` checks that this plan is optimal.

Run `python3 scripts/mobility.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz > docs/mobility-2026-12-13.json` to regenerate sections 9 and 10 (about 40 seconds). The default tests regenerate everything except the rolling lookahead, which `FULL_REGENERATION=1` adds.

Run `python3 scripts/allocation.py "$snapshot" > docs/allocations-matched-2026-12-07.json` to regenerate the plans, buffers and scores offline (about five minutes). Add `--calibration docs/calibration-2026-12-05.json` for the all-products report.
