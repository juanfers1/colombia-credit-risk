# Ridge regression: learning a correction to carry-forward

**Question.** Carry-forward assumes nothing changes. Can a linear model learn how arrears ratios tend to move, from data public at the time, and beat it on the same pairs? This lesson builds the model so that "learn nothing" is exactly carry-forward, derives the ridge solution, chooses the penalty without looking at the future, and reports the result honestly. Read [lesson 2](02-forecast-evaluation.md) first. It defines the targets, the dated splits and the scores.

## 1. Predict the change, so zero means carry-forward

For a bank–segment $i$ reported at origin month $t$, the label is the change in the ratio over the label distance $h$, in percentage points:

$$
y_i = 100\,(r_{i,t+h} - r_{i,t}).
$$

The forecast is $\hat r_{i,t+h} = r_{i,t} + \hat y_i$, clipped to $[0, 100]$. A model that predicts $\hat y_i = 0$ is carry-forward. Every coefficient the model learns is therefore a correction to the baseline, and the penalty below pulls those corrections toward zero.

## 2. Features known at the origin

All features of row $i$ come from its own reports at months $t$, $t-1$, $t-3$, $t-6$ and $t-12$. The function `features` in [ridge.py](../../scripts/ridge.py) receives the decision date and raises an error if any month it reads was not yet public by then. A test checks this one day before and on the release date.

| Feature | Definition | Unit |
| --- | --- | --- |
| `ratio_pp` | $100\,r_t$ | pp |
| `change_1m_pp`, `change_3m_pp`, `change_6m_pp` | $100(r_t - r_{t-k})$ for $k = 1, 3, 6$ | pp |
| `ratio_3m_plus_pp` | Share in buckets of three months and older | pp |
| `gross_growth_3m`, `gross_growth_12m` | $\log(G_t/G_{t-k})$ for $k = 3, 12$ | log points |
| `log_gross` | $\log G_t$ | log COP |
| `empresarial`, `pymes` | Segment indicators; corporativo is the reference | 0 or 1 |

A row missing any of those months has no feature vector. At prediction time it falls back to carry-forward, so the scored pairs stay identical to the baseline's. In training it is left out. About 160 of the roughly 7,100 scored pairs per configuration fall back, all outside the balanced panel.

## 3. The ridge solution

Write $z_i = [1, x_i]$ for the intercept and the features. Standardize each feature with the weighted mean and standard deviation of the fitting set, so a single penalty treats them alike: $\tilde z_i = A z_i$, where $A$ leaves the intercept as 1 and maps $x_{ij} \mapsto (x_{ij} - \mu_j)/\sigma_j$.

**Weights.** Within each origin month, $w_i = G_i / \sum_j G_j$, so each month's weights sum to one. This is the same weighting as the exposure MSE in lesson 2, so the model minimizes the score that matters for the risk cap. With $M$ origin months, the loss is

$$
\mathcal L(\beta) = \frac1M \sum_{\text{months}} \sum_i w_i\,(y_i - \beta^\top \tilde z_i)^2 + \lambda\,\lVert\beta\rVert^2 .
$$

**Derivation.** Let $S = \sum w_i \tilde z_i \tilde z_i^\top$ and $b = \sum w_i \tilde z_i y_i$, summed over all months. Expanding the square gives $\mathcal L(\beta) = \tfrac1M(c - 2\beta^\top b + \beta^\top S \beta) + \lambda \beta^\top\beta$, with $c = \sum w_i y_i^2$. The gradient is $\tfrac2M(S\beta - b) + 2\lambda\beta$. Setting it to zero gives

$$
\left(\tfrac1M S + \lambda I\right)\beta = \tfrac1M b .
$$

$S$ is positive semidefinite, because $v^\top S v = \sum w_i (v^\top \tilde z_i)^2 \ge 0$. For $\lambda > 0$ the matrix $\tfrac1M S + \lambda I$ is therefore positive definite. The loss is then strictly convex and this $\beta$ is its unique minimizer. `solve` in [ridge.py](../../scripts/ridge.py) solves the system by Gaussian elimination. With eleven unknowns, the standard library is enough, so the project adds no dependency.

**Why the penalty shrinks toward carry-forward.** In the simplest case, where the standardized features are uncorrelated with unit variance, $\tfrac1M S = I$ and $\beta = b / (M(1+\lambda))$. Every coefficient, including the intercept, is the unpenalized estimate divided by $1 + \lambda$. As $\lambda \to \infty$, $\beta \to 0$ and $\hat y \to 0$, which is carry-forward. The intercept is penalized on purpose. Leaving it free would shrink toward the average historical change instead, which is a different baseline.

**Computing from sums.** $S$, $b$ and $c$ are sums over origin months. The code stores them once per month (`Moments`) and adds the months a fit needs. Standardization is then a change of coordinates, $A S A^\top$ and $A b$. The validation loss of any $\beta$ is $(c - 2\beta^\top b + \beta^\top S\beta)/M$ on the validation months' sums, with no pass over the pairs. Tests check both identities against direct sums, and that standardization leaves the unpenalized predictions unchanged.

## 4. Choosing the penalty without the future

At each decision date the training pairs are those whose labels are public (lesson 2). Within them:

1. **Validation** uses the last 12 training origin months.
2. **Fitting** uses origins at most $v - h$, where $v$ is the first validation origin. No fitting label then falls inside the validation period. Without this gap, a fitting label at $t + h$ would overlap the months being validated.
3. Each $\lambda$ in $\{10^{-4}, 10^{-3}, 10^{-2}, 10^{-1}, 1, 10, 100, \infty\}$ is fitted and scored on validation. $\lambda = \infty$ is carry-forward, so ridge can decline to correct it. Ties go to the larger penalty.
4. The chosen $\lambda$ is refitted on all training months, with standardization recomputed on them.

Validation scores the unclipped prediction $\beta^\top\tilde z$, because the moment sums give its loss exactly without a pass over the pairs. Test predictions are clipped to $[0, 100]$. The true ratio lies in that range, so clipping moves a prediction toward it and can only shrink the error. The two losses differ only when a prediction leaves the range. At lag 3 on the full panel, clipping changed 31 of 7,085 primary-target predictions and 64 of 7,103 nowcast predictions, all of them negative predictions raised to 0. In 30 and 60 of those cases the origin ratio was already 0%, so any predicted fall left the range. Exposure RMSE moves from 1.339156 unclipped to 1.339139 clipped on the primary target, and from 0.984439 to 0.984417 on the nowcast. A nonlinear model that often predicts outside it should validate on clipped predictions instead.

If fewer than 12 fitting months remain, the date uses carry-forward. For the primary target at lag 3 this happens on the first 14 dates, December 2017 to January 2019.

## 5. Check the solution by hand

One standardized feature $\tilde x = (-1, 1)$, weights $\tfrac12$ each in a single month, and changes $y = (-1, 3)$. Then $\tfrac1M S = I$ (mean of $\tilde x$ is 0, mean of $\tilde x^2$ is 1) and $\tfrac1M b = (\text{mean } y, \text{mean } \tilde x y) = (1, 2)$. So $\beta = (1, 2)/(1+\lambda)$.

- $\lambda = 0$: $\beta = (1, 2)$, predictions $1 - 2 = -1$ and $1 + 2 = 3$. Both errors are zero.
- $\lambda = 1$: $\beta = (0.5, 1)$, predictions $-0.5$ and $1.5$. The errors are $+0.5$ and $-1.5$, and the weighted MSE is $\tfrac12(0.25 + 2.25) = 1.25$.
- $\lambda = \infty$: both predictions are 0, which is carry-forward.

[The ridge tests](../../tests/test_ridge.py) check these numbers.

## 6. Results

Source: [ridge-2026-12-03.json](../ridge-2026-12-03.json), regenerated by a test. Both models are scored on the same pairs as the carry-forward baseline, which the test also checks. Lag 3, all segments:

| Target | Panel | Model | RMSE, exposure (pp) | RMSE, equal (pp) | Portfolio RMSE (pp) | Portfolio mean error (pp) | Shortfall, exposure (pp) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Forecast, d + 3 | Full | Carry-forward | 1.329 | 5.29 | 0.437 | +0.015 | 0.387 |
| Forecast, d + 3 | Full | Ridge | 1.339 | 5.31 | 0.482 | +0.091 | 0.364 |
| Forecast, d + 3 | Balanced | Carry-forward | 1.298 | 2.78 | 0.439 | +0.019 | 0.383 |
| Forecast, d + 3 | Balanced | Ridge | 1.307 | 2.74 | 0.486 | +0.096 | 0.359 |
| Nowcast, d | Full | Carry-forward | 0.984 | 3.88 | 0.317 | +0.007 | 0.276 |
| Nowcast, d | Full | Ridge | 0.984 | 3.87 | 0.332 | +0.048 | 0.264 |
| Nowcast, d | Balanced | Carry-forward | 0.969 | 2.45 | 0.318 | +0.009 | 0.274 |
| Nowcast, d | Balanced | Ridge | 0.967 | 2.39 | 0.334 | +0.050 | 0.262 |

Paired comparison by decision date, full panel. The difference is ridge's exposure MSE minus carry-forward's. A date is tied when ridge made the same predictions, either because history was too short or because validation chose $\lambda = \infty$.

| Target | Lag | Exposure RMSE, carry-forward | Exposure RMSE, ridge | Mean MSE difference (pp²) | Median (pp²) | Dates ridge better | Dates tied |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Forecast, d + 3 | 2 | 1.231 | 1.233 | +0.0053 | 0.0000 | 41% | 25% |
| Forecast, d + 3 | 3 | 1.329 | 1.339 | +0.0280 | 0.0000 | 40% | 28% |
| Forecast, d + 3 | 4 | 1.432 | 1.454 | +0.0650 | 0.0000 | 32% | 35% |
| Nowcast, d | 2 | 0.827 | 0.829 | +0.0027 | −0.0008 | 55% | 6% |
| Nowcast, d | 3 | 0.984 | 0.984 | −0.00005 | 0.0000 | 47% | 18% |
| Nowcast, d | 4 | 1.122 | 1.119 | −0.0077 | 0.0000 | 43% | 23% |

By segment, primary target, lag 3, full panel:

| Segment | Exposure RMSE, carry-forward | Exposure RMSE, ridge | Shortfall, carry-forward | Shortfall, ridge | Dates ridge better |
| --- | ---: | ---: | ---: | ---: | ---: |
| Corporativo | 1.145 | 1.161 | 0.312 | 0.277 | 30% |
| Empresarial | 1.734 | 1.716 | 0.598 | 0.585 | 51% |
| Pymes | 1.565 | 1.586 | 0.492 | 0.500 | 36% |

**Reading the results.**

- **Ridge does not beat carry-forward on the primary target.** Its exposure RMSE is slightly higher at every lag, and its portfolio RMSE is clearly higher: 0.482 against 0.437 at lag 3. On the nowcast the two are tied to within 0.003 points.
- **It is more conservative.** Its mean portfolio error is about +0.09 points, against +0.015, so it predicts higher arrears than occurred. As a result it misses less on the high side: the exposure shortfall is 0.364 against 0.387, about 6% lower. For a risk cap, that direction of error is the cheaper one, but the gain is small.
- **The losses are concentrated in time.** On the 74 dates where ridge changed the predictions, it won 41. Six dates account for 2.52 of its 2.89 pp² of total excess squared error. Five of them fall between September 2021 and February 2022. On four of the five, carry-forward also overpredicted, meaning ratios fell, and ridge's portfolio error was larger on all five. That pattern fits a model extrapolating the increases of the preceding years. Ridge did better than carry-forward in 2025 and 2026.
- **The coefficients are plausible.** At the last primary fit (2026-06-30, $\lambda = 0.01$), the largest standardized coefficients show mean reversion: a higher current ratio predicts a larger fall ($-0.47$ points per standard deviation). The pymes indicator shifts predictions up by $0.49$ points. The full set is in the results file.

**Limits of the evidence.** The decision dates overlap in their target windows, so they are not independent, and the win shares are not tests of significance. All values come from the December 2026 vintage.

**What this suggests next.** A linear correction trained on past years extrapolates the last regime. The next models should either adapt faster, for example with system-wide recent changes as features, or capture nonlinear effects, such as gradient boosting. Forecasting $A$ and $G$ separately is the other open comparison from lesson 2. Any of them must beat the carry-forward rows above on the same pairs.

## Check your understanding

1. In the example of section 5, take $\lambda = 3$. What are $\beta$ and the two predictions?
2. Why do ties in the validation loss go to the larger penalty?
3. With $h = 6$ and validation starting at origin month $v$, which origins may be used for fitting, and why not $v - 1$?
4. Show that the weighted squared error of $\beta$ equals $c - 2\beta^\top b + \beta^\top S \beta$.

**Solutions.** (1) $\beta = (1, 2)/4 = (0.25, 0.5)$, so the predictions are $0.25 - 0.5 = -0.25$ and $0.75$. (2) A larger penalty is closer to carry-forward. When validation cannot tell two penalties apart, the simpler correction is preferred. (3) Origins up to $v - 6$. Origin $v - 1$ has its label at $v + 5$, inside the validation period, so the fit would see outcomes from the months it is judged on. (4) Expand $(y_i - \beta^\top \tilde z_i)^2 = y_i^2 - 2 y_i \beta^\top \tilde z_i + \beta^\top \tilde z_i \tilde z_i^\top \beta$, multiply by $w_i$ and sum. The three sums are $c$, $\beta^\top b$ and $\beta^\top S \beta$.
