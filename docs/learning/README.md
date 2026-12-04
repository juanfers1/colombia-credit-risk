# Learning guide

Start with [From an outstanding balance to a portfolio decision](01-balances-to-decisions.md). It assumes elementary probability, algebra and functions. It introduces the financial vocabulary it uses. Work through the questions before reading the answers.

| Stage | Question to master | Evidence of understanding |
| --- | --- | --- |
| Measurement | What does one peso of exposure represent? How do overdue balances aggregate across banks and segments? | Derive the ratio of sums, reproduce a matching published ratio, and document its scope, units and denominator. |
| Forecasting | What quantity are we predicting? What could an analyst know when issuing the forecast? | Specify the information set, derive the optimal predictor for the chosen loss, and compare carry-forward with learned models in rolling time splits. |
| Decision under risk | Which future rates enter the optimization? What happens if the risk budget changes or the scenario is wrong? | Write the feasible set, derive a small solution by hand, examine binding constraints and interpret dual values with units. Compare policy outcomes on unseen dates. |
| Language interface | How do we know the assistant interpreted the requested change and explained the computed result faithfully? | Define the schema, allowed parameter changes and attribution criteria. Evaluate against examples with known solver inputs, outputs and dated source passages. |

The first lesson is available now, followed by [Scoring a forecast you could actually have made](02-forecast-evaluation.md), which fixes the forecast horizon and scores the carry-forward baseline. [Ridge regression: learning a correction to carry-forward](03-ridge-regression.md) fits the first learned model and compares it on the same pairs. [Gradient boosting: trees that correct carry-forward step by step](04-gradient-boosting.md) adds regression trees, boosting and system-wide features, and compares all three models in the 2021–2022 window. [Forecasting overdue and gross balances separately](05-component-forecasts.md) derives the combined ratio and tests whether a dated choice of components improves on carry-forward. The rows above specify what each subsequent implementation must teach. The order and status of implementation live in [the handoff](../../HANDOFF.md).
