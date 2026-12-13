# What the project has found

**Question.** Does a three-month forecast of commercial arrears improve how a hypothetical Colombian commercial loan portfolio is split between corporativo, empresarial and pymes? Arrears are overdue pesos as a percentage of gross loans, from public SFC reports. Each plan maximizes modeled quarterly margin subject to a cap on forecast arrears. It is scored on the arrears published three months later.

Short answer: no learned forecast beats assuming arrears stay where they are. What changes outcomes is how much caution is added to the forecast.

## 1. No model forecasts arrears better than carry-forward

Carry-forward predicts that each bank–segment ratio stays at its last published value. Exposure-weighted RMSE (root mean squared error, in percentage points) three months ahead at a three-month publication lag, on the full panel:

| Model | RMSE (pp) |
| --- | ---: |
| Carry-forward | 1.329 |
| Ridge regression | 1.339 |
| Gradient boosting | 1.347 |

The ranking stays the same in the following tests. Evidence: [lessons 2–6](learning/README.md) and [lesson 12](learning/12-macro-predictors.md).
- Forecasting overdue and gross balances separately.
- Scoring on the values first published.
- Adding the policy rate and DANE's activity index.

## 2. Caution, not forecast skill, reduces breaches

A breach is a plan whose realized arrears exceed the cap. Over 45 monthly decisions (October 2022 to June 2026), with the cap at the 75th percentile of the system's monthly commercial arrears ratio over every month public at the decision ([lesson 7](learning/07-calibration.md)):

| Policy | Breaches of 45 | Mean quarterly margin (pp) |
| --- | ---: | ---: |
| Carry-forward | 29 | 1.6523 |
| Gradient boosting | 25 | 1.6496 |
| Carry-forward + median of its past errors | 25 | 1.6494 |
| Carry-forward + 75th percentile of its past errors | 11 | 1.6231 |
| Carry-forward + 90th percentile of its past errors | 2 | 1.5942 |
| Perfect foresight (knows the outcome) | 0 | 1.6442 |

Each buffer uses only errors already published at the decision date. The table shows two results:
- Boosting's advantage over carry-forward is matched by a constant bias correction.
- The 90th-percentile buffer removes 27 of carry-forward's 29 breaches for 0.058 pp of quarterly margin. The paired Newey–West standard errors are 0.11 for the breach-rate difference of −0.60 and 0.0047 pp for the margin difference.

The 0.050 pp between that buffer and perfect foresight is the most a better forecast could recover here. The choice that matters is the committee's risk appetite. Evidence: [lesson 9](learning/09-buffered-benchmark.md); the table is from `docs/allocations-matched-2026-12-07.json`.

**Limits.** All 45 decisions fall in one credit cycle, and their three-month outcomes overlap. Public data cannot extend the test before 2015 ([lesson 10](learning/10-bridging-sources.md)).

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
