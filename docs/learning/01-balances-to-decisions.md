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

## 2. Specify the forecasting problem

For reporting month $t$, let $d$ be the decision date and $\mathcal F_d$ the information available by that date, including only releases already published. Write the three-calendar-month target as $Y_{i,t}=r_{i,t+3}$. Carry-forward uses the most recently published ratio for $i$ as its prediction. If the June figures are available on July 20, an analyst on July 20 can use them to predict the September month-end ratio. The training labels used on July 20 must themselves have been released by July 20. A table keyed only by month-end cannot establish this property.

**Why choose a loss first?** Suppose we score a prediction $a$ by squared error and each bank–segment observation receives equal weight. Given $\mathcal F_d$, let $\mu=\mathbb E[Y\mid\mathcal F_d]$. Expanding the square gives

$$
\mathbb E[(Y-a)^2\mid\mathcal F_d]
=\mathbb E[(Y-\mu)^2\mid\mathcal F_d]+(\mu-a)^2.
$$

For a prediction known at $d$, the cross term vanishes because the conditional mean of $Y-\mu$ is zero. The first term is independent of $a$, so $a=\mu$ minimizes this conditional loss. The target is bounded, so its second moment exists. This proves what squared error rewards. Whether an estimated model improves on carry-forward is an empirical question requiring held-out dates. A lower squared error also need not improve a policy decision whose cost depends on which constraint binds.

## 3. Make one decision by hand

Suppose a hypothetical bank assigns a fixed COP 100 billion stock across two groups. Let $x$ be the fraction assigned to B. The fraction in A is $1-x$. For this example only, carry the observed 2% and 8% forward as the scenario rates at the horizon and assume those rates stay fixed as the portfolio mix changes. Let the assumed three-month margins after funding be 1% in A and 2% in B, before credit losses and other costs. Use one horizon for both margins. A risk limit $L$ caps the scenario share of outstanding balance in arrears.

The margin objective is $m(x)=0.01(1-x)+0.02x$. The projected arrears share is $q(x)=0.02(1-x)+0.08x=0.02+0.06x$. Both are linear in the weights. Balance in arrears measures exposure to overdue credit. Converting it to a loss also requires assumptions about recoveries and timing.

**Derive the solution.** Maximize $m(x)$ subject to $0\le x\le1$ and $q(x)\le L$. The margin increases with $x$, so the largest feasible $x$ is optimal. If $L<0.02$, even all-A breaches the cap. For $0.02\le L\le0.08$, the optimal share is $(L-0.02)/0.06$. For $L>0.08$, all-B is feasible and optimal.

At a 5% cap, $x=1/2$ and modeled margin is COP 1.5 billion. At a 4% cap, $x=1/3$ and modeled margin is COP 1.333… billion. Tightening by **one percentage point** costs about **COP 166.7 million over three months** under these assumptions. Inside that interval the slope of optimal margin share with respect to the risk cap is $0.01/0.06=1/6$. At the boundary where all-B becomes feasible, an additional relaxation has zero marginal value. This is the economic interpretation of a shadow price in this example. Applying observed segment rates to a different mix is a simulation assumption; a backtest alone does not establish the causal effect of changing lending policy.

## Check your understanding

1. Hold A at 2% and B at 8%. Move COP 10 billion of outstanding balance from A to B in the original 80/20 portfolio. Can system-level arrears increase while each group's rate stays fixed?
2. A bank reports January, February, March and May. Which targets are available for a three-calendar-month forecast from January and from February?
3. Tighten the cap from 2.5% to 1.5%. Can you use the same shadow price for the entire change?

**Solutions.** (1) The mix becomes 70/30. The new share is $0.7(0.02)+0.3(0.08)=3.8\%$, up 0.6 percentage points purely from composition. (2) January needs April, which is missing. February uses May once May is published. A three-row shift would incorrectly pair January with May. The exact-calendar behavior is exercised in [the coverage tests](../../tests/test_coverage.py). (3) At 2.5%, the largest feasible B share is $1/12$. At 2%, it is zero. Below 2%, no allocation satisfies the cap, so the formula for marginal cost inside the feasible interval cannot price the rest of the change.
