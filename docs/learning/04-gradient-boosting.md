# Gradient boosting: trees that correct carry-forward step by step

**Question.** Ridge learned one linear correction to carry-forward and lost, mostly in late 2021, when it extrapolated the rises of earlier years. Can a model whose corrections are local averages of past changes, rather than a straight line, do better on the same pairs? Can either model gain from knowing what the whole banking system did last month? This lesson builds regression trees and gradient boosting from first principles, chooses their settings without the future, and compares three models on the pairs of the carry-forward baseline. Read [lesson 3](03-ridge-regression.md) first. It defines the change target, the exposure weights and the inner calendar split that this lesson reuses.

## 1. Same target, weights and pairs as ridge

For bank–segment $i$ at origin month $t$, the label is the change $y_i = 100\,(r_{i,t+h} - r_{i,t})$ in percentage points, and the forecast in percentage points is $100r_{i,t} + \hat y_i$, clipped to $[0, 100]$. Within each origin month the weight is $w_i = G_i/\sum_j G_j$, the share of gross balance. The training loss over $M$ origin months is

$$
\mathcal L(F) = \frac1M \sum_{\text{months}} \sum_i w_i\,\bigl(y_i - F(x_i)\bigr)^2 ,
$$

where $F$ maps the features of a row to a predicted change. $F = 0$ is carry-forward. Training pairs, splits, test pairs and the fallback for rows without complete features are exactly those of ridge, so all three models are scored on the carry-forward pairs.

## 2. System-wide recent changes

A bank–segment's own history cannot tell the model that arrears are rising everywhere. Two features add that information. For report month $t$ and $k \in \{1, 3\}$,

$$
s_{t,k} = 100\,\frac{\sum_{i \in B_{t,k}} G_{i,t}\,(r_{i,t} - r_{i,t-k})}{\sum_{i \in B_{t,k}} G_{i,t}} ,
$$

where $B_{t,k}$ is the set of bank–segments with valid reports in both months $t$ and $t-k$, across all banks and the three segments, whatever the panel. The unit is percentage points. It is the exposure-weighted average change in the arrears ratio. Using the same rows in both months keeps banks that enter or leave the data from moving the average.

Under the assumed common publication lag, every report for month $t$ becomes available on the same modeled date, so $s_{t,k}$ is public exactly when the row's own month-$t$ report is. `system_changes` in [ridge.py](../../scripts/ridge.py) computes it as `system_change_1m_pp` and `system_change_3m_pp`. `features(..., system)` appends both, and raises an error if month $t$ was not yet public at the date it is asked for. A test checks a two-bank example, $(100 \cdot 1 + 400 \cdot 0)/500 = 0.2$ points, and the release date.

Both ridge and boosting receive these features as candidates. The ridge fit with them is called `ridge_system` below.

## 3. A regression tree, one split at a time

A regression tree divides the feature space into boxes by asking questions of the form "is feature $j$ at most $e$?" and predicts a constant in each box (a *leaf*).

**The best constant in a leaf.** For rows $\ell$ with residuals $r_i$ and weights $w_i$, the constant $c$ minimizing $\sum_{i\in\ell} w_i (r_i - c)^2$ has derivative $-2\sum w_i (r_i - c) = 0$, so

$$
c^\ast = \frac{G_\ell}{W_\ell}, \qquad G_\ell = \sum_{i\in\ell} w_i r_i,\quad W_\ell = \sum_{i\in\ell} w_i ,
$$

the weighted mean. Substituting back, the leaf's weighted squared error is $\sum_{i \in \ell} w_i r_i^2 - G_\ell^2/W_\ell$. Predicting $c^\ast$ instead of zero lowers the error by $G_\ell^2/W_\ell$.

**The gain of a split.** Splitting a node into a left part $L$ and a right part $R$ lowers the error by

$$
\Delta = \frac{G_L^2}{W_L} + \frac{G_R^2}{W_R} - \frac{(G_L + G_R)^2}{W_L + W_R} \;\ge\; 0 .
$$

The inequality is the Engel form of the Cauchy–Schwarz inequality, $\frac{(a+b)^2}{p+q} \le \frac{a^2}{p} + \frac{b^2}{q}$ for $p, q > 0$, applied with $a = G_L$, $b = G_R$, $p = W_L$, $q = W_R$. Its hypotheses hold because every leaf has positive weight. In words, two constants fit at least as well as one. The tree takes the split with the largest $\Delta$, then repeats in each part until it reaches the chosen depth. A depth-1 tree has one split and two leaves. A depth-3 tree has up to eight leaves and can express interactions, such as "a fall in pymes when the system ratio is rising".

**Candidate thresholds.** For each feature, the candidate values of $e$ are up to 31 distinct quantiles of that feature in the fitting rows (`thresholds`). They come from the fitting months only, so they hold no information from later months. A row goes left when $x_j \le e$, both when fitting and when predicting.

**Minimum leaf weight.** A split is allowed only if each side keeps weight at least 1, the total weight of one origin month (`MIN_LEAF_WEIGHT`). Since weights sum to one within a month, a leaf must summarize at least one month's worth of exposure. That stops a leaf from fitting one small bank in one month. It is a fixed design decision, not tuned.

**How a tree behaves outside its observed feature range.** Each leaf predicts a weighted mean of its training residuals. Once a feature exceeds every fitted threshold along its path, increasing that feature further leaves the prediction fixed. A sum of trees has the same flat-tail property, although its accumulated corrections can exceed the range of the original training responses.

## 4. Boosting: many small trees fitted to the remaining error

Gradient boosting builds $F$ as a sum of trees:

$$
F_0 = 0, \qquad F_m = F_{m-1} + \nu\, T_m ,
$$

where $T_m$ is a tree fitted to the current residuals $r_i = y_i - F_{m-1}(x_i)$ with weights $w_i$, and $0 < \nu \le 1$ is the learning rate. For squared error, the residual is the negative gradient of the loss with respect to the prediction, up to the factor 2. Each tree is therefore a step of gradient descent in the space of functions. This is the construction of Friedman (2001), *Greedy function approximation: a gradient boosting machine*, Annals of Statistics 29(5), 1189–1232. [Original paper](https://doi.org/10.1214/aos/1013203451)

**What shrinkage does.** Take one tree with leaf values $v_\ell = G_\ell/W_\ell$, scaled by $\nu$. Within leaf $\ell$,

$$
\sum_{i\in\ell} w_i (r_i - \nu v_\ell)^2 = \sum_{i\in\ell} w_i r_i^2 - 2\nu v_\ell G_\ell + \nu^2 v_\ell^2 W_\ell = \sum_{i\in\ell} w_i r_i^2 - \nu(2-\nu)\frac{G_\ell^2}{W_\ell} .
$$

So one step lowers the training error by $\nu(2-\nu)\sum_\ell G_\ell^2/W_\ell$. With $\nu = 1$ the tree takes its whole fit at once. With $\nu = 0.05$ it takes about a tenth of that, $0.0975$, and leaves the rest for later trees. Later trees can then choose different splits, so many small steps average over many partitions instead of committing to the first. Friedman reports that small $\nu$ with more trees generalizes better. The project does not assume it: the rate is chosen on validation.

**Zero trees is carry-forward.** $F_0 = 0$, so a model with no trees predicts no change. There is no starting constant, for the same reason ridge penalizes its intercept: the baseline the model departs from is carry-forward, not the average past change.

The implementation, `boost` in [boosting.py](../../scripts/boosting.py), uses the standard library. It sorts each feature into its candidate bins once per fit (`Data`). A node's histogram of $W$ and $G$ by feature and bin is one pass over its rows, and every split of that feature is scored from the running sums. The larger child's histogram is the parent's minus the smaller child's, so only the smaller child is scanned.

## 5. Choosing depth, rate and number of trees without the future

The inner calendar split is ridge's. At each decision date, the last 12 training origin months validate. Fitting uses origins at most $v - h$, where $v$ is the first validation month. With fewer than 12 fitting months, the date uses carry-forward.

1. For every depth in $\{1, 2, 3\}$ and rate in $\{0.05, 0.2\}$, boost up to 200 trees on the fitting months.
2. After every tree, and before the first, score the validation months. Validation forecasts are clipped to $[0, 100]$ like the test forecasts. Ridge validates without clipping because its moment sums give the loss without a pass over the rows. Trees are evaluated row by row anyway, so they can be validated exactly as they are tested. This follows the recommendation at the end of section 4 of lesson 3.
3. Pick the lowest validation loss. Ties go to fewer trees, then smaller depth and rate. Zero trees, carry-forward, is always a candidate, so boosting departs from it only when validation shows an improvement.
4. Refit the chosen depth, rate and number of trees on all training months, with thresholds recomputed on them.

**Why these values.** At $\nu = 0.05$, after 200 trees the share of a fixed residual not yet fitted is $0.95^{200} < 10^{-4}$. The cap therefore lets the slower rate reach a full fit, and the path can stop anywhere before. Depths 1 to 3 range from additive effects to three-way interactions. With about 8,000 training rows at most, deeper trees would leave few months per leaf.

**Cost.** One tree takes 5 to 9 ms on the 8,206 primary-target rows. Each decision date fits six paths of 200 trees, then the final model. `evaluate` runs the twelve configurations (two targets, three lags, two panels) in parallel processes with `concurrent.futures`, which is in the standard library. The project adds no dependency, so the backtest still runs on a plain Python 3.9.

## 6. Check one split and one boosting step by hand

Use a minimum leaf weight of 0.25 for this worked unit-test example. One feature $x = (1, 2, 3, 4)$, changes $y = (-1, -1, 1, 3)$, weights $\tfrac14$ each in a single month, learning rate $\nu = 0.5$, depth 1. Start from $F_0 = 0$, so the residuals are $y$. Then $G = \tfrac14(-1-1+1+3) = 0.5$, $W = 1$ and $G^2/W = 0.25$.

| Split | $G_L$, $W_L$ | $G_R$, $W_R$ | $G_L^2/W_L + G_R^2/W_R$ | Gain $\Delta$ |
| --- | --- | --- | ---: | ---: |
| $x \le 1$ | $-0.25$, $0.25$ | $0.75$, $0.75$ | $0.25 + 0.75 = 1.00$ | $0.75$ |
| $x \le 2$ | $-0.5$, $0.5$ | $1.0$, $0.5$ | $0.5 + 2.0 = 2.50$ | $2.25$ |
| $x \le 3$ | $-0.25$, $0.75$ | $0.75$, $0.25$ | $0.083 + 2.25 = 2.33$ | $2.08$ |

The tree splits at $x \le 2$. The leaf means are $-0.5/0.5 = -1$ and $1.0/0.5 = 2$. Shrunk by $\nu = 0.5$, the step is $-0.5$ on the left and $+1$ on the right, so $F_1 = (-0.5, -0.5, 1, 1)$.

The weighted squared error falls from $\tfrac14(1 + 1 + 1 + 9) = 3$ to $\tfrac14(0.25 + 0.25 + 0 + 4) = 1.125$. The shrinkage formula gives the same fall: $\nu(2-\nu)\sum_\ell G_\ell^2/W_\ell = 0.75 \times 2.5 = 1.875$. With $\nu = 1$ the error would fall to $3 - 2.5 = 0.5$ in one step.

[The boosting tests](../../tests/test_boosting.py) check the split, the step, the error and the second tree of the exercise below. They also check that a minimum leaf weight of 0.6 forbids every split and leaves a single leaf at the weighted mean, and that zero trees predict zero.

## 7. Results

Source: [boosting-2026-12-03.json](../boosting-2026-12-03.json). Run `python3 scripts/boosting.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz`. It took 13 minutes on 18 cores. A fast test refits two window dates and matches the recorded values. A second test checks that the carry-forward and ridge rows equal [the ridge results](../ridge-2026-12-03.json) and that every model is scored on the same pairs. `FULL_REGENERATION=1 python3 -m unittest tests.test_boosting` regenerates the whole file. Lag 3, all segments:

| Target | Panel | Model | RMSE, exposure (pp) | RMSE, equal (pp) | Portfolio RMSE (pp) | Portfolio mean error (pp) | Shortfall, exposure (pp) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Forecast, d + 3 | Full | Carry-forward | 1.329 | 5.29 | 0.437 | +0.015 | 0.387 |
| Forecast, d + 3 | Full | Ridge | 1.339 | 5.31 | 0.482 | +0.091 | 0.364 |
| Forecast, d + 3 | Full | Ridge + system | 1.337 | 5.32 | 0.478 | +0.090 | 0.363 |
| Forecast, d + 3 | Full | Boosting | 1.347 | 5.29 | 0.486 | +0.098 | 0.361 |
| Forecast, d + 3 | Balanced | Carry-forward | 1.298 | 2.78 | 0.439 | +0.019 | 0.383 |
| Forecast, d + 3 | Balanced | Ridge | 1.307 | 2.74 | 0.486 | +0.096 | 0.359 |
| Forecast, d + 3 | Balanced | Ridge + system | 1.306 | 2.73 | 0.484 | +0.093 | 0.359 |
| Forecast, d + 3 | Balanced | Boosting | 1.320 | 2.77 | 0.500 | +0.103 | 0.358 |
| Nowcast, d | Full | Carry-forward | 0.984 | 3.88 | 0.317 | +0.007 | 0.276 |
| Nowcast, d | Full | Ridge | 0.984 | 3.87 | 0.332 | +0.048 | 0.264 |
| Nowcast, d | Full | Ridge + system | 0.985 | 3.89 | 0.327 | +0.046 | 0.266 |
| Nowcast, d | Full | Boosting | 0.991 | 3.88 | 0.332 | +0.055 | 0.261 |
| Nowcast, d | Balanced | Carry-forward | 0.969 | 2.45 | 0.318 | +0.009 | 0.274 |
| Nowcast, d | Balanced | Ridge | 0.967 | 2.39 | 0.334 | +0.050 | 0.262 |
| Nowcast, d | Balanced | Ridge + system | 0.968 | 2.41 | 0.329 | +0.048 | 0.263 |
| Nowcast, d | Balanced | Boosting | 0.975 | 2.43 | 0.339 | +0.055 | 0.260 |

Paired comparison by decision date, full panel, all segments. Each cell gives the mean per-date difference in exposure MSE (pp²) of the first model minus the second, then the share of the 103 dates where the first model was better. A negative mean favors the first model.

| Target | Lag | Exposure RMSE: carry-forward, ridge, ridge + system, boosting | Boosting − carry-forward | Boosting − ridge | Ridge + system − ridge | Ridge + system − carry-forward |
| --- | ---: | --- | --- | --- | --- | --- |
| Forecast, d + 3 | 2 | 1.231, 1.233, 1.231, 1.242 | +0.026, 35% | +0.020, 41% | −0.006, 47% | −0.0002, 46% |
| Forecast, d + 3 | 3 | 1.329, 1.339, 1.337, 1.347 | +0.048, 24% | +0.020, 34% | −0.006, 47% | +0.022, 39% |
| Forecast, d + 3 | 4 | 1.432, 1.454, 1.453, 1.473 | +0.120, 20% | +0.055, 26% | −0.005, 38% | +0.061, 32% |
| Nowcast, d | 2 | 0.827, 0.829, 0.826, 0.823 | −0.006, 42% | −0.008, 46% | −0.004, 51% | −0.002, 53% |
| Nowcast, d | 3 | 0.984, 0.984, 0.985, 0.991 | +0.012, 29% | +0.012, 38% | +0.002, 40% | +0.002, 47% |
| Nowcast, d | 4 | 1.122, 1.119, 1.119, 1.131 | +0.020, 26% | +0.028, 37% | +0.001, 44% | −0.007, 44% |

**The 2021–2022 window.** Exposure MSE (pp²) at each decision date of the window, primary target, lag 3, full panel. The portfolio error, the exposure-weighted mean of prediction minus outcome, is in brackets.

| Decision date | Carry-forward | Ridge | Ridge + system | Boosting |
| --- | ---: | ---: | ---: | ---: |
| 2021-09-30 | 0.564 (+0.37) | 1.004 (+0.69) | 0.903 (+0.61) | 0.839 (+0.59) |
| 2021-10-31 | 0.627 (−0.03) | 0.907 (+0.24) | 0.880 (+0.20) | 0.661 (+0.14) |
| 2021-11-30 | 0.743 (+0.15) | 1.196 (+0.45) | 1.108 (+0.37) | 1.285 (+0.38) |
| 2021-12-31 | 0.603 (+0.48) | 1.050 (+0.79) | 0.968 (+0.75) | 1.186 (+0.80) |
| 2022-01-31 | 1.147 (+0.67) | 1.426 (+0.91) | 1.368 (+0.89) | 1.264 (+0.74) |
| 2022-02-28 | 0.895 (+0.60) | 1.184 (+0.84) | 1.138 (+0.82) | 1.142 (+0.79) |

Summed over the six dates, the excess over carry-forward is, at lags 2, 3 and 4 on the full panel:

| Model | Lag 2 | Lag 3 | Lag 4 |
| --- | ---: | ---: | ---: |
| Ridge | 1.24 | 2.19 | 2.60 |
| Ridge + system | 0.94 | 1.79 | 2.23 |
| Boosting | 0.51 | 1.80 | 4.90 |

**What the models used.** On the primary target at lag 3, full panel, validation kept carry-forward on 26 of the 89 dates with enough history. On the other 63 it used a median of 10 trees: depth 1 on 23 dates, depth 2 on 10 and depth 3 on 30. Measured by total split gain over all final models, the current ratio carries 28%, the pymes indicator 14% and the three-month-and-older share 10%. The two system changes carry 9% together. On the nowcast at lag 3 they carry 19%. At the last primary fit (2026-06-30) the choice was depth 1, rate 0.2, 149 trees.

**Sensitivity to the minimum leaf weight.** Same configuration, with the leaf floor halved and doubled:

| Minimum leaf weight | Exposure RMSE (pp) | Portfolio RMSE (pp) | Shortfall, exposure (pp) | Window excess (pp²) |
| ---: | ---: | ---: | ---: | ---: |
| 0.5 | 1.344 | 0.483 | 0.363 | 1.72 |
| 1 (used) | 1.347 | 0.486 | 0.361 | 1.80 |
| 2 | 1.342 | 0.484 | 0.361 | 1.21 |

No setting reaches carry-forward's 1.329. The conclusion does not depend on this choice.

**Reading the results.**

- **Boosting does not beat carry-forward on the primary target, nor ridge.** At lag 3 its exposure RMSE is 1.347, against 1.329 for carry-forward and 1.339 for ridge, and it is behind both at every lag. Its best result is the nowcast at lag 2, where it is the lowest of the four models (0.823 against 0.827), with a mean paired difference of only −0.006 pp².
- **It does not win in the 2021–2022 window either.** At lag 3 it is worse than carry-forward on all six dates, as ridge was. It loses less than ridge on four of the six, and its total excess is lower at lag 2 (0.51 against 1.24). At lag 4 it loses about twice as much (4.90 against 2.60). Its portfolio error is positive on every window date: it, too, predicted rises that did not happen.
- **A regime reversal.** The tree ensemble still overpredicted in late 2021. Flat predictions beyond the outer split thresholds give no protection against a reversal in the relation between a feature and the outcome.
- **It is the most conservative model.** It has the highest mean portfolio error (+0.098) and the lowest exposure shortfall (0.361 against 0.387). Overprediction can reduce exposure to a breach and can also constrain margin. The relative cost is a question for the allocation backtest. The shortfall improvement over ridge is only 0.003 points.
- **System changes help ridge a little on the primary target.** Ridge + system beats plain ridge in the paired comparison at every lag (mean −0.005 to −0.006 pp², better on 38–47% of dates), and lowers its window excess from 2.19 to 1.79 at lag 3. That is not enough to beat carry-forward: at lag 2 the two tie (1.2312 against 1.2313), and at lags 3 and 4 carry-forward is still ahead. On the nowcast the effect is mixed. Boosting gives the system changes 9% of its split gain on the primary target and 19% on the nowcast.

**Did the additional information help boosting?** For the primary three-month forecast with an assumed three-month release lag, we refit both versions on the full panel, retuning depth, rate and tree count in each version. The two fits use the same 8,206 eligible training examples across origins and score the same 7,085 pairs on 103 decision dates. With the system features, exposure RMSE fell from 1.3495 to 1.3465 points and portfolio RMSE fell from 0.4971 to 0.4865. The system features also helped direct ridge (1.3391 to 1.3370 exposure RMSE). Carry-forward still had the smallest exposure RMSE, 1.3286.

For boosting, the system features improved exposure MSE on 23 dates, tied on 54 and worsened it on 26. They helped on all six dates from September 2021 to February 2022. The mean difference was −0.0079 pp² over all dates and approximately +0.0072 pp² over the other 97 dates. This is a descriptive comparison on overlapping windows, under the assumed publication lag. Reproduce it with `python3 scripts/boosting.py "$snapshot" --primary-ablation`. [Paired feature experiment](../boosting-system-ablation.json)

**Limits of the evidence.** The decision dates overlap in their target windows and are not independent. The win shares are descriptive, not significance tests. The grids of depth, rate and trees are small, and a larger search could find a better model. It could also find one that fits the validation months by chance. All values come from the December 2026 vintage.

**What this suggests next.** Two learned models with different shapes lose to carry-forward at the primary horizon and lose in the same months. A different model shape is not the open question. The open question is the target. Forecasting the overdue balance $A$ and the gross balance $G$ separately, the next milestone, tests whether the problem is in the numerator, the denominator or their ratio. Lesson 2 found that most of the squared error comes from changes in overdue pesos.

## Check your understanding

1. Continue the example of section 6 with a second tree of depth 1 and $\nu = 0.5$. Which split does it choose, what are its two steps, and what is the weighted squared error afterwards?
2. Why does boosting start from $F_0 = 0$ rather than from the weighted mean change of the training rows?
3. A model uses only depth-1 trees. Show that it is a sum of functions of one feature each. Which effects can it not represent?
4. Why must the candidate thresholds come from the fitting months only?

**Solutions.** (1) The residuals are $(-0.5, -0.5, 0, 2)$, so $G = 0.25$ and $G^2/W = 0.0625$. The sums $G_L^2/W_L + G_R^2/W_R$ are $0.25$ for $x \le 1$, $0.625$ for $x \le 2$ and $1.083$ for $x \le 3$, so the tree splits at $x \le 3$. Its leaf means are $-0.25/0.75 = -\tfrac13$ and $0.5/0.25 = 2$, and the steps are $-\tfrac16$ and $+1$. The error falls by $0.75 \times 1.083 = 0.8125$, from $1.125$ to $0.3125$. Directly: the residuals become $(-\tfrac13, -\tfrac13, \tfrac16, 1)$ and $\tfrac14(\tfrac19 + \tfrac19 + \tfrac1{36} + 1) = 0.3125$. (2) Zero is carry-forward, the baseline every model must beat. Starting from the mean change would build in the average historical drift, which is the same choice ridge avoids by penalizing its intercept. A first tree can still learn a constant shift if validation supports it. (3) Each tree is a step function of the single feature it splits on. Grouping the trees by feature gives $F(x) = \sum_j f_j(x_j)$. It cannot represent interactions, for example a pymes effect that depends on the system change. (4) Thresholds placed at quantiles of later data would reveal how the features were distributed in months the model is not allowed to see. The labels would not leak, but the candidate splits would depend on the future.
