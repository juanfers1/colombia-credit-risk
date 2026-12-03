# From an outstanding balance to a portfolio decision

**Question.** If an equal number of bank segments report 2% and 8% in arrears, is the portfolio rate 5%? The answer depends on what we sample. Follow one peso through the calculation, then change the question from measurement to prediction to a decision.

## 1. Measure an outstanding portfolio

An outstanding balance is an amount still owed at a point in time. It is a stock, measured in currency on a reporting date. An amount disbursed during a month is a flow. A peso disbursed in January can still appear in the outstanding balances for February and March. Adding those two month-end balances would count that exposure on two dates.

Let $i=(b,s)$ denote one reporting bank and one commercial segment at month-end $t$. Assume the selected rows partition the portfolio, use the same currency and follow the same accounting scope.

| Symbol | Meaning here | Unit or domain | Project counterpart |
| --- | --- | --- | --- |
| $G_{i,t}$ | Gross outstanding balance | COP, positive for a defined ratio | SFC field `_1_saldo_de_la_cartera_a` |
| $C_{i,t}$ | Balance classified as current (*vigente*) | COP, between zero and gross | SFC field `_2_vigente` |
| $A_{i,t}=G_{i,t}-C_{i,t}$ | Residual outside the current balance | COP | Candidate overdue numerator pending reconciliation |
| $r_{i,t}=A_{i,t}/G_{i,t}$ | Fraction of gross balance outside the current category | Dimensionless, in $[0,1]$ | Candidate forecast target at a particular date |

Banco de la República defines its *indicador de calidad por mora* in its September 2017 report using overdue balances divided by gross balances. The report also defines a separate measure based on counts of operations. Labelling our residual as the published indicator requires checking the applicable arrears threshold, coverage, and accounting treatment for the precise series and date. Historical revisions and missing reports matter. For a zero gross balance, the fraction is undefined. [Banco de la República, p. 2](https://www.banrep.gov.co/sites/default/files/publicaciones/archivos/informe-especial-de-riesgo-de-credito-sep-2017.pdf) · [SFC data dictionary](https://www.datos.gov.co/d/rvii-eis8)

**Proposition.** For disjoint groups with positive balances at the same date, the share of outstanding pesos outside the current category is a gross-balance-weighted mean of their shares.

**Proof.** Suppress $t$ for readability. The total residual is the sum of the disjoint residual balances. Each satisfies $A_i=G_i r_i$. Dividing their sum by the total gross balance gives

$$
R=\frac{\sum_i A_i}{\sum_j G_j}
 =\sum_i \underbrace{\frac{G_i}{\sum_j G_j}}_{w_i} r_i.
$$

The weights are nonnegative and sum to one. Hence $R$ lies between the smallest and largest group share. Sampling one peso uniformly from the total gives group $i$ probability $w_i$. This explains why the weights enter.

**Compute it.** Group A has COP 80 billion outstanding and COP 1.6 billion overdue. Group B has COP 20 billion outstanding and COP 1.6 billion overdue. The rates are 2% and 8%. The totals give COP 3.2 billion overdue out of COP 100 billion, or **3.2%**. The arithmetic mean of 5% answers a different sampling question in which each group receives equal weight. These synthetic balances reveal neither how many borrowers are overdue nor how much will ultimately be recovered.

### Exercise — can a ratio improve while every overdue peso stays on the books?

For Bancolombia's public SME row on 2025-12-31, gross exposure was COP 11,021,823,465,525.80 and the balance outside current was COP 711,549,166,205.90. Suppose new current lending raises gross exposure by 10% with the overdue balance fixed. Predict the sign of the change before doing the arithmetic.

**Solution.** The new share is $A/(1.1G)=r/1.1$. It falls from 6.4558% to 5.8689%, a fall of 0.5869 percentage points, or 9.09% relative to its starting value. Each overdue peso can remain overdue throughout. Removing a fully overdue balance $W$ through a write-off also lowers the ratio when $0<W\le A<G$: cross-multiplying gives $(A-W)G<A(G-W)$ exactly when $G>A$. A pair of month-end stocks alone cannot tell us how much came from repayments, write-offs, reclassifications, or new lending.

**Diagnostic.** For two strictly positive balances at both dates, taking logs of $r=A/G$ and subtracting gives $\Delta\log r=\Delta\log A-\Delta\log G$. This arithmetic attribution describes what grew faster. It cannot identify the borrower-level cause. At zero arrears the logs are undefined. Report the two balance levels and the percentage-point change directly in those cases.

**A real split.** Bancolombia, pymes, January to February 2025, using the [audited snapshot](../data.md). All balances below are in COP billions.

| Month-end | Gross | Outside current | Share |
| --- | ---: | ---: | ---: |
| January 31 | 10,653.448 | 873.533 | 8.19953% |
| February 28 | 10,936.132 | 883.551 | 8.07919% |

Overdue exposure rose by about COP 10.018 billion while its share fell by 0.12034 percentage points. Using unrounded inputs, 100 times the log growth in the numerator is 1.14032 and in the denominator is 2.61886. The difference, −1.47854, is 100 times the log change in the ratio. The stock data establish the sign reversal. Explaining which loans caused it requires additional data.

**Cohort check.** $A_t/G_{t-12}$ scales all arrears today by the size of the book one year ago. New loans originated during the year can enter its numerator, while older loans may have been repaid or written off. A true vintage statistic needs a fixed origination cohort and its own overdue balance at a specified age. State whether the denominator is original disbursements or surviving exposure. Those choices answer different questions.

## 2. Specify the forecasting problem

For reporting month $t$, let $d$ be the decision date and $\mathcal F_d$ the information available by that date, including only releases already published. Write the three-calendar-month target as $Y_{i,t}=r_{i,t+3}$. Carry-forward uses the most recently published ratio for $i$ as its prediction. If the June figures are available on July 20, an analyst on July 20 can use them to predict the September month-end ratio. The training labels used on July 20 must themselves have been released by July 20. A table keyed only by month-end cannot establish this property.

**Date every row, then every label.** Let $L$ be the publication lag in months: the figures for month-end $s$ become public at the end of month $s+L$. At a month-end decision date $d$, the newest usable report is $s^*=d-L$. A training pair $(t,t+3)$ may be used only once its label is public, $t+3+L\le d$, which is $t\le s^*-3$. The target predicted from the newest report is $s^*+3=d-L+3$. The project's conservative assumption is $L=3$, supported by the release evidence in [the data notes](../data.md#dated-modeling-table). Under it the target is the month-end $d$ itself. A three-report-month model therefore *nowcasts* the month that is ending, whose figure is published three months later. Predicting three months beyond $d$ would require a target six report-months after $s^*$. The July 20 illustration above assumes a much shorter lag than the archived releases show.

**A dated row.** Bancolombia, pymes, January 2025, from the [modeling table](../data.md#dated-modeling-table). The share outside current is 8.1995% and its label, April 2025, is 7.8121%. The three-month-and-older share moves from 6.6246% to 6.2573%. With $L=3$, the January row is assumed public on 2025-04-30 and its label on 2025-07-31. An analyst on 2025-06-30 can use January as a lagged feature, since the newest report is March. The January-to-April pair cannot yet train a model. The newest usable training origin is December 2024, whose March 2025 label is assumed public on 2025-06-30. The values themselves come from the December 2026 vintage. An analyst in 2025 may have seen different inputs, as bank 23's revision shows, so a backtest on this table respects release dates but not original values.

**Why choose a loss first?** Suppose we score a prediction $a$ by squared error and each bank–segment observation receives equal weight. Given $\mathcal F_d$, let $\mu=\mathbb E[Y\mid\mathcal F_d]$. Expanding the square gives

$$
\mathbb E[(Y-a)^2\mid\mathcal F_d]
=\mathbb E[(Y-\mu)^2\mid\mathcal F_d]+(\mu-a)^2.
$$

For a prediction known at $d$, the cross term vanishes because the conditional mean of $Y-\mu$ is zero. The first term is independent of $a$, so $a=\mu$ minimizes this conditional loss. The target is bounded, so its second moment exists. This proves what squared error rewards. Whether an estimated model improves on carry-forward is an empirical question requiring held-out dates. A lower squared error also need not improve a policy decision whose cost depends on which constraint binds.

**Two forecasting scores.** For errors $e_i$ at a common evaluation date, $\sum_i e_i^2/n$ gives each bank–segment the same importance. The exposure-weighted score $\sum_i w_i e_i^2$ uses gross balance weights measured at the forecast origin. It measures forecast error across exposed pesos. Even this differs from the squared error of the portfolio forecast, $(\sum_i w_i e_i)^2$, where opposite errors can cancel. For two equally weighted errors of +1 and −1 percentage points, the weighted mean squared error is 1 squared percentage point and the portfolio error is zero. Compare forecasts of the ratio with forecasts of the two balances separately, and record errors in each component.

## 3. Make one decision by hand

Suppose a hypothetical bank assigns a fixed COP 100 billion stock across two groups. Let $x$ be the fraction assigned to B. The fraction in A is $1-x$. For this example only, carry the observed 2% and 8% forward as the scenario rates at the horizon and assume those rates stay fixed as the portfolio mix changes. Let the assumed three-month margins after funding be 1% in A and 2% in B, before credit losses and other costs. Use one horizon for both margins. A risk limit $L$ caps the scenario share of outstanding balance in arrears.

The margin objective is $m(x)=0.01(1-x)+0.02x$. The projected arrears share is $q(x)=0.02(1-x)+0.08x=0.02+0.06x$. Both are linear in the weights. Balance in arrears measures exposure to overdue credit. Converting it to a loss also requires assumptions about recoveries and timing.

**Derive the solution.** Maximize $m(x)$ subject to $0\le x\le1$ and $q(x)\le L$. The margin increases with $x$, so the largest feasible $x$ is optimal. If $L<0.02$, even all-A breaches the cap. For $0.02\le L\le0.08$, the optimal share is $(L-0.02)/0.06$. For $L>0.08$, all-B is feasible and optimal.

At a 5% cap, $x=1/2$ and modeled margin is COP 1.5 billion. At a 4% cap, $x=1/3$ and modeled margin is COP 1.333… billion. Tightening by **one percentage point** costs about **COP 166.7 million over three months** under these assumptions. Inside that interval the slope of optimal margin share with respect to the risk cap is $0.01/0.06=1/6$. At the boundary where all-B becomes feasible, an additional relaxation has zero marginal value. This is the economic interpretation of a shadow price in this example. Applying observed segment rates to a different mix is a simulation assumption; a backtest alone does not establish the causal effect of changing lending policy.

**Decision diagnostic.** With margin coefficients fixed before credit losses, updated risk rates change the portfolio only through the risk constraints (including a previously slack constraint becoming binding). Record which cap binds. Alongside the realized-rate backtest, hold each segment denominator at its origin level and recompute the scenario share with the same allocation weights. Flag cases that pass with observed growth and breach with frozen denominators. This is a sensitivity calculation. A causal estimate of how new originations would affect future arrears requires a model of cohort aging, runoff and selection.

## Check your understanding

1. Hold A at 2% and B at 8%. Move COP 10 billion of outstanding balance from A to B in the original 80/20 portfolio. Can system-level arrears increase while each group's rate stays fixed?
2. A bank reports January, February, March and May. Which targets are available for a three-calendar-month forecast from January and from February?
3. Tighten the cap from 2.5% to 1.5%. Can you use the same shadow price for the entire change?
4. Repeat the dated-row calculation with a two-month lag. On 2025-06-30, which report is newest, which training origin is the latest usable one, and which month-end does the newest forecast target?

**Solutions.** (1) The mix becomes 70/30. The new share is $0.7(0.02)+0.3(0.08)=3.8\%$, up 0.6 percentage points purely from composition. (2) January needs April, which is missing. February uses May once May is published. A three-row shift would incorrectly pair January with May. The exact-calendar behavior is exercised in [the coverage tests](../../tests/test_coverage.py) and [the modeling-table tests](../../tests/test_modeling_table.py). (3) At 2.5%, the largest feasible B share is $1/12$. At 2%, it is zero. Below 2%, no allocation satisfies the cap, so the formula for marginal cost inside the feasible interval cannot price the rest of the change. (4) April 2025 is newest, because its figures are public at the end of June. A pair is usable when $t+3+2\le$ June, so the latest origin is January 2025. The newest forecast targets July 2025, one month after the decision date. Shortening the assumed lag by one month adds one month of usable labels and lengthens the real forecast horizon by one month.
