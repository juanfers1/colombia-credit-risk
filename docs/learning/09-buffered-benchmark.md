# Did boosting learn when to be cautious? A buffered carry-forward benchmark

Lesson 8 found that boosting breached the arrears cap on 20 of 45 decisions, against 24 for carry-forward, for 0.0023 pp less margin per quarter. Every model underpredicted while arrears rose, and boosting less than carry-forward. That leaves two explanations. Boosting may have learned when arrears were about to rise. Or any forecast that sits a little higher would have done as well. This lesson tests the second explanation with a benchmark anyone could have run: carry-forward plus a buffer taken from its own past errors. It first fixes how plans are dated, so that every plan can be computed at its decision. The results are in [docs/allocations-2026-12-07.json](../allocations-2026-12-07.json).

Prerequisites: the allocation and its scores (lessons 7 and 8), quantiles (lesson 7, section 4) and release dating (lessons 2 and 6).

## 1. A plan must be computable at its decision

In lesson 8, a model forecast bank–segment pair $i$ only if $i$ reported at both $d-3$ and $d+3$. Whether a bank reports at $d+3$ is not known at $d$. So a later fact chose which banks entered the plan. The fix splits the work in two:

1. **Plan at $d$.** Forecast every pair $i\in P_s$ with a valid report at $d-3$, aggregate to segments with origin weights, and solve. The code is `plan_inputs` in [scripts/allocation.py](../../scripts/allocation.py), with `unscored=True` passed through `realtime.forecasts` to the forecasters.
2. **Score after $d+3$ is published.** Measure the plan on $I_s\subseteq P_s$, the pairs that do report (`segment_outcomes`).

**The test.** Delete every Formato 453 record after month $d-3$, recompute the plan inputs at $d$, and compare them with those computed from the full snapshot. The inputs are the forecasts of every model, the buffers of section 3, the margins and the caps. If anything published later leaked in, they would differ. They are identical for 30 September 2026 (`DecisionDateTests`), whose 74 origin pairs have no outcome yet, and for 31 October 2023.

**What changed.** Forecasts moved on 16 of the 45 scored dates, by at most 0.00045 pp, because 1–2 small pairs had no report at $d+3$. Across the 1,350 scored comparisons (45 dates, 5 models, 3 caps, system and Bancolombia), no breach changed. Lesson 8's tables are unchanged. The plans for July–September 2026 are now recorded under `pending_plans`. They will be scored when October–December 2026 is published.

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

The cap is $c=4.911214\%$. Carry-forward forecast 2.336118, 4.789792 and 8.588416% for corporativo, empresarial and pymes. The margins are $m_{19}=2.589851$ and $m_{20}=3.094261$ pp. The buffers at this date were $b=0.020005$ (median) and $0.512123$ (75th percentile) pp.

**Median buffer.** Empresarial becomes $4.789792+0.020005=4.809797\%$, still under the cap. The plan is all empresarial, as with carry-forward. It breaches by 0.328956 pp, as in lesson 8.

**75th-percentile buffer.** By section 2, solve carry-forward against the cap $4.911214-0.512123=4.399091\%$. Empresarial is above it and corporativo below, and empresarial earns more, so the plan lies on the corporativo–empresarial line:

$$
x_{20}=\frac{4.399091-2.336118}{4.789792-2.336118}=\frac{2.062973}{2.453674}=0.840769,\qquad x_{19}=0.159231 .
$$

The margin is $0.159231(2.589851)+0.840769(3.094261)=3.013943$ pp. The realized ratio is $0.159231(1.663123)+0.840769(5.240170)=4.670593\%$, under the cap. Boosting, which mixed 0.890234 empresarial, earned 3.038894 pp. The buffer avoided the same breach with 0.024951 pp less margin.

**Check.** What is the smallest buffer that would have avoided the breach on this date?

**Solution.** Lesson 8's check showed that the plan stays under the cap when $x_{20}\le 0.908037$, using the realized ratios 1.663123 and 5.240170. With buffer $b$, and as long as the buffered empresarial forecast exceeds the cap, $x_{20}=(c-b-2.336118)/2.453674$. Setting $(2.575096-b)/2.453674\le 0.908037$ gives $b\ge 2.575096-2.228027=0.347069$ pp. Empresarial then forecasts $5.136861>c$, so the assumption holds. The median buffer (0.020) was too small and the 75th percentile (0.512) large enough. No rule fixed in advance knew that 0.347 was the right amount on this date.

## 5. Results over 45 decisions

System-wide segments, primary margins, cap at the 75th percentile:

| Policy | Breaches | Mean breach (pp) | Mean margin (pp/quarter) | Frozen breaches | Infeasible |
| --- | ---: | ---: | ---: | ---: | ---: |
| Carry-forward | 24 | 0.1935 | 2.3631 | 27 | 0 |
| Boosting | 20 | 0.1854 | 2.3608 | 25 | 0 |
| Buffer, expanding median | 21 | 0.1696 | 2.3603 | 23 | 0 |
| Buffer, expanding 75th | 6 | 0.0217 | 2.3331 | 5 | 0 |
| Buffer, expanding 90th | 0 | 0 | 2.3034 | 0 | 0 |
| Buffer, recent median | 16 | 0.1667 | 2.3558 | 20 | 0 |
| Buffer, recent 75th | 5 | 0.0472 | 2.3346 | 4 | 0 |
| Buffer, recent 90th | 2 | 0.0180 | 2.3118 | 2 | 0 |
| Perfect foresight | 0 | 0 | 2.3510 | 17 | 0 |

The expanding median buffer breached in 6 months of 2023, 12 of 2024, 2 of 2025 and 1 of 2026. Boosting breached in 5, 12, 2 and 1, almost the same months.

**The comparison set in advance: boosting against the rule closest to it in margin.** At every cap that rule is the expanding median buffer:

| Cap | Boosting: breaches, margin | Median buffer: breaches, margin | Paired breach difference | Paired margin difference (pp) |
| --- | --- | --- | ---: | ---: |
| 50th percentile | 21, 2.3201 | 22, 2.3212 | +0.022 ± 0.021 | +0.0011 ± 0.0017 |
| 75th percentile | 20, 2.3608 | 21, 2.3603 | +0.022 ± 0.021 | −0.0005 ± 0.0017 |
| 90th percentile | 18, 2.3859 | 18, 2.3838 | 0.000 ± 0.000 | −0.0020 ± 0.0008 |

The differences are buffer minus boosting, with Newey–West standard errors at lag 5 (lesson 8, section 6). The two policies differ by at most one breach and a few thousandths of a point of margin. At the 90th percentile they breach on exactly the same dates.

**Bancolombia** (its own margins, forecasts and errors, system caps, 75th percentile): boosting breached 17 times with a margin of 2.9374 pp. The expanding median buffer breached 17 times with 2.9339 pp. The paired breach difference is 0.000 ± 0.031 and the margin difference −0.0035 ± 0.0037 pp.

**The trade-off.** Ordered by margin at the 75th percentile, each policy gives breaches against margin:

- gross only 28 at 2.3658;
- carry-forward 24 at 2.3631;
- ridge 22 at 2.3615;
- boosting 20 at 2.3608;
- median buffer 21 at 2.3603;
- selected 23 at 2.3595;
- recent median 16 at 2.3558;
- recent 75th 5 at 2.3346;
- expanding 75th 6 at 2.3331;
- recent 90th 2 at 2.3118;
- expanding 90th 0 at 2.3034.

The larger buffers buy far fewer breaches at a real cost: the expanding 75th gives up 0.030 ± 0.007 pp against carry-forward and cuts the breach rate by 0.40 ± 0.12. Perfect foresight, at 0 breaches and 2.3510, shows how much of that cost comes from not knowing which dates need caution. A buffer is cautious on every date. The ideal is cautious only when it matters.

## 6. What this shows and what it cannot

- **Boosting's advantage is matched by a constant correction.** Over these 45 decisions, a rule anyone could have computed from carry-forward's own published errors matches boosting's breaches and margin to within one breach at every cap. It does so for the system and for Bancolombia. There is no evidence that boosting learned *when* to be cautious beyond being slightly higher on average.
- **It does not show that boosting learned nothing.** With 45 overlapping decisions in a single arrears cycle, the standard errors are around 0.02 on breach rates. They cannot separate a constant shift from a small amount of timing. The planned backward extension (Formato 88, in the handoff) would add decisions from a different cycle.
- **The recent window is the risky choice.** Its median was negative at first, below carry-forward, because arrears had fallen in 2020–2022. It became cautious only after 2024 errors were published. It did better here (16 breaches), but the rule would have hurt if the cycle had turned the other way.
- **Choices fixed in advance, and their limits.** The three quantiles and both windows were fixed before the run, and all six results are reported. The rule itself was written after lesson 8 showed a downward bias in 2022–2026. The buffer only uses errors public at each decision, so that knowledge cannot enter a plan. It may still have shaped the question.

**Limits.**

- All of lesson 8's limits apply: one cycle, a hypothetical book that performs like the system segment, no operating cost or capital, and revised data.
- Errors are pooled across segments, so the buffer does not distinguish a risky segment from a safe one. A per-segment buffer would no longer be a cap change and could reorder the segments.
- The quantile rule ignores the overlap of past errors, which share months like the scored decisions. It is a rule, not an estimated probability of breach.

Run `python3 scripts/allocation.py "$snapshot" > docs/allocations-2026-12-07.json` to regenerate the plans, buffers and scores offline (about five minutes).
