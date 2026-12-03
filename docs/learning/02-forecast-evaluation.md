# Scoring a forecast you could actually have made

**Question.** On 2025-06-30 a committee allocates a commercial portfolio for the next quarter. Which arrears ratio should a model predict, which data could it use, and how would we know whether it beats doing nothing clever? This lesson fixes the target and the evaluation design, then scores the simplest forecast: carry the newest published ratio forward. Read [lesson 1](01-balances-to-decisions.md) first. It defines the ratio $r=A/G$, the publication lag and the two scoring weights.

## 1. Choose the horizon from the decision

Let $d$ be a month-end decision date and $L$ the publication lag in months. Data for month-end $s$ are assumed public at the end of month $s+L$, so the newest public report at $d$ is $s^*=d-L$. The project assumes $L=3$, based on the release evidence in [the data notes](../data.md#release-dates-and-the-availability-assumption).

The optimizer in lesson 1 allocates for the three months after the decision. Its margins cover that quarter, so its risk cap should constrain the arrears ratio at the end of the quarter, $d+3$. That gives two targets:

| Target | Month-end predicted | Label distance from $s^*$ in report months | Role |
| --- | --- | ---: | --- |
| `forecast_3m` | $d+3$ | $L+3$ | **Primary.** Feeds the risk constraint. |
| `nowcast` | $d$ | $L$ | Diagnostic. Today's ratio, before it is published. |

**Decision record.** The project scores both and treats the three-months-ahead forecast as primary. Only it measures what the allocation is exposed to. The nowcast is a check: a model that cannot beat carry-forward on today's ratio is unlikely to beat it three months later.

**Worked dates.** For $d$ = 2025-06-30 and $L=3$:

| Item | Month-end | Assumed public on | Days after $d$ |
| --- | --- | --- | ---: |
| Newest report $s^*$ | 2025-03-31 | 2025-06-30 | 0 |
| Nowcast target | 2025-06-30 | 2025-09-30 | 92 |
| Forecast target | 2025-09-30 | 2025-12-31 | 184 |

The forecast target lies 92 days after $d$ and is known only 184 days after it. A label distance of six report months corresponds to three calendar months of real foresight.

## 2. Evaluate on dates, not on shuffled rows

A random train/test split would let a model learn from a label published after the date it is asked to predict. That leaks the future. The project instead uses an **expanding calendar split** at each decision date $d$:

- **Training pairs** are origins $t$ whose label is public by $d$: $t+h+L\le d$, where $h$ is the label distance. The function `usable_for_training` in [modeling_table.py](../../scripts/modeling_table.py) enforces this. All earlier pairs are kept, so the training window grows.
- **Prediction rows** are the valid reports of month $s^*=d-L$, the newest public month.
- **Scoring** waits until the target is known. A pair is scored only if the bank reported a valid balance at the target month.

`split` in [baseline.py](../../scripts/baseline.py) returns the two sets. A test checks that no training label is public after $d$, and that moving $d$ forward by one month admits exactly one more origin month.

**Evaluation dates.** Every month-end from 2017-12-31 to 2026-06-30: 103 dates, the same for both targets and all lags. The start leaves at least two years of public labels for the learned models to come. With $L=3$ and $h=6$, the first date can train on origins January 2015 to March 2017. The end is the last date whose $d+3$ target is in the September 2026 snapshot.

**Carry-forward** predicts $\hat r_{i,s^*+h}=r_{i,s^*}$ for every bank–segment $i$ reported at $s^*$. It ignores the training set, but it is scored on the same dates and pairs as every later model, so the comparison is fair.

**Limits.** The values come from the December 2026 vintage. Release dates are respected but original values are not (see the bank 23 revision), so this is a pseudo-real-time evaluation. A bank that stops reporting drops out of the scored pairs. A model is not penalized for failing to predict a series that disappears.

## 3. Four ways to score the same errors

Write the error as prediction minus outcome, in percentage points: $e_i=100(\hat r_i-r_i)$. A negative error is **underprediction**: arrears ended higher than predicted, which is the costly direction for a risk cap. At each date let $w_i=G_i/\sum_j G_j$ be the share of gross balance at the origin among the scored pairs.

| Score | Formula at one date | What it answers |
| --- | --- | --- |
| Equal-pair RMSE | $\sqrt{\operatorname{mean}_i e_i^2}$, pooled over dates | How wrong is a typical bank–segment? |
| Exposure RMSE | $\sqrt{\operatorname{mean}_d \sum_i w_i e_i^2}$ | How wrong is a typical peso? |
| Portfolio error | $\sum_i w_i e_i$; its RMSE and mean over dates | How wrong is the system ratio? Opposite errors cancel. |
| Underprediction | share with $e_i<0$; $\sum_i w_i\max(-e_i,0)$ | How often, and by how much, arrears were missed on the high side |

The portfolio error is the error of a system ratio with the mix held at the origin. By the proposition in lesson 1, a system ratio is the balance-weighted mean of the segment ratios, so the error of the weighted mean is the weighted mean of the errors. The realized system ratio at the target uses the target's balances as weights. The gap between the two is the composition effect from lesson 1, and it is not a forecast error of the segment ratios.

## 4. Split each change into numerator and denominator

Carry-forward's error is minus the change in the ratio: $e=-(r_1-r_0)$. Lesson 1 showed that a ratio can fall because overdue pesos fall or because gross balances grow. To attribute the change, move $A$ and $G$ one at a time. There are two orders, and they assign different shares. The **Shapley split** averages them.

**Proposition.** For $G_0,G_1>0$, define

$$
N=\frac{A_1-A_0}{2}\left(\frac1{G_0}+\frac1{G_1}\right),\qquad
D=\frac{A_0+A_1}{2}\left(\frac1{G_1}-\frac1{G_0}\right).
$$

Then $N+D=A_1/G_1-A_0/G_0$ exactly.

**Proof.** Changing $A$ first and then $G$ gives the steps $(A_1-A_0)/G_0$ and $A_1(1/G_1-1/G_0)$. Changing $G$ first gives $A_0(1/G_1-1/G_0)$ and $(A_1-A_0)/G_1$. Each order's two steps sum to $A_1/G_1-A_0/G_0$ by telescoping. $N$ is the average of the two numerator steps and $D$ the average of the two denominator steps. So $N+D$ is the average of two equal totals. ∎

If $A$ stays fixed, $N=0$ and all of the change is denominator. If $G$ stays fixed, $D=0$. With $e=-(N+D)$, each squared error splits exactly into $N^2+D^2+2ND$. Weighting by $w_i$ and averaging over dates gives the three attribution columns in the results. The interaction term is negative when overdue and gross balances move in the same direction.

## 5. Check one error by hand

Bancolombia, pymes, $d$ = 2025-06-30, $L=3$. Balances in COP billions from the [modeling table](../data.md#dated-modeling-table):

| Month-end | Role | Gross $G$ | Outside current $A$ | Ratio |
| --- | --- | ---: | ---: | ---: |
| 2025-03-31 | Newest report, the prediction | 10,838.937 | 867.264 | 8.00137% |
| 2025-09-30 | Forecast target | 10,746.047 | 746.254 | 6.94445% |

The error is $8.00137-6.94445=+1.05692$ percentage points, an overprediction. Then:

$$
N=\frac{-121.010}{2}\left(\frac1{10{,}838.937}+\frac1{10{,}746.047}\right)\times100=-1.12126\text{ pp},\qquad
D=\frac{1{,}613.518}{2}\left(\frac1{10{,}746.047}-\frac1{10{,}838.937}\right)\times100=+0.06434\text{ pp}.
$$

Their sum is $-1.05692$, minus the error. The ratio fell because overdue pesos fell. Gross balance also fell slightly, which on its own would have raised the ratio by 0.064 points.

## 6. Results

Source: [baseline-carry-forward-2026-12-03.json](../baseline-carry-forward-2026-12-03.json), regenerated by the tests from the committed snapshot. Lag 3, all segments:

| Target | Panel | Pairs | RMSE, equal (pp) | RMSE, exposure (pp) | Portfolio RMSE (pp) | Portfolio mean error (pp) | Underpredicted | Shortfall, exposure (pp) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Forecast, d + 3 | Full | 7,085 | 5.29 | 1.33 | 0.44 | +0.015 | 43.4% | 0.39 |
| Forecast, d + 3 | Balanced | 5,562 | 2.78 | 1.30 | 0.44 | +0.019 | 45.2% | 0.38 |
| Nowcast, d | Full | 7,103 | 3.88 | 0.98 | 0.32 | +0.007 | 43.8% | 0.28 |
| Nowcast, d | Balanced | 5,562 | 2.45 | 0.97 | 0.32 | +0.009 | 46.2% | 0.27 |

- **Small books dominate the equal-pair score.** The largest errors are 100 points: corporativo books of about COP 0.1 billion that went from no arrears to entirely overdue. The balanced panel removes most of them and halves the equal-pair RMSE. The exposure RMSE barely moves, because those banks hold about 1.3% of the gross balance.
- **Ties.** Many small books report zero arrears at both dates, so the error is exactly zero: 915 of the 7,085 forecast pairs. That is why underprediction and overprediction together fall short of 100%.
- **Bias is small but informative.** The mean portfolio error is slightly positive, so arrears ratios fell a little on average over the period.

Lag sensitivity, full panel:

| Target | Lag | Label distance (report months) | RMSE, exposure (pp) | Portfolio RMSE (pp) |
| --- | ---: | ---: | ---: | ---: |
| Forecast, d + 3 | 2 | 5 | 1.23 | 0.41 |
| Forecast, d + 3 | 3 | 6 | 1.33 | 0.44 |
| Forecast, d + 3 | 4 | 7 | 1.43 | 0.49 |
| Nowcast, d | 2 | 2 | 0.83 | 0.28 |
| Nowcast, d | 3 | 3 | 0.98 | 0.32 |
| Nowcast, d | 4 | 4 | 1.12 | 0.37 |

Each month of publication lag adds 0.10 to 0.15 points of exposure RMSE. Faster data is worth something even to a model that does nothing but wait.

Attribution for the primary target, lag 3:

| Panel | Exposure MSE (pp²) | From numerator | From denominator | Interaction | Mean numerator change (pp) | Mean denominator change (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 1.765 | 1.638 | 0.314 | -0.186 | +0.049 | -0.064 |
| Balanced | 1.686 | 1.567 | 0.229 | -0.110 | +0.048 | -0.067 |

Most of the squared error comes from changes in overdue pesos. The average move, however, is a tug of war. Overdue pesos pushed the ratio up by 0.049 points over six report months, and balance growth pulled it down by 0.064. A learned model that only extrapolates growth could reduce the bias while missing most of the error.

By segment, primary target, lag 3, full panel:

| Segment | Pairs | RMSE, exposure (pp) | Portfolio RMSE (pp) | Underpredicted | Shortfall, exposure (pp) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Corporativo | 2,248 | 1.15 | 0.53 | 40.9% | 0.31 |
| Empresarial | 2,324 | 1.73 | 0.68 | 42.9% | 0.60 |
| Pymes | 2,513 | 1.57 | 0.61 | 46.0% | 0.49 |

A learned model must beat these numbers on the same 103 dates and the same pairs. Report the exposure RMSE and the exposure shortfall first, because they matter for the risk cap.

## Check your understanding

1. Use the table in section 5 and the June 2025 ratio of 7.66209%. What is carry-forward's nowcast error?
2. With $L=4$ and $d$ = 2025-06-30, which report is newest, and what are the two label distances in report months?
3. Two pairs at one date have errors $+1$ and $-1$ points and gross weights 3:1. Compute the equal-pair RMSE, the exposure RMSE and the portfolio error.
4. Why can the portfolio RMSE be much smaller than the exposure RMSE?

**Solutions.** (1) $8.00137-7.66209=+0.33928$ points, an overprediction a third the size of the forecast error. (2) February 2025 is newest. The nowcast label is 4 report months away and the forecast label 7. (3) Both RMSEs are 1, since every squared error is 1. The portfolio error is $0.75(1)+0.25(-1)=0.5$ points. (4) The portfolio error averages signed errors, so overpredictions for some banks offset underpredictions for others. The exposure RMSE averages squared errors, which never cancel. The same computation is checked in [the baseline tests](../../tests/test_baseline.py).
