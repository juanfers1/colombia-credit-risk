# Can a model improve the arrears forecast by predicting loan growth?

In January 2025, Bancolombia reported COP 873.533 billion outside *vigente* in its pymes book. In February that balance rose to COP 883.551 billion, yet its share fell from 8.19953% to 8.07919%. A model predicting a fall could therefore get the direction right while missing the increase in overdue pesos. This lesson tests how much each forecast contributes. The observations come from the [pinned SFC snapshot and balance reconciliation](../data.md).

## 1. Define two prediction problems

For a single bank and segment, let $G_t>0$ be gross outstanding principal in COP, $C_t$ the current balance, $A_t=G_t-C_t$ the balance outside current, and $r_t=100 A_t/G_t$ its share in percent. At decision month $d$, the newest assumed public report is $t=d-L$. The primary target is the ratio at $d+3$, so $h=L+3$. The nowcast has $h=L$. For each observed pair define

$$
a=100(A_{t+h}-A_t)/G_t,\qquad g=\log(G_{t+h}/G_t).
$$

The numerator target measures the change in overdue pesos per hundred pesos of origin exposure. It remains defined when $A_t=0$. The gross target is a dimensionless natural log growth factor. Substitution gives the identity $r_{t+h}=(r_t+a)e^{-g}$. Replacing the realized changes by their ridge predictions and clipping the result to $[0,100]$ gives the forecast. Setting both changes to zero gives $r_t$ exactly. Each fixed variant holds one, both or neither change at zero. The two regressions use the same ten public features and ridge objective as [lesson 3](03-ridge-regression.md).

**Check with the January–February data.** Gross principal rose from COP 10,653.448 billion to 10,936.132 billion. If you knew next month's gross balance exactly and held overdue pesos flat, what ratio would you predict? What changes when you also know the increase in overdue pesos?

**Solution.** The gross-only calculation is $100(873.533)/10{,}936.132=7.98759\%$. The realized numerator innovation is $100(10.018)/10{,}653.448=0.09404$ points of origin exposure. Including it gives $(8.19953+0.09404)/(10{,}936.132/10{,}653.448)=8.07919\%$. The endpoint is used here to check units and arithmetic. Backtest predictions only use information public by the decision.

## 2. Why separately good forecasts need not minimize ratio error

Condition on the features of a forecast origin (and use the same exposure-weighted distribution throughout). Write $U=r_t+a$ and $V=e^{-g}$. The optimal squared-error ratio forecast is $E[UV]$, by the squared-error identity in lesson 1. Even if the component models recovered the exact conditional means $E[a]$ and $E[g]$, their unclipped forecast would be $E[U]e^{-E[g]}$. The difference satisfies

$$
E[UV]-E[U]e^{-E[g]}
=\operatorname{Cov}(U,V)+E[U]\big(E[e^{-g}]-e^{-E[g]}\big).
$$

This follows by adding and subtracting $E[U]E[V]$. The exponential has strictly positive second derivative, so Jensen's inequality makes the bracket positive whenever $g$ varies conditionally and the expectations exist. The covariance can have either sign. Exponentiating an expected log growth gives a geometric growth factor. Even with perfect component means, the product can miss the conditional mean of the ratio. The held-out comparison therefore uses errors in the *recombined ratio*.

## 3. Choose a variant before seeing the outer outcome

1. At each decision $d$, admit training origins only when their target balance is public under the assumed lag. Reserve the last 12 eligible origins for validation. If the first such origin is $v$, fitting origins must satisfy $s+h\le v$. Their target reports were public by $v+L$, the first inner decision. Require at least 12 fitting origins. With less history use carry-forward.
2. For each component, select the ridge penalty using its own validation squared error. Fit coefficients and feature standardization on the fitting origins only. The grid includes infinite penalty, which predicts zero change.
3. Using those fitting-only models, form the four clipped forecasts on the validation origins. For candidate $k$, compute

$$
J(k)=\frac1{12}\sum_{s\in V}\sum_{i\in I_s}
\frac{G_{is}}{\sum_{j\in I_s}G_{js}}(\hat r_{is,k}-r_{i,s+h})^2.
$$

Here $I_s$ contains the scored bank–segment pairs for that origin and panel. Missing features fall back to the origin ratio for every candidate. Dates have equal weight and a peso has equal weight within each date. Select the smallest $J(k)$ using the fixed tie order carry-forward, overdue only, gross only, both. Refit the two tuned component regressions on all eligible months for the outer forecast. The selected rule is evaluated on the same outer pairs as all four fixed candidates. Both tuning choices use the same inner window, so only the subsequent decision outcomes measure their combined performance.

The dated choices remove hindsight from each individual decision. The hypothesis and candidate set were developed after inspecting this historical period. The 103 monthly decisions also have overlapping forecast windows. These results support a retrospective model comparison. An untouched future period would give a stronger test.

## 4. What the frozen vintage shows

Full panel, all three segments, primary target at $d+3$. Entries are exposure RMSE in percentage points. Lower is better.

| Assumed release lag | Carry-forward | Direct ridge | Boosting | Overdue only | Gross only | Both | Selected at each decision |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1.2313 | 1.2335 | 1.2417 | 1.2322 | 1.2277 | 1.2280 | 1.2315 |
| 3 | 1.3286 | 1.3391 | 1.3465 | 1.3386 | 1.3243 | 1.3339 | 1.3387 |
| 4 | 1.4316 | 1.4541 | 1.4729 | 1.4507 | 1.4258 | 1.4448 | 1.4495 |

At lag 3 the selector used carry-forward on 22 dates (14 for short history), overdue only on 29, gross only on 24 and both on 28. Its mean excess exposure MSE over carry-forward was +0.02688 pp² per date. The fixed gross-only variant gained 0.01157 pp² per date and won on 51 of 103 dates. During September 2021–February 2022, the selector used both components six times. Its summed excess MSE over carry-forward was +2.342 pp², compared with +2.188 for direct ridge, +1.80 for boosting and −0.132 for gross only. Gross-only's advantage in that window would have been hard to act on using this validation rule.

Downside changes the ranking. At lag 3 the exposure-weighted shortfall, the mean of $(r-\hat r)_+$ with the same weights as $J$, was 0.407 pp for fixed gross only, 0.387 for carry-forward and 0.370 for the selector. Their mean portfolio errors (forecast minus realized) were −0.027, +0.015 and +0.080 pp. Shortfall is the number of percentage points by which realized arrears exceed the forecast, counting zero on an overprediction. A falling ratio can still exceed an even lower forecast. Measuring an actual risk-cap breach also requires portfolio weights and a cap.

On the balanced panel the selector narrowly improves on carry-forward at lag 2 and loses at lags 3 and 4. Its full-panel nowcast mean MSE differences from carry-forward are +0.00674, +0.00699 and −0.00008 pp². These results concern ridge, these ten features and the December 2026 vintage under assumed release lags. A martingale hypothesis for overdue pesos would assert $E[A_{t+h}-A_t\mid\mathcal F_d]=0$ for the available information $\mathcal F_d$. A random-walk model adds assumptions about the increments. Comparing this ridge model with a zero-change forecast cannot establish either claim. It leaves open whether other public information predicts overdue balances.

## 5. Which balance accounts for the remaining error?

For a forecast with gross factor $q=e^{\hat g}$ (or 1 when frozen), reconstruct $\hat G=G_t q$ and $\hat A=\hat G\hat r/100$ **after clipping**. Apply the two-order decomposition in [lesson 2](02-forecast-evaluation.md) from the realized endpoint to the forecast endpoint. Its numerator and denominator terms $N,D$ in percentage points satisfy $e=\hat r-r=N+D$. Expanding the square gives $e^2=N^2+D^2+2ND$. These are contributions in ratio units, so they can be compared across different-sized banks.

For the selected rule at lag 3, the weighted terms are 1.654, 0.344 and −0.206 pp², respectively. Numerator error dominates and some of it offsets denominator error. Even for fixed gross only, the numerator term is 1.628 pp² versus 0.316 for the denominator. A model can improve ratio RMSE by predicting growth while leaving the largest source of error unresolved.

The [results](../components-2026-12-03.json) contain all 12 panel/lag/target configurations, segment metrics, Shapley terms, dated validation choices and the six-month window. Mean paired MSE differences against boosting use the difference of its previously recorded mean losses and the new mean losses on the same pairs and dates, at six-decimal precision. Differences against direct ridge and carry-forward are computed date by date. The [boosting benchmark](../boosting-2026-12-03.json) contains the individual comparator scores.
