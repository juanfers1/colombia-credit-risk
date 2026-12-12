# Scoring a language model on the assistant's questions

**Question.** [Lesson 11](11-spanish-assistant.md) built a Spanish assistant from rules: an interpreter that maps a committee question to a scenario, the solver, and a phraser that writes the answer. It passes its 30 fixture questions, but one author wrote both the rules and the questions. Could a language model take the place of the interpreter and the phraser, and how would we know whether it did the job? This lesson builds the measuring instrument before any model is run: how a run is recorded, how each number in an answer is checked against the solver, and how much a few questions can show. Read lesson 11 first; its sections 2, 4 and 5 define the scenario schema, faithfulness and attribution.

**Status.** The instrument (sections 1–4), its sanity checks (section 6) and the second author's 20 questions are in place. The rule-based pipeline has been scored on those questions (section 5). The language-model run comes next ([handoff](../../HANDOFF.md#next--score-a-language-model-interpreter-and-phraser)).

## 1. Record once, score many times

A language model is a function from a prompt to text, but in practice it is not a fixed function. The provider can change the model behind a name. Sampling adds randomness unless it is switched off, and sometimes even then. A call also needs a network and a paid credential. A test that called the model would therefore not be reproducible, would cost money each time, and would need a secret on every machine that runs the suite. [AGENTS.md](../../AGENTS.md) forbids that: no subscription credentials are a project dependency.

So the evaluation is split in two:

1. **Record.** One run sends each question to the model once and saves exactly what came back, with the provider, the model name, the date and time, and the full prompts. The file is committed under `docs/`.
2. **Score.** `scripts/llm_eval.py` reads only that file and the committed reports. It recomputes everything else: the validation, the solver output and every check. Anyone can rerun it, offline, and get the same report.

**The model runs on this machine.** `scripts/llm_record.py` talks to a local server through the OpenAI-compatible chat API that llama-server, `mlx_lm.server` and LM Studio all provide, and refuses any host other than localhost. No key is sent, and the project gains no paid dependency. A local model has a further advantage: the weights are a file, so the run can name exactly which weights produced it (a Hugging Face repository and commit, or the file's SHA-256), where a hosted model name may point to different weights over time. The run is requested at temperature 0 with a fixed seed. That makes repeated runs close but not guaranteed identical, because floating-point reductions on a GPU can be ordered differently from run to run; this is why the outputs are recorded rather than regenerated.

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

**Why this is stricter.** If every claim is correct and every token is covered, every token is $\rho_d(|R[k]|)$ for some key $k$. That is lesson 11's condition with the extra knowledge of *which* $k$. A sentence can still attach a correctly claimed number to the wrong words: the claims say «boosting, empresarial, 89» while the text says «89 % pymes». Closing that gap needs the text generated from the claims, as the rule-based phraser does, or a reader. What the claims add is that the model must commit, for every number, to the quantity it means, and that commitment is checked exactly.

**The rule-based phraser states claims too.** `explain.Writer` reads every number it prints from its key and records the claim at the same time, so the text cannot show a value the claims do not state. On the 20 answered fixture questions it states 349 claims, and all are correct. The answers' text is unchanged from lesson 11.

**Failure cases.** A claim can name a key that exists but is not what the sentence is about (the gap above). Decimals are the phraser's choice, so a claim at zero decimals is easy to satisfy; the text check requires the decimals actually shown. A number that is computed from the output but is not a stored field, such as a difference between two models' margins, has no key and cannot be claimed. The phraser must either avoid it or the output must store it, as `margin_gaps_pp` does for segment margin gaps.

## 4. What ten held-out questions can show

The held-out set will have at least ten questions written by a second author, with their expected scenarios fixed before any model sees them. Suppose a pipeline gets all ten right. How good is it?

Model the questions as independent draws from the questions such an author would write, each answered correctly with probability $p$. The number correct is $X \sim \text{Binomial}(n, p)$.

**Exact lower bound when all are correct.** The one-sided Clopper–Pearson lower confidence bound at level $1-\alpha$ is the smallest $p$ for which observing at least $x$ successes still has probability at least $\alpha$ (Clopper and Pearson, *Biometrika* 26, 1934). For $x = n$, $P(X \ge n \mid p) = p^n$, which increases in $p$, so the bound solves $p^n = \alpha$:

$$p_L = \alpha^{1/n}.$$

With $n=10$ and $\alpha = 0.05$, $p_L = 0.05^{0.1} = e^{\ln 0.05/10} = e^{-0.2996} = 0.741$. Ten out of ten is consistent, at 95% confidence, with a pipeline that fails one question in four. With nine out of ten the bound solves $p^{10} + 10p^9(1-p) = 0.05$ and is $0.606$.

**Comparing two pipelines on the same questions.** Both pipelines answer the same questions, so the comparison is paired. Only the discordant questions, where one is right and the other wrong, carry information about which is better. Under the null hypothesis that they are equally good, each discordant question favors either side with probability ½ (the exact McNemar test, a sign test on the discordant pairs). If all $b$ discordant questions favor one side, the two-sided $p$-value is $2 \cdot 2^{-b}$: 0.125 for $b=4$, 0.0625 for $b=5$, 0.031 for $b=6$. On ten questions, one pipeline must win at least six that the other loses, and lose none, before the difference is significant at 5%.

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

## Check your understanding

For the same decision (31 October 2023, system, cap p75, product scope `matched`), the solver gives ridge a margin of 2.057749 pp and a shadow price of 0.003637; boosting's margin is 2.033871 pp. Score these three claims and the text «Ridge: margen de 2,06 pp; boosting: 2,034 pp.»

1. `(matched, ridge, null, margin_pp, 2.058, 3)`
2. `(matched, boosting, null, margin_pp, 2.058, 3)`
3. `(matched, ridge, null, shadow_price_pp_per_pp, 0.004, 3)`

Then answer: (a) Does lesson 11's text check accept the text? (b) Is the text covered by the claims? (c) If a pipeline answers 20 of 20 held-out questions correctly, what is the 95% lower bound on its accuracy? (d) A pipeline answers 12 of 20 questions (status `ok`); 8 of those have the expected scenario and all 12 pass the four phrasing checks. Of the 8 it did not answer, 5 have the expected status and reason. What are `claims_correct`, `silent_wrong` and `end_to_end`?

### Solution

Claim 1: $\rho_3(2.057749) = 2.058$, correct. Claim 2: boosting's margin is $\rho_3(2.033871) = 2.034$, so «boosting/-/margin_pp is 2.034, not 2.058»; the value is ridge's, at the wrong key. Claim 3: $\rho_3(0.003637) = 0.004$, correct at three decimals, even though the phraser would normally show four; the precision is part of the claim.

(a) Yes. 2,06 is $\rho_2(2.057749)$ and 2,034 is $\rho_3(2.033871)$, both solver values. (b) No. «2,06» is covered by claim 1 at two decimals ($\rho_2(2.058) = 2.06$), but «2,034» equals no claim value at three decimals: 2.058 and 0.004 do not round to it. The text checker reports «2,034». (c) $0.05^{1/20} = e^{-0.1498} = 0.861$. (d) `claims_correct` is 12: every answered question states only true claims. `silent_wrong` is $12 - 8 = 4$. `end_to_end` is $8 + 5 = 13$: the 8 correct answers pass the phrasing checks, and the 5 correct refusals or clarifications have no phrasing to check.

## Commands

```bash
python3 -m unittest tests.test_llm_eval
# with a local server running; the exact commands for the owner's model are in HANDOFF.md
python3 scripts/llm_record.py --base-url http://127.0.0.1:PORT/v1 --model NAME --revision REPO@COMMIT \
    --out docs/llm-run-....json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json
python3 scripts/llm_eval.py docs/llm-run-....json docs/assistant-questions-2026-12-07.json \
    docs/second-author/questions-2026-12-08.json > docs/llm-eval-....json
```
