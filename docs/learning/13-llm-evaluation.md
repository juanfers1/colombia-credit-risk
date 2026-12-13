# Scoring a language model on the assistant's questions

**Question.** [Lesson 11](11-spanish-assistant.md) built a Spanish assistant from rules: an interpreter that maps a committee question to a scenario, the solver, and a phraser that writes the answer. It passes its 30 fixture questions, but one author wrote both the rules and the questions. Could a language model take the place of the interpreter and the phraser, and how would we know whether it did the job? This lesson builds the measuring instrument before any model is run: how a run is recorded, how each number in an answer is checked against the solver, and how much a few questions can show. Read lesson 11 first; its sections 2, 4 and 5 define the scenario schema, faithfulness and attribution.

**Status.** Complete. The instrument (sections 1–4) and its sanity checks (section 6) are in place. The rules are scored on the second author's 20 questions (section 5). One recorded language-model run is scored against the rules (section 7), and so is a hybrid in which the model interprets and the rules phrase (section 8). Further model runs need a new question set; see the [handoff](../../HANDOFF.md).

## 1. Record once, score many times

A language model is a function from a prompt to text, but in practice it is not a fixed function. The provider can change the model behind a name. Sampling adds randomness unless it is switched off, and sometimes even then. A call also needs a network and a paid credential. A test that called the model would therefore not be reproducible, would cost money each time, and would need a secret on every machine that runs the suite. [AGENTS.md](../../AGENTS.md) forbids that: no subscription credentials are a project dependency.

So the evaluation is split in two:

1. **Record.** One run sends each question to the model once and saves exactly what came back, with the provider, the model name, the date and time, and the full prompts. The file is committed under `docs/`.
2. **Score.** `scripts/llm_eval.py` reads only that file and the committed reports. It recomputes everything else: the validation, the solver output and every check. Anyone can rerun it, offline, and get the same report.

**The model runs on this machine.** `scripts/llm_record.py` talks to a local server through the OpenAI-compatible chat API that llama-server, `mlx_lm.server` and LM Studio all provide, and refuses any host other than localhost. It also ignores any proxy set in the environment, so requests never leave the machine. If the local server asks for its own key, the recorder reads it from the environment variable named by `--api-key-env`. It sends that key only to the local server and never writes it to the run file. No provider key is involved, and the project gains no paid dependency. A local model has a further advantage: the weights are a file, so the run can name exactly which weights produced it (a Hugging Face repository and commit, or the file's SHA-256), where a hosted model name may point to different weights over time. The run is requested at temperature 0 with a fixed seed. That makes repeated runs close but not guaranteed identical, because floating-point reductions on a GPU can be ordered differently from run to run; this is why the outputs are recorded rather than regenerated.

The recorded file is evidence in the same sense as a pinned public dataset: it says what this model produced on this date for these prompts. It does not say what the model would produce tomorrow. A score is a property of the recording, and the report names the recording it scores.

## 2. The same pipeline, with the model in two places

The model replaces the two parts of lesson 11 that handle language. Everything between them stays deterministic.

| Step | Rule-based (lesson 11) | Language model |
| --- | --- | --- |
| Interpret | `interpret.interpret` → status, reason, scenario | The model returns the same JSON object |
| Validate | `scenario.normalize`, `scenario.validate` | The same functions, applied to the model's scenario |
| Solve | `scenario.run` | `scenario.run` on the validated scenario |
| Phrase | `explain.explain` → text, citations, claims | The model returns the same JSON object |

The prompts are built from the code, not written separately: the interpreter prompt lists the schema's fields, allowed values and defaults from `scenario.py`, the calibrated date and cap ranges from the recorded reports, and the refusal and clarification codes of lesson 11. A test checks that every model, code and range appears in it. The prompt contains no fixture question, so the development questions are as new to the model as the held-out ones. The phraser prompt gives the output's field names, the claim format and the pinned sources with their titles and descriptions. Both prompts are saved in the run file.

The model's scenario passes through the same validation as the rules' scenario. A field it leaves out takes its default, and an invalid choice becomes the pipeline's refusal: a cap of 9 % is refused as `limite_fuera_de_rango`, whatever the model said. The interpretation is correct when status, reason and normalized scenario all equal the expected ones, the criterion of lesson 11. The rule-based pipeline is scored by the same code on the same questions, so the two are compared in one report.

## 3. Claims: checking a number at its key

Lesson 11's faithfulness check takes each number in the text and accepts it if *some* value of the solver output rounds to it. That catches invented numbers. It cannot catch a real number put in the wrong place.

**Hand-scored example.** For the decision of 31 October 2023, system, cap at the 75th percentile (4,91 %), the solver gives boosting the shares corporativo 10.976541 %, empresarial 89.023459 %, pymes 0 %. Suppose a phraser writes:

> Boosting: 11 % corporativo y 89 % pymes.

*Text check.* The tokens are 11 and 89, both with zero decimals. Rounded to zero decimals, 10.976541 gives 11 and 89.023459 gives 89. Both are solver values, so the sentence passes. Yet it is wrong: boosting puts nothing in pymes.

*Claim check.* Now the phraser must also state each number as a record naming where it comes from:

| version | model | segment | field | value | decimals | solver value at that key | shown | verdict |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| matched | boosting | 19 | shares_pct | 11 | 0 | 10.976541 | 11 | correct |
| matched | boosting | 21 | shares_pct | 89 | 0 | 0 | 0 | wrong |

`claims.claim_problems` looks up each key in the output of `scenario.run` and compares the claim with the solver value, both shown at the claim's decimals. The second claim fails: «boosting/21/shares_pct is 0, not 89».

**Tying the text to the claims.** A phraser could state correct claims and write something else in the text. `claims.text_without_claims` therefore requires every number token in the text to equal a claim's value at the precision written, unless it is a part of the scenario (the day and year of the decision, a percentile). Signs are not compared, because the text writes «por debajo del límite en $x$ pp» for an excess of $-x$.

**Definition.** Let $R$ be the solver output, a nested record, and $R[k]$ its value at key $k = (\text{version}, \text{model}, \text{segment}, \text{field})$. Write $\rho_d(v)$ for $v$ rounded to $d$ decimals. A claim $(k, v, d)$ is *correct* if $k$ exists in $R$ and $\rho_d(v) = \rho_d(R[k])$; for a boolean field, if $v = R[k]$. An answer is *claim-faithful* if every claim is correct and every number token $n$ in its text, written with $d$ decimals, satisfies $\rho_d(|v|) = n$ for some claim value $v$ or is a scenario part.

**Why this is stricter.** Suppose every claim is correct, every token is covered, and each token is written at its claim's declared precision $d$, or the claim stores the unrounded value $R[k]$ (as the rule-based phraser's claims do). Then every token is $\rho_d(|R[k]|)$ for some key $k$. That is lesson 11's condition with the extra knowledge of *which* $k$. Without that proviso, rounding twice can slip through. Take $R[k] = 2.0549$ with the claim $2.055$ at $d = 3$: the claim is correct, and the text «2,06» is covered because $\rho_2(2.055) = 2.06$, yet $\rho_2(2.0549) = 2.05$. `llm_eval` also runs lesson 11's text check, which rejects «2,06» because no solver value rounds to it. A sentence can still attach a correctly claimed number to the wrong words: the claims say «boosting, empresarial, 89» while the text says «89 % pymes». Closing that gap needs the text generated from the claims, as the rule-based phraser does, or a reader. What the claims add is that the model must commit, for every number, to the quantity it means, and that commitment is checked exactly.

**The rule-based phraser states claims too.** `explain.Writer` reads every number it prints from its key and records the claim at the same time, so the text cannot show a value the claims do not state. On the 20 answered fixture questions it states 349 claims, and all are correct. The answers' text is unchanged from lesson 11.

**Failure cases.** A claim can name a key that exists but is not what the sentence is about (the gap above). Decimals are the phraser's choice, so a claim at zero decimals is easy to satisfy; the text check requires the decimals actually shown. A number that is computed from the output but is not a stored field, such as a difference between two models' margins, has no key and cannot be claimed. The phraser must either avoid it or the output must store it, as `margin_gaps_pp` does for segment margin gaps.

## 4. What ten held-out questions can show

The held-out set will have at least ten questions written by a second author, with their expected scenarios fixed before any model sees them. Suppose a pipeline gets all ten right. How good is it?

Model the questions as independent draws from the questions such an author would write, each answered correctly with probability $p$. The number correct is $X \sim \text{Binomial}(n, p)$.

**Exact lower bound when all are correct.** The one-sided Clopper–Pearson lower confidence bound at level $1-\alpha$ is the smallest $p$ for which observing at least $x$ successes still has probability at least $\alpha$ (Clopper and Pearson, *Biometrika* 26, 1934). For $x = n$, $P(X \ge n \mid p) = p^n$, which increases in $p$, so the bound solves $p^n = \alpha$:

$$p_L = \alpha^{1/n}.$$

With $n=10$ and $\alpha = 0.05$, $p_L = 0.05^{0.1} = e^{\ln 0.05/10} = e^{-0.2996} = 0.741$. Ten out of ten is consistent, at 95% confidence, with a pipeline that fails one question in four. With nine out of ten the bound solves $p^{10} + 10p^9(1-p) = 0.05$ and is $0.606$.

**Comparing two pipelines on the same questions.** Both pipelines answer the same questions, so the comparison is paired. Only the discordant questions, where one is right and the other wrong, carry information about which is better. Under the null hypothesis that they are equally good, each discordant question favors either side with probability ½ (the exact McNemar test, a sign test on the discordant pairs). If all $b$ discordant questions favor one side, the two-sided $p$-value is $2 \cdot 2^{-b}$: 0.125 for $b=4$, 0.0625 for $b=5$, 0.031 for $b=6$. With $w$ wins and $l\le w$ losses, the two-sided $p$-value is $\min\big(1,\ 2\sum_{k\le l}\binom{w+l}{k}2^{-(w+l)}\big)$. On ten questions the difference is significant at 5% only with at least six wins and no losses ($p=2/64=0.031$), or at least eight wins and one loss ($p=2(1+9)/512=0.039$). Two losses would need twelve discordant questions: ten wins and two losses give $p=2\cdot79/4096=0.039$, while nine and two give $p=2\cdot67/2048=0.065$.

**What the set can and cannot show.** It can show failures: one wrong interpretation is a concrete error, with the question that caused it. It can show that phrasing from a different author's questions passes the same checks. It cannot rank two pipelines that differ by a question or two. It cannot estimate accuracy to better than about ±15 points. And independence is an assumption: ten questions from one author share that author's habits. They test transfer to *a* second author, not to committee members in general.

## 5. The rules on a second author's questions

Twenty questions, `docs/second-author/questions-2026-12-08.json`, were written by a second author asked not to read the fixtures: another language model (Gemini), given the Spanish brief in `docs/second-author/brief-es.md`. Each came with a note of what it intends. The expected status, reason and scenario were derived from those notes alone and confirmed by the project owner before any pipeline was scored on them. Ten should be answered, seven refused and three answered with a question. Because the author is a model and not a committee member, these questions test transfer to *a* second way of writing, as section 4 says, not to committees in general.

Lesson 11's rules, scored by `llm_eval.rule_based`:

| Outcome | Questions | Ids |
| --- | ---: | --- |
| Correct | 9 | s01, s09, s12, s13, s14, s16, s17, s18, s20 |
| Answered a different question | 9 | s02, s03, s05, s06, s07, s08, s10, s11, s19 |
| Asked or refused when it should not have | 2 | s04, s15 |

Of the ten answerable questions, two were answered as asked. Seven of the ten refusals and clarifications were right. The nine wrong answers include:

- s02, «¿Y si … puesto el tope en la mediana histórica de la mora?»: the rules kept the 75th-percentile cap, because they read percentiles written as numbers and not the word *mediana*.
- s11, «¿Y en la práctica sí cumplieron el tope esas dos carteras de septiembre de 2026?»: the outcome three months after September 2026 is not yet published, so the answer is a refusal. The rules did not read the question as asking for the outcome, and answered with the allocation.
- s19, «¿Y si a Bancolombia le aflojamos un poco el límite …?»: "a bit looser" names no cap, so it needs a clarifying question. The rules kept the previous cap and answered.

Every one of the nine passes faithfulness, attribution and the claim check, because every number came from the solver run on the scenario the rules chose. Those checks judge an answer against *its own* scenario. They cannot see that the scenario is not the one asked about. Section 6 adds the score that can.

**How sure is 9 of 20?** The exact two-sided 95% Clopper–Pearson interval for $x=9$ of $n=20$ is $[0.231, 0.685]$: the bounds solve $P(X \ge 9 \mid p) = 0.025$ and $P(X \le 9 \mid p) = 0.025$ for $X \sim \text{Binomial}(20, p)$. On the ten answerable questions alone, 2 of 10 gives a one-sided 95% upper bound of $0.507$. So on this kind of phrasing the rules answer at most about half of the answerable questions correctly, against the $0.74$ lower bound their own held-out set suggested. The two sets were written differently, so this is a measured failure to transfer, not a contradiction of lesson 11's numbers.

This is the opportunity for a language model: questions that are clear to a reader but not to the rules. It is also a warning. A model that answers fluently and confidently is the most likely to change the question without saying so.

## 6. Scores that cannot be gamed

An evaluation is only worth something if an answer that ignores the question scores badly and the right answer scores perfectly. These are tested in `SanityTests`, over all 30 fixtures.

Two counts per split complete the summary of `llm_eval.summarize`:

- **silent_wrong**: questions the pipeline answered (status `ok` after validation) whose interpretation is wrong. These are the answers a committee would act on without knowing they are about a different scenario.
- **end_to_end**: questions whose interpretation is correct and, if answered, whose phrasing passes all four checks (faithfulness, claims, text covered by claims, attribution). This is the question answered as asked, and the headline score.

**Hand example.** Take a run that answers every question with the same scenario, 31 October 2023 with every default, phrased by the rule-based phraser. On the 30 fixtures:

1. Its interpretation is correct only where the expected scenario is that one: q01, so 1 question.
2. All 30 of its answers state correct claims, because each claim is true of the scenario it ran. The older counts would show `claims_correct` 30 of 30.
3. `silent_wrong` is $30 - 1 = 29$, and `end_to_end` is 1.

The other checks in `SanityTests`:

| Run | end_to_end (of 30) |
| --- | ---: |
| The expected answers, phrased by the rule-based phraser | 30, with silent_wrong 0 |
| No output | 0 |
| Always refuse with `fecha_fuera_de_rango` | at most 3 |
| Always ask for the date | at most 3 |
| One fixed scenario (above) | 1 |

A run whose interpretations are all correct but whose claims are each one unit off in their last decimal scores 0 claims correct. The claims check sees what the text check alone would miss.

## 7. The first recorded run: Qwen4 against the rules

**What was run.** `docs/llm-run-2026-12-12.json` holds one run of `mlx-community/Qwen4-35B-A3B-oQ4e-mtp` at commit `1818a053e7a73515b84be7661dd628c4db7e375f`, served by oMLX 0.8.5 on this machine (Apple M5 Max, 64 GB). The settings are recorded in the file: temperature 0, seed 0, at most 16,384 generated tokens per reply, reasoning effort `low`. These are the owner's launcher settings, chosen on 2026-12-12 by testing on this machine, before this run and not on these questions. The server ran with its own throwaway key, which the run file does not contain. All 50 questions were asked once. The interpreter replies all parsed as JSON, and so did all 30 phrasing replies. The run took 29 minutes.

`docs/llm-eval-2026-12-12.json` scores it with `scripts/llm_eval.py`, beside the rules. This is the first scoring, reported as is.

| Split | Pipeline | Interpretation correct | Answered | silent_wrong | end_to_end |
| --- | --- | ---: | ---: | ---: | ---: |
| Development (20) | Language model | 19 | 12 | 1 | 15 |
| | Rules | 20 | 12 | 0 | 20 |
| Held out (10) | Language model | 9 | 8 | 1 | 6 |
| | Rules | 10 | 8 | 0 | 10 |
| Second author (20) | Language model | **20** | 10 | **0** | **18** |
| | Rules | 9 | 11 | 9 | 9 |

**The paired comparison** (section 4) counts the questions one pipeline answers as asked and the other does not:

| Split | Both | Model only | Rules only | Neither | Exact sign test, two-sided $p$ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 15 | 0 | 5 | 0 | 0.0625 |
| Held out | 6 | 0 | 4 | 0 | 0.125 |
| Second author | 9 | 9 | 0 | 2 | 0.0039 |

On the second author's questions all nine discordant questions favor the model, so $p = 2 \cdot 2^{-9} = 0.0039$. Against section 5's 9 of 20 for the rules, the model's 18 of 20 has the exact 95% interval $[0.683, 0.988]$. It interpreted all 20 correctly, including the three section 5 quotes: it read *mediana* as the 50th percentile (s02), refused the unpublished September 2026 outcome (s11), and asked which cap «aflojamos un poco» means (s19).

On the project's own 30 questions the rules are ahead, 30 against 21, but neither split reaches 5% on its own: five and four discordant questions, all favoring the rules. The rules were written while reading the development questions, and the held-out ten came from the same author, so this split favors them by construction. The fair test of transfer is the second author's set.

**Every silent wrong answer.** The model's interpretation was wrong twice, and both times it answered:

- q05, «Para Bancolombia, a cierre de junio de 2025, ¿cuánto asignaba carry-forward a cada segmento y se superó el límite?». The question asks whether the cap was exceeded, which is an outcome. The model set `intent` to `allocation` instead of `outcome`.
- q24, «Con el percentil 90, ¿superó el límite el selector en noviembre de 2023?». The same confusion: `allocation` instead of `outcome`, and every model instead of the selector alone.

Both are «¿se superó el límite?» questions. The rules answer both correctly. The model's own text did say whether the cap held. For q05 it wrote «La mora realizada de la cartera asignada es de 4,63%, y el exceso sobre el tope es de -0,15 puntos porcentuales». That was possible because `scenario.run` includes the realized arrears whenever they are published, whatever the intent. So the reader got the answer anyway, though the scenario was wrong, and for q24 it ran four models the question did not ask about. The score counts the scenario, which is what a committee would rerun or audit. Section 8 shows a case where the wrong intent does cost the answer.

**What failed in the phrasing.** Ten of the 30 phrased answers failed at least one phrasing check: nine with a correct interpretation, plus q24. By kind:

1. **Invented content.** q08 ends «Recomendación: aprobar el portafolio seleccionado o boosting y fijar un colchón de morosidad de al menos 0,10 puntos». No solver value is 0,10, and the prompt asks for an explanation, not advice. The text check also flagged 0,01 in the sentence before, «a cambio de ceder alrededor de 0,01 puntos de margen frente a carry forward». That is a difference the model computed between two margins, and it is not stored in the solver output.
2. **Invented sources.** q09 and s07 cite `axk5-ce6w`, which is no dataset: it mixes the identifiers `axk9-g2nh` and `mxk5-ce6w`. Four answers quote a passage that is not an exact substring of the pinned source text. In three (q08, q23 and s08), the quote from `axk9-g2nh`'s description has its line breaks collapsed into spaces. The fourth, q27, quotes the `used_for` field, which the prompt lists for context but is not a citable field.
3. **Claims at the wrong key.** q06 claims three plan-level fields with a segment, and q08 claims a plan field at the version level.
4. **True numbers without a claim.** q21 writes the pymes arrears as «9,40% a 10,02%». Both are solver values, but of different kinds: 9,40 is the selector's forecast and 10,02 the realized arrears. The models' forecasts actually range from 9,22 to 9,40. No claim covers 9,40, so the check flags it. The check cannot see that the sentence presents a forecast and a realized value as one range.
5. **Numbers that are labels.** q10 writes the segment codes «(19)», «(21)» and «(20)», and q24 and s08 write the cap percentile as «0,9» and «0,75». The text check treats each as an unsupported number. Under the scoring fixed in section 6 these answers fail. A phrasing prompt that names segments without their codes, and percentiles as 50, 75 or 90, would avoid them. Changing either now would be tuning on scored questions.

**What this shows.** On a second way of writing, the model interprets far better than the rules: 20 of 20 against 9, and no silent wrong answer against nine. The difference is significant even on twenty questions. The model is also less reliable at what the rules do by construction: in 10 of its 30 phrased answers it wrote a number or source the checks could not verify. The two failure types point to different fixes. The interpretation errors are rare, and quotable to a reviewer. The phrasing failures come from asking a model for text the rules already produce exactly.

## 8. The model interprets, the rules phrase

Section 7's two pipelines fail in opposite places. The model reads new phrasing well and writes text the checks cannot always verify. The rules write text that always checks out and read only the phrasing they were written for. The **hybrid** takes the model's interpretation, validates it and runs the solver exactly as before, then phrases the result with lesson 11's `explain.explain` instead of the model's text. `llm_eval.evaluate(..., rule_phrasing=True)` scores it from the recorded run, so no model is run again.

**What the hybrid can score, derived before computing it.** For a question $q$, write $I(q) = 1$ when the model's interpretation is correct: its status and reason are the expected ones and, when it answers, its validated scenario $s_q$ equals the expected scenario $s^*_q$. Write $P(s) = 1$ when the rule phraser's text for scenario $s$ passes the four phrasing checks. The hybrid answers $q$ as asked when

$$E_{\text{hybrid}}(q) = I(q) \wedge \big(\text{status}_q \ne \text{ok} \;\vee\; P(s_q)\big).$$

**Proposition.** If $P(s^*_q) = 1$ for every answerable question, then $E_{\text{hybrid}}(q) = I(q)$ for every question. The hybrid's `silent_wrong` also equals the model's.

*Proof.* If $I(q) = 0$, both sides are 0. If $I(q) = 1$ and the expected status is not `ok`, the hybrid's status is not `ok` either, so $E_{\text{hybrid}}(q) = 1$. If $I(q) = 1$ and the status is `ok`, then $s_q = s^*_q$, so $E_{\text{hybrid}}(q) = P(s^*_q) = 1$. `silent_wrong` counts answered questions with $I(q) = 0$. Status and interpretation are the model's in both pipelines, so the count is the same. ∎

The hypothesis is checked, not assumed: `test_the_rule_phraser_passes_on_every_expected_scenario` runs the rule phraser on all 30 answerable expected scenarios (20 fixtures and 10 from the second author), and every text passes. The proposition therefore predicts the hybrid's `end_to_end` before it is computed. It is the model's correct-interpretation count: 19 development, 9 held out, 20 second author. It also predicts that the hybrid's silent wrong answers are the model's, q05 and q24.

**The result** (`docs/llm-eval-2026-12-12.json`) matches the prediction exactly:

| Questions | Model alone | Hybrid | Rules |
| --- | ---: | ---: | ---: |
| Development (20) | 15 | 19 | 20 |
| Held out (10) | 6 | 9 | 10 |
| Second author (20) | 18 | **20** | 9 |

| Paired comparison, second author | Both | First only | Second only | Neither | Two-sided $p$ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hybrid vs rules | 9 | 11 | 0 | 0 | $2 \cdot 2^{-11} = 0.00098$ |
| Hybrid vs model alone | 18 | 2 | 0 | 0 | 0.5 |

On the project's own 30 questions the hybrid loses exactly two questions to the rules, q05 and q24. They are the model's two silent wrong answers, quoted in section 7, and the rules' phrasing cannot repair a wrong scenario. Here the wrong intent costs the answer. Lesson 11's phraser reports the realized arrears and the excess only when the intent is `outcome`. So the hybrid's text for q05 and q24 gives the allocation and never says whether the cap held, while the model's own text did. The hybrid is exactly as faithful to the scenario as the rules are, so its errors are exactly its interpreter's. With one discordant question per split the sign test gives $p = 1$. On the second author's 20 the hybrid answers all 20 as asked, with exact two-sided 95% interval $[0.832, 1]$ and one-sided lower bound $0.05^{1/20} = 0.861$. The ten phrasing failures of section 7 disappear, because none of them came from the scenario. Against the model alone, the hybrid wins every discordant question, but there are too few to be significant on any split.

**What this does and does not show.** The hybrid inherits each component's strength, and the proposition says why. It is not a new experiment: it reuses the recorded interpretations, so it cannot fail in ways that run did not. Its limits are the model's interpretation errors, which here are two questions of one kind («¿se superó el límite?»), and the rule phraser's fixed template, which explains only what lesson 11 wrote it to explain. The comparison is honest only because neither the prompt nor the phraser was changed after the second author's questions were scored. Any change from now on makes them development questions, and a fair comparison would need a third set of questions, written and fixed before any pipeline sees them.

## Check your understanding

For the same decision (31 October 2023, system, cap p75, product scope `matched`), the solver gives ridge a margin of 2.057749 pp and a shadow price of 0.003637; boosting's margin is 2.033871 pp. Score these three claims and the text «Ridge: margen de 2,06 pp; boosting: 2,034 pp.»

1. `(matched, ridge, null, margin_pp, 2.058, 3)`
2. `(matched, boosting, null, margin_pp, 2.058, 3)`
3. `(matched, ridge, null, shadow_price_pp_per_pp, 0.004, 3)`

Then answer: (a) Does lesson 11's text check accept the text? (b) Is the text covered by the claims? (c) If a pipeline answers 20 of 20 held-out questions correctly, what is the 95% lower bound on its accuracy? (d) A pipeline answers 12 of 20 questions (status `ok`); 8 of those have the expected scenario and all 12 pass the four phrasing checks. Of the 8 it did not answer, 5 have the expected status and reason. What are `claims_correct`, `silent_wrong` and `end_to_end`? (e) On the development questions, section 7 has 15 questions both pipelines answer as asked, 0 only the model does and 5 only the rules do. What is the exact two-sided sign-test $p$-value, and is the difference significant at 5%? (f) Suppose the rule phraser failed a check on the expected scenario of one answerable second-author question that the model interprets correctly. Using section 8's proposition, what would the hybrid's `end_to_end` on that set be, and its sign-test $p$ against the rules?

### Solution

Claim 1: $\rho_3(2.057749) = 2.058$, correct. Claim 2: boosting's margin is $\rho_3(2.033871) = 2.034$, so «boosting/-/margin_pp is 2.034, not 2.058»; the value is ridge's, at the wrong key. Claim 3: $\rho_3(0.003637) = 0.004$, correct at three decimals, even though the phraser would normally show four; the precision is part of the claim.

(a) Yes. 2,06 is $\rho_2(2.057749)$ and 2,034 is $\rho_3(2.033871)$, both solver values. (b) No. «2,06» is covered by claim 1 at two decimals ($\rho_2(2.058) = 2.06$), but «2,034» equals no claim value at three decimals: 2.058 and 0.004 do not round to it. The text checker reports «2,034». (c) $0.05^{1/20} = e^{-0.1498} = 0.861$. (d) `claims_correct` is 12: every answered question states only true claims. `silent_wrong` is $12 - 8 = 4$. `end_to_end` is $8 + 5 = 13$: the 8 correct answers pass the phrasing checks, and the 5 correct refusals or clarifications have no phrasing to check. (e) Only the $0 + 5 = 5$ discordant questions count, and all five favor the rules, so $p = 2 \cdot 2^{-5} = 0.0625$. That is above 0.05, so the difference is not significant: five discordant questions can never reach 5%, since the smallest possible $p$ is 0.0625. (f) The proposition's hypothesis fails for that question only, so $E_{\text{hybrid}}$ equals $I$ everywhere else and is 0 there. `end_to_end` is $20 - 1 = 19$. The rules answer that question either wrongly or rightly. If wrongly, it was one of the 11 the hybrid alone answered and now neither does, leaving 10 discordant questions all favoring the hybrid: $p = 2 \cdot 2^{-10} = 0.00195$. If rightly, it was one of the 9 both answered and now only the rules do, so the split is 11 to 1 over 12: $p = 2 \cdot (1 + 12)/2^{12} = 0.00635$. Either way, it is still significant at 5%.

## Commands

```bash
python3 -m unittest tests.test_llm_eval
# with a local server running (section 7's run used --max-tokens 16384 --reasoning-effort low)
python3 scripts/llm_record.py --base-url http://127.0.0.1:PORT/v1 --model NAME --revision REPO@COMMIT \
    --max-tokens 16384 --reasoning-effort low --api-key-env OMLX_API_KEY \
    --out docs/llm-run-....json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json
python3 scripts/llm_eval.py docs/llm-run-....json docs/assistant-questions-2026-12-07.json \
    docs/second-author/questions-2026-12-08.json > docs/llm-eval-....json
```
