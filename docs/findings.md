# What the project has found

**Question.** Does a three-month forecast of commercial arrears improve how a hypothetical Colombian commercial loan portfolio is split between corporativo, empresarial and pymes? Arrears are overdue pesos as a percentage of gross loans, from public SFC reports. Each plan maximizes modeled quarterly margin subject to a cap on forecast arrears. It is scored on the arrears at the month-end three months after the decision, which the SFC publishes about three months after that.

Short answer: no learned forecast is reliably better than assuming arrears stay where they are. What changes outcomes is how much room each plan leaves under the cap. Optimizing moves much of the book toward higher-margin segments and uses that room. Keeping the current mix never breached at the 75th-percentile cap.

## 1. No model forecasts arrears reliably better than carry-forward

Carry-forward predicts that each bank–segment ratio stays at its last published value. Exposure-weighted RMSE (root mean squared error, in percentage points) three months ahead at a three-month publication lag, on the full panel, over the same 103 decision dates:

| Model | RMSE (pp) | Chosen in advance? |
| --- | ---: | --- |
| Gross only (overdue pesos carried forward, gross balance forecast) | 1.324 | No: picked after seeing results |
| Ridge with the policy rate and activity index | 1.328 | Yes, against ridge without them |
| Carry-forward | 1.329 | Baseline |
| Ridge regression | 1.339 | Yes |
| Gradient boosting | 1.347 | Yes |

Two variants come out slightly ahead of carry-forward, by 0.0116 and 0.0025 pp² of mean squared error per date. Gross only wins on 51 of 103 dates. Neither was the model the project set out to test against carry-forward. The selector that chooses among the component forecasts at each date, using only past data, trails carry-forward. On the 45 allocation dates, both of these variants breach the cap more often than carry-forward (35 and 31 against 29). The models chosen in advance keep the same ranking in all of these tests:
- forecasting overdue and gross balances separately;
- scoring on the values first published;
- adding the policy rate and DANE's activity index.

Evidence: [lessons 2–6](learning/README.md) and [lesson 12](learning/12-macro-predictors.md); `docs/components-2026-12-03.json` and `docs/macro-predictors-2026-12-07.json`; the breach counts are from `docs/allocations-matched-2026-12-07.json` and `docs/macro-allocation-2026-12-07.json`.

## 2. Room under the cap, not forecast skill, decides breaches

A breach is a plan whose realized arrears exceed the cap. Over 45 monthly decisions (October 2022 to June 2026), with the cap at the 75th percentile of the system's monthly commercial arrears ratio over every month public at the decision ([lesson 7](learning/07-calibration.md)):

| Policy | Breaches of 45 | Mean quarterly margin (pp) |
| --- | ---: | ---: |
| Keep the latest published system mix (no optimization) | 0 | 1.5542 |
| Carry-forward | 29 | 1.6523 |
| Gradient boosting | 25 | 1.6496 |
| Carry-forward + median of its past errors | 25 | 1.6494 |
| Carry-forward + 75th percentile of its past errors | 11 | 1.6231 |
| Carry-forward + 90th percentile of its past errors | 2 | 1.5942 |
| Perfect foresight (knows the outcome) | 0 | 1.6442 |

Each buffer uses only errors already published at the decision date. The table shows three results:
- **Optimizing creates the breaches.** Every optimized plan moves the book toward the higher-margin segments until its forecast reaches the cap; carry-forward moves on average 49% of the book away from the current mix. A plan sitting exactly on the cap breaches whenever its forecast was too low on its own mix, by any amount: 44 of carry-forward's 45 plans sit on the cap. The current mix never came within 0.66 pp of the cap, so it never breached. Optimizing earns 0.098 pp more per quarter than keeping it, for 29 breaches.
- **Boosting's advantage over carry-forward is matched by a common shift re-estimated each month** from carry-forward's past errors. The shift is the same for all three segments but varies over time, from −0.015 to +0.106 pp. Frozen at its first value, it breaches 27 times instead of 25.
- **The 90th-percentile buffer removes 27 of carry-forward's 29 breaches for 0.058 pp of quarterly margin.** The paired Newey–West standard errors are 0.11 for the breach-rate difference of −0.60 and 0.0047 pp for the margin difference. It still earns 0.040 pp more than keeping the current mix, for 2 breaches.

The 0.050 pp between that buffer and perfect foresight is the most a better forecast could add without any breach. The choices that matter are the committee's risk appetite and how far the book may move in a month. Evidence: [lesson 9](learning/09-buffered-benchmark.md), sections 5 and 8; the table is from `docs/allocations-matched-2026-12-07.json` and `docs/passive-2026-12-13.json`.

**Limits.**
- All 45 decisions fall in one credit cycle, and their three-month outcomes overlap. Public data cannot extend the test before 2015 ([lesson 10](learning/10-bridging-sources.md)).
- The simulation lets the whole book move every month, which a real bank cannot do. Limiting each month's move to the pace a bank's own mix reached in one month in ten (1.9% of the book) cuts carry-forward's breaches from 29 to 21; the 90th-percentile buffer then breaches 0 times ([lesson 9, section 9](learning/09-buffered-benchmark.md#9-a-book-that-can-only-move-so-fast); `docs/mobility-2026-12-13.json`). At that pace, even a planner who knew every outcome could earn at most 0.037 pp a quarter more than holding the first published mix without breaching ([section 10](learning/09-buffered-benchmark.md#10-what-planning-ahead-is-worth)).
- The primary margins charge the same expected loss to every segment, so only lending rates separate them ([lesson 7](learning/07-calibration.md)). Charging each segment a loss scaled by its own arrears, an option the calibration already computes, changes the table. Carry-forward, boosting, the median buffer and the 90th-percentile buffer then breach 7, 2, 3 and 1 times, and 27 of carry-forward's 45 plans hold only corporativo. Carry-forward still breaches most and the 90th-percentile buffer least, but the size of every effect changes, and boosting moves ahead of the median buffer.

## 3. The rule-based assistant is faithful, but it understands only the phrasing it was written for

The rule-based assistant reruns the solver and cites dated SFC sources. Every number it prints comes from the solver.
- It interprets all 30 questions written with its rules.
- Of 20 questions from a second author, it interprets 9 correctly.
- On 9 others it answers a different question without saying so, and every check of its numbers still passes.

Evidence: [lesson 11](learning/11-spanish-assistant.md) and [lesson 13](learning/13-llm-evaluation.md).

## 4. A language model understands new phrasing far better, but explains less reliably

One recorded run of a local model, Qwen4-35B-A3B at reasoning effort `low`, went through the same validation, solver and checks. `end_to_end` counts the questions answered as asked: the right interpretation and, if answered, a text whose every number and citation checks out.

| Questions | Language model | Rules | Exact sign test on the discordant questions |
| --- | ---: | ---: | --- |
| Second author (20) | 18 | 9 | 9 favor the model, 0 the rules: $p = 0.0039$ |
| The project's own (30) | 21 | 30 | 9 favor the rules, 0 the model; not significant within either split (5 and 4 questions) |

- **Interpretation.** The model interpreted all 20 of the second author's questions correctly. It answered no question as a different one there, against the rules' 9. On the project's own questions it did so twice, both on «¿se superó el límite?», which it read as asking for the allocation rather than the outcome.
- **Explanation.** In 10 of its 30 texts the model wrote something the checks could not verify. One was an invented recommendation with an invented 0,10-point buffer. Two cited a dataset identifier that does not exist. The others had claims at the wrong key, or segment codes and percentiles the text check reads as numbers.

**Combining them.** When the model only interprets and the rules write the explanation, the pipeline answers all 20 of the second author's questions as asked. That beats the rules alone on 11 questions and loses on none ($p = 0.00098$). On the project's own 30 it answers 28 as asked, losing only the model's two silent wrong answers. A short proof predicted these counts before they were computed: the rule phraser passes every check on every expected scenario, so the combination answers as asked exactly when the model interprets correctly ([lesson 13, section 8](learning/13-llm-evaluation.md#8-the-model-interprets-the-rules-phrase)).

The rules were written on the project's own questions, so only the second author's set measures transfer. It is one model, one run and twenty questions from one other author, itself a language model. Evidence: [lesson 13, section 7](learning/13-llm-evaluation.md#7-the-first-recorded-run-qwen4-against-the-rules); the run is `docs/llm-run-2026-12-12.json` and its scoring `docs/llm-eval-2026-12-12.json`.
