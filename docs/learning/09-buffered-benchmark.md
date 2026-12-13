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

Run `python3 scripts/allocation.py "$snapshot" > docs/allocations-matched-2026-12-07.json` to regenerate the plans, buffers and scores offline (about five minutes). Add `--calibration docs/calibration-2026-12-05.json` for the all-products report.
