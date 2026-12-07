# Does a better forecast make a better allocation? Scoring plans on realized arrears

Lesson 7 solved the allocation with carry-forward arrears: each segment was assumed to be as risky at $d+3$ as it was in the newest published month, $d-3$. Lessons 3–6 built forecasts that predict the change. This lesson asks whether those forecasts lead to better decisions. At each calibrated month-end it solves the same allocation once per forecast and waits for the outcome. It then checks whether the plan broke its arrears cap and what margin it earned. The results are in [docs/allocations-matched-2026-12-07.json](../allocations-matched-2026-12-07.json). They use lesson 7's primary margins, which leave out overdrafts and business cards. The lesson was first published with all products. That run is kept in [docs/allocations-2026-12-07.json](../allocations-2026-12-07.json), and each section says what the product scope changed.

Prerequisites: the allocation and its vertex solution (lessons 1 and 7), the forecast target and its dating (lesson 2), and the models compared (lessons 3–6).

## 1. What changes and what stays fixed

For a decision at the end of month $d$, lesson 7 gives, for each segment $s$ (corporativo 19, empresarial 20, pymes 21):

- the margin $m_s$, in pp of the allocated balance per quarter: lending rate minus funding cost minus a quarter of the annual expected loss;
- the cap $c$ on the portfolio arrears ratio, in %: the 50th, 75th or 90th percentile of the pooled commercial arrears history public by $d$ (written $L$ in lesson 7).

A forecast model supplies $\hat r_s$, its prediction of the segment's arrears ratio at $d+3$, in %. The plan solves lesson 7's linear program

$$
\max_x \sum_s x_s m_s \quad\text{subject to}\quad \sum_s x_s = 1,\quad x_s\ge 0,\quad \sum_s x_s \hat r_s \le c .
$$

Only $\hat r$ differs between plans. The margins, the caps and the solver are identical. The primary margins use the size mapping, average CUIF funding and the performing loss basis (`by_size/average_cuif/performing`), with overdrafts and business cards left out of the lending rates (lesson 7, section 2).

**Which forecasts.** At each decision the dated forecasts of lesson 6 (`realtime.forecasts`) are refit on the revised panel with a three-month release lag. Their target is the arrears ratio six months after the origin $d-3$, that is, at $d+3$. The models are:

- carry-forward;
- direct ridge (lesson 3);
- boosting (lesson 4);
- gross only, the fixed variant of lesson 5 that forecasts gross balances and carries overdue balances forward;
- the dated component selector (`selected`, lesson 5).

A sixth plan, **perfect foresight**, uses the realized ratio as its forecast. No one could run it, but it bounds what any forecast can achieve.

**From bank forecasts to a segment forecast.** The models forecast each bank–segment pair $i$. The segment forecast weights them by gross balance at the origin, $G_{i,d-3}$:

$$
\hat r_s=\frac{\sum_{i\in P_s} G_{i,d-3}\,\hat r_i}{\sum_{i\in P_s} G_{i,d-3}} .
$$

Since $\hat r_i = 100\,\hat A_i/G_{i,d-3}$ for a forecast of overdue pesos $\hat A_i$ against an unchanged denominator, this is the segment ratio of forecast overdue pesos. It is the same exposure weighting used to score the forecasts in lessons 2–6. $P_s$ holds every pair in segment $s$ with a valid report at $d-3$, which is all that is known at the decision. The outcome is measured on $I_s\subseteq P_s$, the pairs that also report at $d+3$. (Before lesson 9 the forecast also used only $I_s$, which let a later report decide which banks were forecast. The change moved forecasts on 16 of 45 dates by at most 0.00045 pp and changed no breach.)

**Dates.** The calibration has 48 decisions, October 2022 to September 2026. The outcome at $d+3$ is published for 45 of them, through the decision of 30 June 2026, whose target month is September 2026. The plans for the last three are recorded (`pending_plans`) and wait for October–December 2026 data.

## 2. Scoring a plan

The hypothetical portfolio puts share $x_s$ in segment $s$. Its new book is assumed to fall behind like the scored system segment, an explicit assumption. The **realized arrears ratio** of the plan is

$$
R(x)=\sum_s x_s r_s,\qquad r_s=100\,\frac{\sum_{i\in I_s}A_{i,d+3}}{\sum_{i\in I_s}G_{i,d+3}},
$$

with $A$ the overdue balance and $G$ the gross balance in COP. Three scores follow:

| Score | Definition | Unit |
| --- | --- | --- |
| Breach | $\mathbb 1[R(x) > c + 10^{-9}]$ | 0 or 1 per decision |
| Breach size | $\max(R(x)-c,\,0)$ | pp of arrears |
| Modeled margin | $\sum_s x_s m_s$ | pp of the allocated balance per quarter |

The tolerance of $10^{-9}$ pp absorbs decimal rounding. Without it, a perfect-foresight plan that sits exactly on its cap could be scored as a breach. The paired comparison in section 6 also uses the signed **excess arrears**, $R(x)-c$, which is negative when the plan stays under its cap.

**Margin alone is not a fair score.** A plan that understates risk holds more of the high-margin, high-arrears segment. It earns margin the cap was meant to forbid. Carry-forward can therefore beat perfect foresight on margin, and does (section 5). Both scores must be read together.

**Which constraints bind.** The budget $\sum_s x_s=1$ always binds. Non-negativity binds for every segment left out of the plan. The arrears cap can bind or not:

- When the cap binds, the plan sits on the line between two segments, at $\sum_s x_s\hat r_s = c$ exactly.
- When it does not, the plan holds one segment whose forecast lies under the cap. At the 75th-percentile cap this happens on one date, 30 April 2023, for every model and perfect foresight: all empresarial was feasible, and pymes earned less than empresarial then. On the other 44 dates the cap binds for every model.
- With all products it was different. The cap did not bind on 9 dates, October 2022 to June 2023, because overdrafts made corporativo's margin the highest (3.27 against 2.97 and 3.11 pp in October 2022; 1.92 against 2.21 and 2.45 without them). Every model held all corporativo on those dates, whatever its forecast. The cap then bound on only 32–36 dates.

**Infeasible dates.** A plan is infeasible when even the safest segment's forecast exceeds the cap. That never happened. Corporativo forecasts stayed between 1.07% and 2.68% for the system and between 0.93% and 2.83% for Bancolombia, and the lowest cap was 3.85%.

## 3. Why a binding cap breaches about half the time

Suppose the cap binds, so $\sum_s x_s\hat r_s=c$. Write the forecast error $e_s=r_s-\hat r_s$. Then

$$
R(x)-c=\sum_s x_s(r_s-\hat r_s)=\sum_s x_s e_s .
$$

The plan breaches exactly when its share-weighted forecast error is positive. If the error of the plan is equally likely to be positive or negative, a binding plan breaches half the time, whatever the cap. A binding plan that does not breach had a forecast at or above the realized ratio, $\sum_s x_s\hat r_s = c \ge R(x)$: its portfolio was overpredicted. A lower breach rate requires one of two things: errors that are smaller and skewed upward, or a forecast that lies above the expected outcome, which costs margin. Perfect foresight has $e_s=0$, so it never breaches: by construction, not by evidence.

## 4. A worked decision: 31 October 2023

At the 75th-percentile cap, $c=4.911214\%$. The margins are $m_{19}=1.843938$, $m_{20}=2.057290$ and $m_{21}=2.070746$ pp. Pymes earns most, but only 0.013456 pp more than empresarial. With all products they were 2.589851, 3.094261 and 2.962401, and empresarial earned most.

| Segment | Carry-forward $\hat r$ | Boosting $\hat r$ | Realized $r$ (January 2024) |
| --- | ---: | ---: | ---: |
| 19 corporativo | 2.336118 | 2.399134 | 1.663123 |
| 20 empresarial | 4.789792 | 5.220952 | 5.240170 |
| 21 pymes | 8.588416 | 8.791630 | 9.347046 |

**Carry-forward.** Empresarial's forecast, 4.789792%, is under the cap, so all empresarial is feasible, earning 2.057290 pp. Pymes earns more, so the plan spends the remaining room under the cap on pymes and the cap binds on the empresarial–pymes line:

$$
x_{21}=\frac{4.911214-4.789792}{8.588416-4.789792}=0.031965,\qquad m=2.057290+0.031965(0.013456)=2.057720 .
$$

The realized ratio is $0.968035(5.240170)+0.031965(9.347046)=5.371445\%$, a breach of 0.460231 pp.

**Boosting.** Empresarial's and pymes' forecasts both exceed the cap, so the plan mixes one of them with corporativo. Moving from corporativo buys $(2.057290-1.843938)/(5.220952-2.399134)=0.0756$ pp of margin per point of arrears toward empresarial and $(2.070746-1.843938)/(8.791630-2.399134)=0.0355$ toward pymes. The best feasible line is corporativo–empresarial:

$$
x_{20}=\frac{4.911214-2.399134}{5.220952-2.399134}=0.890234,\qquad x_{19}=0.109766 .
$$

The margin is $1.843938+0.890234(0.213352)=2.033871$ pp, which is 0.023849 pp less than carry-forward. The realized ratio is $0.109766(1.663123)+0.890234(5.240170)=4.847533\%$, under the cap.

**Perfect foresight** solves the same line with the realized ratios (slopes 0.0596 toward empresarial and 0.0295 toward pymes): $x_{20}=(4.911214-1.663123)/(5.240170-1.663123)=0.908037$. The margin is 2.037670 pp, with realized arrears exactly at the cap. Boosting gave up 0.003799 pp more than perfect foresight would have, mostly because it overpredicted corporativo.

On COP 100 billion, carry-forward's extra margin over boosting was COP 24 million for the quarter. It came from holding COP 11 billion less corporativo than boosting, and COP 3.2 billion of pymes.

**Why the allocation changed.** With all products, carry-forward held all empresarial on this date. That was the highest-margin segment and its forecast was under the cap, so the cap did not bind. It earned 3.094261 pp and breached by 0.328956 pp. Without overdrafts and cards, pymes earns slightly more than empresarial. The plan now spends the 0.121422 pp of unused cap on pymes. That adds 0.000430 pp of modeled margin and $0.031965(9.347046-5.240170)=0.131275$ pp of realized arrears, so the breach grows to 0.460231 pp. Boosting's plan is the same under both margins, because its forecasts put empresarial above the cap and the corporativo–empresarial line binds either way. Its margin falls from 3.038894 to 2.033871 pp, a change of level only.

**Check.** Ridge forecast 2.351583, 4.785051 and 8.485012% for the three segments on the same date. (a) Solve and score its plan. (b) Holding ridge's corporativo and pymes forecasts fixed, what is the smallest empresarial forecast that would have avoided the breach?

**Solution.** (a) Ridge's empresarial forecast, 4.785051%, is under the cap, so ridge fills the cap toward pymes like carry-forward: $x_{21}=(4.911214-4.785051)/(8.485012-4.785051)=0.034098$. It earns 2.057749 pp, and its realized ratio $0.965902(5.240170)+0.034098(9.347046)=5.380208\%$ breaches by 0.468994 pp. Its correction to carry-forward, −0.005 pp on empresarial, went the wrong way. (b) While $\hat r_{20}\le c$, the plan holds empresarial and pymes, whose realized ratios both exceed $c$, so it breaches. Above the cap, the plan mixes corporativo with whichever segment buys more margin per point. Toward pymes that is $0.226808/(8.485012-2.351583)=0.0370$. Toward empresarial it is $0.213352/(\hat r_{20}-2.351583)$, which is larger while $\hat r_{20}<8.12\%$. On the corporativo–empresarial line, $x_{20}=(c-\hat r_{19})/(\hat r_{20}-\hat r_{19})$. The realized ratio $x_{19}r_{19}+x_{20}r_{20}$ stays at or under $c$ when $x_{20}\le(c-r_{19})/(r_{20}-r_{19})=0.908037$. Solving $(4.911214-2.351583)/(\hat r_{20}-2.351583)\le 0.908037$ gives $\hat r_{20}\ge 2.351583+2.559631/0.908037=5.170445\%$, inside that range. This is below the realized 5.240170%, because the overpredicted corporativo already pushes the plan toward safety. Errors in the safe segment matter as much as errors in the risky one. The answer is the same as with all-products margins: once the cap binds on the corporativo–empresarial line, only forecasts set the shares.

## 5. Results over 45 decisions

System-wide segments, primary margins, cap at the 75th percentile. *Frozen* counts breaches when segment ratios use origin denominators (section 7). *Frozen only* counts plans that pass with realized growth but breach with frozen denominators.

| Model | Breaches | Mean breach (pp) | Mean margin (pp/quarter) | Cap binds | Frozen breaches | Frozen only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Carry-forward | 29 | 0.2947 | 1.6523 | 44 | 35 | 6 |
| Ridge | 26 | 0.2824 | 1.6503 | 44 | 32 | 7 |
| Boosting | 25 | 0.2860 | 1.6496 | 44 | 31 | 6 |
| Gross only | 35 | 0.3388 | 1.6555 | 44 | 35 | 2 |
| Selected | 28 | 0.2804 | 1.6505 | 44 | 31 | 6 |
| Perfect foresight | 0 | 0 | 1.6442 | 44 | 20 | 20 |

The mean breach averages over all 45 dates, counting zero when there is no breach. No date was infeasible for any model or cap.

Breaches at the other caps (frozen breaches in parentheses):

| Cap | Carry-forward | Ridge | Boosting | Gross only | Selected | Perfect foresight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 50th percentile | 31 (37) | 29 (30) | 29 (32) | 36 (39) | 29 (35) | 0 (22) |
| 90th percentile | 29 (32) | 25 (29) | 26 (31) | 30 (33) | 27 (31) | 0 (17) |

Breaches cluster in time. At the 75th percentile, carry-forward breached in 2 months of 2022, 11 of 2023, 10 of 2024, 2 of 2025 and 4 of 2026. Boosting breached in 2, 10, 10, 2 and 1.

**What the product scope changed.** With all products, breaches at the 75th-percentile cap were 24, 22, 20, 28 and 23 for the five models, with mean margins of 2.3595–2.3658 pp. Without overdrafts and cards, margins fall by about 0.71 pp for every model, a change of level. Breaches rise by 4–7 per model. Two things changed the plans. Pymes earns more than empresarial on most dates, so the plans hold pymes on 29–32 of 45 dates instead of 8–9. And corporativo no longer has the highest margin in 2022–2023, so the cap binds on 44 dates instead of 32–36. By section 3, a binding plan breaches whenever its share-weighted forecast error is positive, so more binding dates mean more breaches. The models' ranking is the same under both scopes: gross only breaches most, carry-forward next, and the learned models least.

**Why every model breaches so often.** Section 3 predicts about half the binding dates. It is more because every model underpredicted the risky segments while arrears were rising. At the 75th-percentile cap, the mean of $\hat r_s - r_s$ over the 45 dates was:

| Model | Corporativo | Empresarial | Pymes | Plan $\sum x_s(\hat r_s-r_s)$ |
| --- | ---: | ---: | ---: | ---: |
| Carry-forward | −0.104 | −0.273 | −0.174 | −0.261 |
| Ridge | −0.022 | −0.277 | −0.164 | −0.231 |
| Boosting | 0.000 | −0.290 | −0.158 | −0.226 |
| Gross only | −0.159 | −0.338 | −0.246 | −0.325 |
| Selected | −0.011 | −0.283 | −0.192 | −0.233 |

The segment columns do not depend on margins. The plan column does, through the shares: with all products it was −0.243, −0.219, −0.211, −0.300 and −0.213.

The learned models do not overpredict. They underpredict the plan's arrears by less than carry-forward, chiefly by predicting higher corporativo arrears, which section 4's check shows also restrains the plan. Gross only predicts growth in gross balances, which lowers its ratios further and makes it the least safe. This is consistent with lesson 6, where ridge, boosting and the selector had a smaller exposure shortfall than carry-forward and gross only a larger one, even though gross only had the lowest squared error and the other three a higher one than carry-forward.

## 6. Paired comparison with overlapping windows

For each model and cap, take the date-by-date difference from carry-forward, $D_t=y^{\text{model}}_t-y^{\text{carry}}_t$, for margin, breach and excess arrears. Pairing removes what both plans share on a date, such as the margins and the cap.

**Why the dates are not independent.** The forecast at decision $d$ uses data to $d-3$ and targets $d+3$: six monthly steps. The forecast at $d+1$ covers $d-2$ to $d+4$. The two windows share five months of shocks, so errors, and the scores built from them, are correlated across nearby dates. For an optimal $h$-step forecast the error is a combination of the $h$ innovations after the origin, so errors $k\ge h$ steps apart share none: the errors form a moving average of order $h-1$ ([Hansen and Hodrick 1980](https://doi.org/10.1086/260910), [Diebold and Mariano 1995](https://doi.org/10.1080/07350015.1995.10524599), section 2). Here $h=6$, so the code uses autocovariances to lag $q=5$ (`NEWEY_WEST_LAG = LAG + AHEAD - 1`). The models here are not optimal, so dependence can reach further. Lag 5 is the minimum the overlap requires.

**The variance of a mean of correlated terms.** For a stationary series with autocovariance $\gamma_k=\operatorname{Cov}(D_t,D_{t-k})$,

$$
\operatorname{Var}(\bar D)=\frac1{n^2}\sum_{t=1}^n\sum_{u=1}^n\gamma_{|t-u|}=\frac1n\Big[\gamma_0+2\sum_{k=1}^{n-1}\Big(1-\frac kn\Big)\gamma_k\Big],
$$

since the lag $k$ occurs $n-k$ times in the double sum. Positive autocorrelation inflates the variance over the independent value $\gamma_0/n$. The Newey–West estimator keeps lags up to $q$ with Bartlett weights:

$$
\hat V=\frac1n\Big[\hat\gamma_0+2\sum_{k=1}^{q}\Big(1-\frac k{q+1}\Big)\hat\gamma_k\Big],\qquad \hat\gamma_k=\frac1n\sum_{t=k+1}^n(D_t-\bar D)(D_{t-k}-\bar D),
$$

and the standard error is $\sqrt{\hat V}$ (`newey_west` in [scripts/allocation.py](../../scripts/allocation.py)). Example: $D=(1,3,2,4)$ with $q=1$. The mean is 2.5 and the deviations are $(-1.5,0.5,-0.5,1.5)$. Then $\hat\gamma_0=5/4$ and $\hat\gamma_1=(-0.75-0.25-0.75)/4=-0.4375$, so $\hat V=(1.25-0.4375)/4=13/64$ and the standard error is 0.4507.

**Hypotheses, and where they fail here.**

- [Newey and West (1987)](https://doi.org/10.2307/1913610), Theorem 1, shows that Bartlett weights make $\hat V$ non-negative for every sample. Equal weights, as in Hansen–Hodrick, can give a negative variance. This part holds unconditionally.
- Their consistency result, Theorem 2, needs mixing and moment conditions and a lag that grows with $n$. Here $q$ is fixed at 5 because of the overlap, and $n=45$. If the differences really are a moving average of order 5, the Bartlett weights $5/6,\dots,1/6$ shrink the true autocovariances. With positive autocorrelation the standard error is then too small.
- The breach difference takes only the values −1, 0 and 1, and arrears rose through 2023–2024, so stationarity is doubtful.
- There are five models, three caps and three scores, and nothing here corrects for multiple comparisons.

Treat a ratio $|\bar D|/\text{SE}$ near 2 as suggestive, not as a test at 5%.

**Results at the 75th-percentile cap** (mean difference from carry-forward ± Newey–West SE; negative breach and excess are safer):

| Model | Margin (pp/quarter) | Breach rate | Excess arrears (pp) |
| --- | ---: | ---: | ---: |
| Ridge | −0.0020 ± 0.0009 | −0.067 ± 0.057 | −0.030 ± 0.013 |
| Boosting | −0.0026 ± 0.0010 | −0.089 ± 0.060 | −0.035 ± 0.019 |
| Gross only | +0.0033 ± 0.0006 | +0.133 ± 0.046 | +0.063 ± 0.008 |
| Selected | −0.0018 ± 0.0013 | −0.022 ± 0.037 | −0.030 ± 0.026 |
| Perfect foresight | −0.0080 ± 0.0054 | −0.644 ± 0.117 | −0.237 ± 0.122 |

At the 50th percentile the breach differences are −0.044 ± 0.028 (ridge), −0.044 ± 0.027 (boosting) and −0.044 ± 0.057 (selected). At the 90th they are −0.089 ± 0.073, −0.067 ± 0.057 and −0.044 ± 0.027.

**Reading.** In the paired comparison, the three learned models move margin, breach rate and excess arrears in the safe direction at every cap. Outside these columns there is one exception: at the 90th percentile, the selector's mean breach size (0.2979 against 0.2921 pp) is slightly worse than carry-forward's. The models give up 0.0004–0.0037 pp of margin per quarter (COP 0.4–3.7 million on COP 100 billion) and cut breaches by 2–9 decisions per hundred. At the 50th and 75th percentiles, the margin cost and the drop in excess arrears are 1.2–3.4 standard errors from zero; at the 90th, 0.4–1.9. No breach reduction reaches two standard errors. Gross only is worse than carry-forward on every safety score at every cap. Perfect foresight shows the available room: it removes all 29 breaches for 0.008 pp of margin, and no model comes close.

With all products the picture was the same in direction. Boosting's breach reduction at the 75th percentile was then −0.089 ± 0.043, the only one near two standard errors.

## 7. The frozen-denominator sensitivity

The realized ratio divides overdue balances at $d+3$ by gross balances at $d+3$. If a segment grew, new loans enlarge the denominator before they have had time to fall behind. Growth dilutes the ratio. The sensitivity divides by the gross balance at the origin instead:

$$
r_s^{\text{frozen}}=100\,\frac{\sum_{i\in I_s}A_{i,d+3}}{\sum_{i\in I_s}G_{i,d-3}},\qquad
r_s^{\text{frozen}}-r_s=r_s\Big(\frac{\sum_i G_{i,d+3}}{\sum_i G_{i,d-3}}-1\Big).
$$

The frozen ratio exceeds the realized one exactly when the segment grew. A plan is flagged *frozen only* when $R(x)\le c<R^{\text{frozen}}(x)$: it passed only because the book grew. For the perfect-foresight plan, the plan-level frozen ratio exceeded the realized one on 20 of 45 dates, and the mean difference over all 45 was −0.009 pp. With all products, when the plans held little pymes, it was 26 dates and +0.041 pp. The segments grew at different rates, so the plan's mix decides how much growth dilutes its ratio.

**What it shows.** Perfect foresight is flagged on 20 dates at the 75th percentile, since it sits on its cap and any growth pushes the frozen ratio over. The learned models have about as many frozen-only flags as carry-forward (6–7 against 6). Counting breaches with frozen denominators, they still lead: 31–32 against 35 at the 75th percentile and 29–31 against 32 at the 90th. With all products the learned models had added frozen-only flags (5–6 against 3), and ridge tied carry-forward with frozen denominators. Their advantage then depended partly on growth; under the primary margins it does not.

**What it cannot show.**

- It is not the arrears of the original loans. $A_{i,d+3}$ includes new loans that fell behind. Loans repaid, written off or sold between $d-3$ and $d+3$ have left both balances. Following a cohort would need loan-level data, which the SFC does not publish.
- When a segment shrank, the frozen ratio is lower than the realized one, so it is not a stress test. The 31 October 2023 decision is an example: boosting's plan had a frozen ratio of 4.661% against 4.848% realized.
- It does not tell whether the hypothetical bank would grow like the system.

## 8. One named bank: Bancolombia

The same comparison for Bancolombia (SFC code 7) uses:

- its own margins, from its lending rates, its CUIF funding cost (`funding_rate(..., bank="7")`) and its performing expected loss (`expected_loss_rate(..., bank="7")`);
- its own bank–segment forecasts and realized ratios;
- the system caps, since a bank's risk appetite is not public.

Its margins are higher than the system's (2.12 against 1.65 pp per quarter for carry-forward at the 75th percentile). The cap binds on 41 dates.

| Model | Breaches | Mean breach (pp) | Mean margin (pp/quarter) | Frozen breaches | Paired breach difference | Paired margin difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Carry-forward | 25 | 0.4712 | 2.1190 | 26 | | |
| Ridge | 22 | 0.4331 | 2.1123 | 23 | −0.067 ± 0.044 | −0.0067 ± 0.0046 |
| Boosting | 22 | 0.4346 | 2.1132 | 23 | −0.067 ± 0.053 | −0.0058 ± 0.0029 |
| Gross only | 29 | 0.5087 | 2.1230 | 28 | +0.089 ± 0.047 | +0.0040 ± 0.0010 |
| Selected | 25 | 0.4404 | 2.1155 | 23 | +0.000 ± 0.053 | −0.0035 ± 0.0026 |
| Perfect foresight | 0 | 0 | 2.1069 | 20 | −0.556 ± 0.117 | −0.0121 ± 0.0154 |

The pattern mostly repeats for one bank. Ridge and boosting breach less, earn slightly less and stay well short of perfect foresight. The selector ties carry-forward on breaches but has smaller and fewer frozen breaches. With all products Bancolombia's margins were 2.91–2.95 pp, its cap bound on 30 dates, and breaches were 21, 18, 17, 23, 17 and 0. Removing overdrafts and cards lowered its margins by about 0.82 pp and added 4–8 breaches. Bancolombia's realized ratios come from one bank's books rather than the system's, so its scores are noisier.

## 9. What the evidence supports

- **Margin.** No forecast improved modeled margin over carry-forward, except gross only, which earned more by breaching more. The only way to earn more than perfect foresight is to break the cap.
- **Breaches.** Ridge, boosting and the selector reduced breaches and excess arrears at every cap for the system. For Bancolombia, ridge and boosting did, and the selector tied carry-forward on breaches. Each effect is small, under two standard errors.
- **Product scope.** Leaving overdrafts and cards out of the lending rates lowers every margin by about 0.7 pp per quarter, moves the plans toward pymes and adds 4–7 breaches per model. It does not change the models' ranking. The all-products results are a sensitivity, kept reproducible.
- **Mechanism.** The models are less biased downward than carry-forward in a period of rising arrears. That is a property of 2022–2026, not a guarantee. If arrears fall, a model that predicts increases would give up margin without avoiding breaches.
- **A cheaper rival.** Carry-forward plus a buffer set from its own past errors, public at the decision, also lowers the downward bias. [Lesson 9](09-buffered-benchmark.md) tests it: a buffer at the median of those errors matches boosting's breaches and margin.

**Limits.**

- 45 overlapping decisions in a single arrears cycle.
- Each segment of the hypothetical book is assumed to perform like the scored system segment.
- Margins exclude operating cost and capital.
- Caps are system percentiles, also for Bancolombia.
- Forecasts use the revised panel; lesson 6 showed that first-release values make every model somewhat worse.
- The plan is rebalanced each month without transaction costs.

Run `python3 scripts/allocation.py "$snapshot" > docs/allocations-matched-2026-12-07.json` to regenerate the report offline (about five minutes; it refits the dated forecasts at every decision). Add `--calibration docs/calibration-2026-12-05.json` to regenerate the all-products report, `docs/allocations-2026-12-07.json`, byte for byte.
