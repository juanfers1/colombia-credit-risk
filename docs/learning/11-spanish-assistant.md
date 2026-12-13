# Explaining an allocation in Spanish: structured outputs, faithfulness and attribution

Lessons 7–9 produce a number for every question a credit committee might ask. Examples are a segment's share, the margin, whether the arrears cap binds, the shadow price and the realized breach. This lesson builds an assistant that answers such a question in Spanish without inventing anything. It also shows how to *check* that claim instead of trusting it. It assumes lesson 7 (margins and the cap), lesson 8 (plans and realized arrears) and the notion of a shadow price from [lesson 1, section 3](01-balances-to-decisions.md#3-make-one-decision-by-hand).

Every number in this lesson comes from [docs/assistant-eval-2026-12-07.json](../assistant-eval-2026-12-07.json). That file is regenerated from the two calibration reports and the two allocation reports. The code is in `scripts/scenario.py`, `scripts/interpret.py`, `scripts/explain.py` and `scripts/assistant_eval.py`. No language model is used.

## 1. Why a structured output sits in the middle

A language model asked "what did each model suggest in October 2023?" can produce a fluent paragraph. Nothing in that paragraph guarantees its numbers came from the solver. A **structured output** splits the work into two translations, with a machine-checkable object between them:

$$\text{question} \xrightarrow{\ \text{interpret}\ } \text{scenario (JSON)} \xrightarrow{\ \text{validate, run}\ } \text{solver output (JSON)} \xrightarrow{\ \text{explain}\ } \text{Spanish text + citations}.$$

- The **scenario** is a small record with a fixed set of fields, each with a finite set of allowed values. A program can check it field by field. It can be compared exactly with an expected scenario, and it can be refused with a reason.
- The **solver output** is computed by the same code that produced lessons 7–9's reports, from the scenario alone. It knows nothing about the question's wording.
- The **explanation** may only restate the solver output and cite public sources. Sections 4 and 5 turn "only restate" and "cite" into checks a program can run.

In this milestone both translations are rule-based: `interpret` uses keyword and pattern rules, and `explain` uses Spanish templates. A language model could later replace either one, as long as it produces the same JSON and passes the same checks. The fixtures in section 6 are the test it would have to pass. The middle step does not change: the scenario still goes through `validate` and `run`.

## 2. The scenario schema

The fields, their allowed values and defaults were fixed in [the handoff](../../HANDOFF.md) before the interpreter was written. A question that leaves a field unstated gets the default. A follow-up question inherits every field it does not mention from the previous scenario.

| Field | Meaning | Allowed values | Default |
| --- | --- | --- | --- |
| `intent` | What is asked | `allocation`, `outcome` (realized arrears three months later), `why_changed` (matched against all-products pricing) | `allocation` |
| `decision` | Month-end of the decision | Calibrated month-ends 2022-10-31 … 2026-09-30; outcomes known through 2026-06-30 | none: ask |
| `scope` | Whose portfolio | `system`, `bank_7` (Bancolombia) | `system` |
| `cap_quantile` / `cap_value_pct` | Arrears cap $c$ | Exactly one: quantile 0.5, 0.75 or 0.9, or a value in % within the recorded caps, 3.817188–5.507286 | quantile 0.75 |
| `models` | Forecasts $\hat r$ | Lesson 8's five, any subset, plus lesson 9's buffers | the five |
| `product_scope` | Which products price lending ([lesson 7](07-calibration.md)) | `matched`, `all_products` | `matched` |
| `mapping`, `funding`, `loss` | Calibration choices of lesson 7 | the recorded alternatives | primary |

`scenario.normalize` first checks the record itself. A field the schema does not name, such as `model` or `cap_value`, is refused with `campo_no_reconocido`; it is not dropped. A value of the wrong type, such as `"models": 42` or a cap written as the string `"4,8"`, is refused with `campo_mal_formado`. A field that is omitted, or set to `null`, takes its default. Then `scenario.validate` raises a `Refusal(code, message)` for any value outside the sets above:

| Code | When |
| --- | --- |
| `fecha_fuera_de_rango` | The date or year lies outside the calibrated decisions |
| `resultado_no_publicado` | `outcome` asked before the arrears three months later were published |
| `banco_no_calculado` | A bank other than Bancolombia |
| `configuracion_no_disponible_por_banco` | Bancolombia with a non-primary mapping, funding or loss (lesson 8 computed only the primary one) |
| `limite_fuera_de_rango` | A cap value outside the recorded range |
| `modelo_no_disponible` | A model with no recorded forecast, for example ARIMA, or a buffer quantile lesson 9 did not compute |
| `opcion_no_disponible` | A mapping, funding or loss basis that lesson 7 did not compute |
| `limite_ambiguo` | Both a cap quantile and a cap value (in a scenario JSON) |
| `campo_no_reconocido`, `campo_mal_formado` | A field the schema does not have, or a value of the wrong type |
| `fuera_de_alcance` | Not a question about the simulated allocations, for example investment advice |

**Omitted against stated.** A field the question does not mention takes its default, or the previous scenario's value in a follow-up. A choice the question *states* is used exactly as stated, or the assistant asks about it, or it refuses. A stated choice never becomes a default. The interpreter asks for clarification when the question:

| Code | When |
| --- | --- |
| `falta_fecha` | Gives no date, or only a year («¿Y en el año 2024?»), even in a follow-up |
| `fecha_no_es_cierre` | Gives a date that is not a month-end, such as 15/05/2024 |
| `varias_fechas` | Names more than one date |
| `limite_ambiguo` | Gives two caps, or a percentage that is not clearly the cap («¿más del 50 % a pymes?») |

**A refusal takes precedence over a clarification.** "What did the model suggest for Davivienda?" is refused even though it also lacks a date, because no date would make it answerable. The interpreter therefore validates everything except the date before asking for one.

A cap value keeps its sign however it is written: «-4,8 %», «− 4,8 %», «menos 4,8 %» or «4,8 % negativo» is refused as out of range instead of read as 4.8%. A comparison such as «menos de 4,8 %» or «por debajo de 4,8 %» does not state a cap, so it is asked about. A buffer is parsed together with its own percentile before the cap is read. In «usa el colchón del percentil 90 con un límite de mora de 4,8 %», the 90 belongs to the buffer and the 4,8 % is the cap. Every model label the assistant itself prints, such as «el colchón del cuantil p90», reads back as the same model with the cap the question asks for. A test checks that round trip for every label.

Why refuse instead of extrapolating? Outside the recorded range the solver has no calibrated inputs: no lending rate, no forecast and no realized arrears. Any answer would be a number this project never computed, which [the real-data principle](../../HANDOFF.md#real-data-principle) forbids. A refusal with a reason tells the reader what *is* available. For example: «Las decisiones calibradas son los cierres de mes del 31 de octubre de 2022 al 30 de septiembre de 2026.»

## 3. From scenario to numbers

`scenario.run` loads the margins $m_s$, the cap $c$, the forecasts $\hat r_s$ and the realized arrears $r_s$ recorded for that decision, scope and product scope. It then solves lesson 7's program with `calibration.solve`:

$$\max_x \sum_s x_s m_s \quad\text{s.t.}\quad \sum_s x_s = 1,\ x\ge 0,\ \sum_s x_s \hat r_s \le c,$$

over the segments $s\in\{19,20,21\}$ = corporativo, empresarial, pymes. For each model it returns the shares $x_s$ (`shares_pct`) and the margin $\sum_s x_s m_s$ (`margin_pp`, pp per quarter). It also returns whether the cap binds (`cap_binds`) and the shadow price (`shadow_price_pp_per_pp`). When the outcome is known, it adds the realized portfolio arrears $\sum_s x_s r_s$ and the excess over the cap (`excess_pp`). `run` does not read the recorded plans. It recomputes them, and a test checks that it reproduces all 3,438 recorded records of each allocation report: shares within 2e-6 and the same breach.

When the cap binds and two segments are held, $t$ riskier than $s$, the optimum lies on the line $x_s\hat r_s + x_t\hat r_t = c$:

$$x_t = \frac{c-\hat r_s}{\hat r_t-\hat r_s},\qquad \text{margin} = m_s + x_t(m_t-m_s),\qquad \lambda = \frac{d\,\text{margin}}{dc} = \frac{m_t-m_s}{\hat r_t-\hat r_s}.$$

The last expression is the **shadow price** $\lambda$: the margin gained per point the cap is relaxed, or lost per point it is tightened. For a linear program with a non-degenerate optimal basis, the dual value of a constraint equals the derivative of the optimal value with respect to that constraint's right-hand side (Bertsimas and Tsitsiklis, *Introduction to Linear Optimization*, 1997, section 4.4, "Optimal dual variables as marginal costs"). Here the hypothesis holds whenever $\hat r_s < c < \hat r_t$ strictly, because the basis $\{x_s, x_t\}$ stays optimal and feasible for small changes in $c$. [Lesson 1](01-balances-to-decisions.md#3-make-one-decision-by-hand) derives the same slope by hand.

## 4. Faithfulness: every number comes from the solver

**Definition used here.** Let $V$ be the set of numeric leaves of the solver output, for example 96.803527, 2.05772 and 0.003542. Add the parts of the scenario that a sentence may quote: the decision's day and year, the cap percentile, and the buffer quantile. A number token $n$ in the explanation, written with $k$ decimals in Spanish format (decimal comma), is **supported** if some $v\in V$ satisfies $\text{round}(|v|, k) = n$. An explanation is **faithful** when every number token in its body is supported. The sources paragraph is checked separately in section 5.

`assistant_eval.unsupported_numbers(text, result)` implements this with the pattern `\d+(?:,\d+)?`. It extracts every token, including the "75" in "percentil 75" and the "2023" in a date, and returns those that match nothing.

**What it guarantees.** No number was invented, and none was rounded wrongly. A typo such as "2,059" for a margin of 2.05772 is caught. So is a "3,1 %" share where the solver has 3.196473, and a "percentil 90" in an answer about the 75th.

**What it does not guarantee.**

1. *A true number with the wrong label.* "89 % pymes" passes, because 89 is boosting's empresarial share. The check compares values, not the claims attached to them. Section 7's check works through this case.
2. *A coincidence.* A number with few digits, such as "3" or "11", may match an unrelated leaf by chance. The more leaves and the fewer decimals, the weaker the check.
3. *Omission.* A faithful answer can leave out the one number that matters. Coverage is a separate property. The templates here print every model's shares, margin, binding status and shadow price, and the realized excess when it is asked for.
4. *Text outside an answer.* Refusal and clarification messages quote the recorded ranges, for example «entre 3,82 % y 5,51 %». They are not solver output and are not checked. They are built from the same `Inputs` object, so their numbers are recorded values, but no test compares them.

A language model phrasing the answer would need exactly this check. Templates pass it by construction, provided the templates are correct. That is why the unit tests also feed the check deliberately wrong explanations and require it to reject them.

## 5. Attribution: every citation resolves to a dated public passage

A citation here is a structured record: source id, publisher, URL, retrieval date and a quoted passage. `explain.citations` cites the datasets the scenario's numbers come from:

- *Tasas de interés activas por tipo de crédito – Histórico* (`w9zh-vetq`), for lending rates;
- the balance-sheet panel `rvii-eis8`, for arrears and the starting mix;
- the CUIF statements (`mxk5-ce6w`), for funding cost and expected loss;
- the deposit-rate dataset (`axk9-g2nh`) instead of the average funding cost, when the scenario asks for the marginal CDT cost.

`scripts/sources_fetch.py` pinned each source's public metadata on 7 December 2026 in [docs/sources-2026-12-07.json](../sources-2026-12-07.json): title, description, publisher and last update. `assistant_eval.citation_problems` accepts a citation only if:

1. its source id is in the pinned registry;
2. the registered publisher starts with "Superintendencia Financiera de Colombia" or "Banco de la República";
3. it carries a retrieval date;
4. its passage occurs **verbatim** in the pinned title or description of that source.

An answer with no citation fails too.

**What it guarantees.** The reader can open the URL and find the quoted words on a dated public page from the named publisher. A made-up dataset, a paraphrase presented as a quote, or a source from another publisher is rejected.

**What it does not guarantee.** That the passage *supports* the claim. Citing *Tasas de interés activas* shows that the rates came from that dataset. It does not show that 2,071 pp is the right pymes margin; the solver, the reports and lessons 7–8 establish that. Attribution checks provenance. Faithfulness and the solver tests check the numbers.

## 6. Evaluation design and results

The design was fixed in the handoff on 7 December 2026, before the interpreter or the explainer was written. [docs/assistant-questions-2026-12-07.json](../assistant-questions-2026-12-07.json) holds 30 Spanish questions, each with an expected status, reason and full scenario:

- **Development set, q01–q20**, used while writing the rules. It contains 12 answerable questions, 7 refusals and 1 clarification.
- **Held-out set, q21–q30**, written at the same time and not run until the interpreter was finished. It was scored once. It contains 8 answerable questions, 1 refusal and 1 clarification.

A follow-up question (q02, q03, q08, q22) is interpreted with the expected scenario of the question it follows. An interpretation error therefore costs one question, not a chain.

| Score | Development | Held-out | Required |
| --- | --- | --- | --- |
| Status and scenario exact match | 20 / 20 | 10 / 10 | 20/20; 8/10 |
| Answered questions | 12 | 8 | |
| Faithful explanations | 12 / 12 | 8 / 8 | 100% |
| Attributed explanations | 12 / 12 | 8 / 8 | 100% |
| Plans compared with a recorded plan (quantile caps, primary configuration) | 8, 0 mismatches | 7, 0 mismatches | 0 mismatches |

The held-out set's first and only scoring gave 10/10. After it, the explainer's wording was shortened without changing the interpreter or any number. For example, the shadow price is now defined once per answer. The faithfulness and attribution scores above are from the final wording.

**What these scores measure.** Exact match on 10 held-out questions is a small sample. With 10/10 the one-sided 95% lower bound on the accuracy is $0.05^{1/10}\approx 0.74$ (the Clopper–Pearson bound for zero failures). A bigger limit is that one author wrote both the fixtures and the rules. The held-out score measures coverage of that author's phrasing, not of a real committee's. A committee member could easily write "¿y en el último trimestre de 2023?". The rules do not read quarters; they now ask which month-end of 2023 is meant. The fixtures are the benchmark a model-based interpreter would be scored on, with the same checks.

**What the review found.** The pull-request review asked new questions, and four kinds of error appeared that the 10/10 held-out score had not shown:

1. A buffer's percentile was read as the cap, and the buffer fell back to the median. «Usa el colchón del percentil 90 con un límite de mora de 4,8 %» ran the median buffer at the 90th-percentile cap, 5.477359%, and held 17.57% pymes. The requested scenario, the 90th-percentile buffer at 4.8%, holds no pymes.
2. The minus sign of a cap was dropped.
3. An ISO date, or a year alone, in a follow-up kept the previous decision.
4. An unknown model (ARIMA) ran the default models. The JSON entry point dropped misspelled fields and crashed on `"models": 42`.

In each case the solver answered correctly the scenario it received. The interpreter had changed the question before it reached the solver, and the faithfulness check cannot see that: the numbers really did come from the solver. The fix is the "omitted against stated" rule above, with a regression test per case in `tests/test_assistant.py` (`ReviewRegressionTests`).

A second review found two gaps in that fix. The assistant's own label «el colchón del cuantil p90» still fell through to the median buffer at the 90th-percentile cap. «Menos 4,8 %» was read as +4.8%, and «− 4,8 %», with a space, crashed. Both lessons generalize. An interface should read back everything it prints, so the tests now round-trip every displayed label. A rule that handles one spelling of a sign handles only that spelling, so dashes are normalized and a set of spellings is tested. The 30 fixtures' evaluation file is byte-identical after both fixes. A score on fixtures written by the rules' author measures only what that author thought to ask.

**On a second author's questions it gets 9 of 20.** Twenty questions written afterwards by a different author, with their expected scenarios fixed before scoring, measure that directly ([lesson 13, section 5](13-llm-evaluation.md#5-the-rules-on-a-second-authors-questions)). The rules interpret 9 correctly. Nine more get an answer to a question other than the one asked, for example the 75th-percentile cap when the question asked for the median. The faithfulness and attribution checks pass all nine, because the numbers do come from the solver. The rules work for the phrasing they were written for and not beyond it.

## 7. The worked question: October 2023

**The question (q01).** «Al cierre de octubre de 2023, ¿qué asignación sugería cada modelo, qué restricción estaba activa y cuánto margen costaba reducir el riesgo?»

**Interpretation.** "octubre de 2023" matches the month-and-year pattern and becomes the month-end 2023-10-31. No bank, cap, model or product scope is named, so every other field gets its default:

```json
{"intent": "allocation", "decision": "2023-10-31", "scope": "system",
 "cap_quantile": "0.75", "cap_value_pct": null,
 "models": ["carry_forward", "ridge", "boosting", "gross_only", "selected"],
 "product_scope": "matched", "mapping": "by_size", "funding": "average_cuif", "loss": "performing"}
```

**Solver inputs** (recorded, pp per quarter for margins, % for arrears):

| | corporativo (19) | empresarial (20) | pymes (21) |
| --- | --- | --- | --- |
| Margin $m_s$ | 1.843938 | 2.057290 | 2.070746 |
| Carry-forward forecast $\hat r_s$ | 2.336118 | 4.789792 | 8.588416 |

The cap is $c = 4.911214\%$. Pymes earns the most but is far above the cap. Empresarial earns almost as much and sits just below it. Corporativo is safest and earns least.

**Hand solution for carry-forward.** Empresarial alone has forecast arrears $4.789792 < c$, so it is feasible. Mixing in pymes adds margin until the cap binds:

$$x_{21} = \frac{4.911214-4.789792}{8.588416-4.789792} = \frac{0.121422}{3.798624} = 0.031965,\qquad x_{20} = 0.968035.$$

$$\text{margin} = 2.057290 + 0.031965\,(0.013456) = 2.057720 \text{ pp}.$$

Is there a better plan? Every vertex holds one segment or two. Of the single segments only corporativo and empresarial are feasible, with margins 1.843938 and 2.057290, both below 2.057720. A two-segment vertex on the cap line needs one segment on each side of the cap. Empresarial–pymes is the plan just computed. Corporativo–pymes gives $x_{21}=(4.911214-2.336118)/(8.588416-2.336118)=0.411864$ and a margin of $1.843938+0.411864(0.226808)=1.937352$, which is lower. Corporativo and empresarial are both below the cap, so they never meet it. `calibration.solve` confirms it by checking every vertex.

**The explanation (abridged).** The full text is the `answer` field of q01 in the evaluation file.

> Decisión del 31 de octubre de 2023, para el sistema, con el límite de mora del percentil 75 (4,91 %) y tasas sin sobregiros ni tarjetas de crédito empresariales. Márgenes estimados por trimestre: corporativo 1,844 pp, empresarial 2,057 pp, pymes 2,071 pp. Cuando el límite está activo, su precio sombra es el margen que se pierde, en el margen, por exigir un punto menos de mora. Carry-forward: 96,8 % empresarial y 3,2 % pymes; margen estimado de 2,058 pp por trimestre; límite activo, con precio sombra de 0,0035 pp por punto de mora. […] Boosting: 11 % corporativo y 89 % empresarial; margen estimado de 2,034 pp por trimestre; límite activo, con precio sombra de 0,0756 pp por punto de mora. […]

The answer covers the question's three parts. The *allocation* is each model's shares. The *active constraint* is the arrears cap, active for all five models. *What reducing risk cost* is the shadow price. For the models holding empresarial and pymes it is tiny, about 0.0035–0.0037 pp of margin per point of arrears, because the two segments' margins differ by only 0.013 pp. Boosting forecast empresarial at 5.22%, above the cap, so it had to mix in corporativo. Each point of cap is worth 0.0756 pp to it, about twenty times more.

**Follow-up (q02).** «¿Qué pasó después?» names no date, so it inherits q01's scenario. "qué pasó" sets `intent` to `outcome`. The solver adds the arrears observed three months later: corporativo 1.66%, empresarial 5.24%, pymes 9.35%. Carry-forward's mix realized

$$0.968035(5.24017)+0.031965(9.347046) = 5.371445\%,$$

which exceeds the cap by $5.371445-4.911214=0.460231$ pp. The answer says: «La mora observada de esa asignación fue 5,37 %, por encima del límite en 0,460 pp». Boosting's plan realized 4.85%, «por debajo del límite en 0,064 pp». Its corporativo share and its higher empresarial forecast kept it under the cap. The other three models breached by 0.469–0.542 pp. This is lesson 8's central observation in one decision: a plan that binds at the forecast cap breaches whenever the forecast is too low.

**Follow-up (q03).** «¿Por qué cambió la asignación?» also inherits q01. `why_changed` runs the scenario under both product scopes. The answer gives:

- the margins before and after, from corporativo 2,590 / empresarial 3,094 / pymes 2,962 pp to 1,844 / 2,057 / 2,071 pp;
- that the top segment moved from empresarial to pymes, which now earns 0,013 pp more;
- that the forecasts and the cap are identical in both calculations, so the change comes from the margins alone;
- each model's change. Carry-forward went from 100 % empresarial to 96,8 % empresarial and 3,2 % pymes. Its margin went from 3,094 to 2,058 pp, and its excess over the cap from 0,329 to 0,460 pp. Boosting's allocation did not change.

These are the numbers verified in the recalibration milestone, now produced by the pipeline and checked by `test_why_the_october_2023_allocation_changed`.

### Check

1. From the table above, compute carry-forward's shadow price at 31 October 2023 to four decimals, and the share of pymes to one decimal. Does the explanation's «0,0035» pass the faithfulness check?
2. Suppose a phrasing step wrote «Boosting: 11 % corporativo y 89 % pymes». Does the faithfulness check accept it? Is it true? What check would catch it?

### Solution

1. $\lambda = (2.070746-2.057290)/(8.588416-4.789792) = 0.013456/3.798624 = 0.003542$, written «0,0035» with four decimals. The pymes share is 3.1965%, written «3,2». Both tokens are supported: the solver output contains `shadow_price_pp_per_pp` 0.003542 and `shares_pct["21"]` 3.196473, which round to them. «0,0036» would fail for carry-forward, but it would pass if any other model's shadow price rounded to it, and ridge's (0.003637) does. That is limitation 2 of section 4 in action.
2. It is accepted: 89 rounds from boosting's empresarial share, 89.023459, so the token is supported. It is false, because boosting holds no pymes at all. A **claim-level** check would catch it. Have the phrasing step emit structured claims, for example `(model="boosting", segment="21", field="shares_pct", value=89)`, alongside the text, and compare each claim with the solver output *at that key*. The templates here write those claims implicitly, so they cannot make this error. A model phrasing freely could. A model-based phraser should therefore be required to return claims, and the check should move from "some value matches" to "the labelled value matches".

## 8. Commands

```bash
python3 scripts/sources_fetch.py docs/sources-2026-12-07.json
```

pins the source registry. It needs network access to datos.gov.co, and the committed file makes everything else offline.

```bash
python3 scripts/assistant_eval.py > docs/assistant-eval-2026-12-07.json
```

regenerates the evaluation: every fixture is interpreted, run, explained, rendered and checked.

```bash
python3 -m unittest tests.test_assistant -v
```

runs the nineteen tests. Among other things they check the worked question and its check, the review's regression cases, that the faithfulness and attribution checks reject constructed faulty answers, that the runner reproduces every recorded plan, and that the evaluation file regenerates byte for byte.

To ask a question from Python:

```python
import sys; sys.path.insert(0, "scripts")
import scenario as sc, interpret, explain
inputs = sc.Inputs()
a = interpret.interpret("¿Qué asignación sugería boosting en marzo de 2024?", inputs)
print(explain.render(explain.explain(sc.run(a["scenario"], inputs))) if a["status"] == "ok" else a["message"])
```
