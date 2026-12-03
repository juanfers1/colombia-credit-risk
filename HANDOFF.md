# Project handoff

## Current state

The repository and provider-neutral workflow are set up. The public-data feasibility check is recorded in [docs/data.md](docs/data.md). The coverage script reconstructs the bank–segment–month keys and counts valid calendar pairs. Offline tests cover month arithmetic, missing observations and duplicate keys. The initial feasibility counts came from direct public API queries. The later snapshot and the archived releases differ for some observations.

The [first lesson](docs/learning/01-balances-to-decisions.md) derives the portfolio arrears ratio, the squared-error forecast target and a two-segment allocation. The [archive decomposition](docs/data.md#isolating-the-difference-between-releases) explains the six published comparisons.

## Next — build the dated modeling table

The [audit and two-date external reconciliation](docs/data.md) and [worked numerator/denominator split](docs/learning/01-balances-to-decisions.md) are complete. Exact decimal arithmetic and the source vintage matter. A clean checkout includes the compressed snapshot and both original workbooks. The README commands replay the full manifest and the six comparisons offline. Twelve tests pass. The workbook bank sums reproduce all six published rates. Substituting bank 23 alone accounts for the later gaps to numerical precision. The reporting reason for the changed inputs is undocumented.

**Start here.** Use the saved snapshot or the reproduction commands in docs/data.md. Build a sorted bank–segment–month table with G, C, both overdue numerators, borrower count, the three-month-and-older balance, the reconciliation gap in pesos and basis points, and validity flags. Keep source fields and cases with unusable measurements traceable.

**Done when**

- Cite the applicable SFC reporting instructions for the commercial segments and bucket boundaries. Distinguish source labels from any sales-size or day-count definition.
- Document the primary target and sensitivity measure. Retain exceptions to bucket equality and state how they enter training. Compare coverage of the full and balanced panels.
- Record feature availability and label release dates, or an explicit conservative availability assumption with sensitivity checks. Avoid claiming real-time validation from later-revised data.
- Demonstrate an exact three-calendar-month label join, an excluded observation and a missing period in tests. Update the measurement lesson and record the regeneration command and digest.

## Following milestones

1. **Forecast.** Implement carry-forward first, then regularized regression and gradient boosting. Use expanding calendar splits with a three-month label-maturity gap and publication lags. Report equal-pair and origin-exposure-weighted error, underprediction, and numerator/denominator attribution on the same dates. Compare direct ratio forecasts with separate balance forecasts.
2. **Optimize.** Fix a synthetic starting mix, margins, scenario coefficients and concentration bounds. Compare forecast-driven and carry-forward allocations using realized arrears, breach frequency and modeled margin. Document infeasibility and the binding limits. Flag changes in compliance under a frozen-denominator sensitivity and explain its limits as a counterfactual.
3. **Explain in Spanish.** Translate a committee question into a validated scenario, call the solver, and ground the explanation in its results and dated public reports. Test numbers, parameter changes and citations against fixtures.
4. **Demonstrate.** Publish a reproducible local demo with a risk-limit versus margin chart and both allocation policies.

## Verification and blockers

Run `python3 -m unittest discover -s tests -v` from the checkout. The networked coverage command needs access to datos.gov.co. No model weights, API keys, private data or previous chat history are required for the next task.
