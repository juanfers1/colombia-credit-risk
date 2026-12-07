import json
import unittest
from pathlib import Path

from scripts import assistant_eval as ae
from scripts import explain as ex
from scripts import interpret as it
from scripts import scenario as sc

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/assistant-eval-2026-12-07.json"
SOURCES = json.loads(ex.SOURCES.read_text())


def result(**plan):
    """A minimal solver output, for the checks only."""
    scenario = sc.normalize({"decision": "2023-10-31"})
    return {"scenario": scenario, "versions": {"matched": {"cap_pct": 4.911214, "plans": [
        {"model": "carry_forward", "shares_pct": {"19": 0.0, "20": 96.8035, "21": 3.1965}, "margin_pp": 2.05772,
         **plan}]}}}


class CheckTests(unittest.TestCase):
    def test_faithfulness_accepts_rounded_solver_values_and_scenario_parts(self):
        text = ("Decisión del 31 de octubre de 2023, límite del percentil 75 (4,91 %): 96,8 % empresarial y 3,2 % "
                "pymes, margen de 2,058 pp.")
        self.assertEqual(ae.unsupported_numbers(text, result()), [])

    def test_faithfulness_rejects_a_wrong_or_misrounded_number(self):
        self.assertEqual(ae.unsupported_numbers("margen de 2,059 pp", result()), ["2,059"])     # 2.05772 -> 2,058
        self.assertEqual(ae.unsupported_numbers("3,1 % pymes", result()), ["3,1"])               # 3.1965 -> 3,2
        self.assertEqual(ae.unsupported_numbers("percentil 90", result()), ["90"])                # cap is the 75th
        self.assertEqual(ae.unsupported_numbers("el colchón p75", result()), [])                  # same digits as the cap

    def test_attribution_rejects_unknown_sources_and_invented_passages(self):
        good = {"source": "w9zh-vetq", "field": "title", "passage": "Tasas de interés activas por tipo de crédito"}
        self.assertEqual(ae.citation_problems([good], SOURCES), [])
        self.assertTrue(ae.citation_problems([dict(good, source="abcd-1234")], SOURCES))
        self.assertTrue(ae.citation_problems([dict(good, passage="Tasas de interés de usura certificadas")], SOURCES))
        self.assertTrue(ae.citation_problems([dict(good, field="rows_updated_at")], SOURCES))
        self.assertTrue(ae.citation_problems([], SOURCES))
        foreign = dict(SOURCES, x={**SOURCES["w9zh-vetq"], "publisher": "Un blog"})
        self.assertTrue(ae.citation_problems([dict(good, source="x")], foreign))

    def test_every_pinned_source_is_dated_and_public(self):
        for key, s in SOURCES.items():
            self.assertTrue(s["publisher"].startswith("Superintendencia Financiera de Colombia"), key)
            self.assertTrue(s["retrieved_utc"].startswith("2026-12-07") and s["url"].endswith(key))
            self.assertTrue((ROOT / s["snapshot"]).exists())


class InterpretTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = sc.Inputs()

    def ask(self, question, context=None):
        return it.interpret(question, self.inputs, context)

    def test_dates_in_several_forms(self):
        for q in ("¿Qué sugería boosting para el 30/09/2026?", "¿Qué sugería boosting en setiembre 2026?",
                  "¿Que sugeria boosting en SEPTIEMBRE DE 2026?"):
            self.assertEqual(self.ask(q)["scenario"]["decision"], "2026-09-30", q)
        self.assertEqual(self.ask("¿Y en febrero de 2024?", sc.normalize({"decision": "2023-10-31"}))
                         ["scenario"]["decision"], "2024-02-29")                              # leap year

    def test_a_follow_up_switches_between_cap_value_and_quantile(self):
        value = self.ask("Si el límite fuera 4,5 %, ¿qué asignación había en enero de 2024?")["scenario"]
        self.assertEqual((value["cap_quantile"], value["cap_value_pct"]), (None, 4.5))
        quantile = self.ask("¿Y con el percentil 90?", value)["scenario"]
        self.assertEqual((quantile["cap_quantile"], quantile["cap_value_pct"], quantile["decision"]),
                         ("0.9", None, "2024-01-31"))

    def test_refusals_take_precedence_and_carry_a_reason(self):
        self.assertEqual(self.ask("¿Qué sugería el modelo para BBVA?")["reason"], "banco_no_calculado")
        self.assertEqual(self.ask("¿Qué pasó en 2021?")["reason"], "fecha_fuera_de_rango")
        self.assertEqual(self.ask("¿Qué asignación había en 2024?")["reason"], "falta_fecha")
        self.assertEqual(self.ask("Con el percentil 95, ¿qué había en enero de 2024?")["reason"], "limite_fuera_de_rango")
        self.assertEqual(self.ask("¿Conviene invertir en CDT?")["reason"], "fuera_de_alcance")
        self.assertIn("30 de junio de 2026", self.ask("¿Qué pasó en julio de 2026?")["message"])


class ReviewRegressionTests(unittest.TestCase):
    """Questions from the PR #12 review: a stated choice is used exactly, asked about, or refused; only an
    omitted field takes its default."""

    @classmethod
    def setUpClass(cls):
        cls.inputs = sc.Inputs()
        cls.september = it.interpret("¿Qué asignación sugería boosting en septiembre de 2026?", cls.inputs)["scenario"]

    def ask(self, question, context=None):
        return it.interpret(question, self.inputs, context)

    def assertAnswer(self, answer, status, reason=None, **fields):
        self.assertEqual((answer["status"], answer["reason"]), (status, reason), answer["message"])
        for k, v in fields.items():
            self.assertEqual(answer["scenario"][k], v, k)

    def test_a_buffer_percentile_is_not_the_cap(self):
        a = self.ask("Al cierre de octubre de 2023, usa el colchón del percentil 90 con un límite de mora de 4,8 %.")
        self.assertAnswer(a, "ok", decision="2023-10-31", models=["buffer_expanding_q0.9"], cap_quantile=None,
                          cap_value_pct=4.8)
        plan = sc.run(a["scenario"], self.inputs)["versions"]["matched"]["plans"][0]
        self.assertEqual(plan["shares_pct"]["21"], 0.0)                     # the reviewer's requested plan
        self.assertAnswer(self.ask("¿Qué sugería el colchón reciente del p75 en octubre de 2023?"), "ok",
                          models=["buffer_recent_q0.75"], cap_quantile="0.75")
        self.assertAnswer(self.ask("¿Qué sugería el colchón en octubre de 2023?"), "ok",
                          models=["buffer_expanding_q0.5"])                  # lesson 9's benchmark
        self.assertAnswer(self.ask("¿Qué sugería el colchón del percentil 60 en octubre de 2023?"), "refuse",
                          "modelo_no_disponible")

    def test_every_displayed_model_label_round_trips(self):
        """A committee member repeating the assistant's own label gets that model, and the cap they asked for."""
        for model, label in ex.MODEL.items():
            for shown in (label, ex.capital(label)):
                for tail, cap in (("", ("0.75", None)), (" con un límite de mora de 4,8 %", (None, 4.8)),
                                  (" con el percentil 50", ("0.5", None))):
                    q = f"En octubre de 2023, usa {shown}{tail}"
                    a = self.ask(q)
                    self.assertAnswer(a, "ok", models=[model])
                    self.assertEqual((a["scenario"]["cap_quantile"], a["scenario"]["cap_value_pct"]), cap, q)
        a = self.ask("En octubre de 2023, usa el colchón del cuantil p90")
        run = sc.run(a["scenario"], self.inputs)["versions"]["matched"]
        self.assertEqual(run["cap_pct"], 4.911214)                          # the default cap, not the 90th
        self.assertEqual(run["plans"][0]["shares_pct"]["21"], 0.0)

    def test_negative_cap_spellings(self):
        for spelled in ("-4,8 %", "- 4,8 %", "− 4,8 %", "–4,8 %", "—4,8 %", "menos 4,8 %", "4,8 % negativo",
                        "-4,8 por ciento"):
            cap, problem = it.find_cap(it.plain(f"con un límite de mora de {spelled}"))
            self.assertEqual((cap.get("cap_value_pct"), problem), (-4.8, None), spelled)
            a = self.ask(f"En octubre de 2023, usa boosting con un límite de mora de {spelled}")
            self.assertAnswer(a, "refuse", "limite_fuera_de_rango", cap_value_pct=-4.8)
        for comparison in ("menos de 4,8 %", "por debajo de 4,8 %", "más de 4,8 %"):
            self.assertEqual(it.find_cap(it.plain(f"con un límite de mora de {comparison}")), ({}, "comparacion"))
            self.assertAnswer(self.ask(f"En octubre de 2023, usa boosting con un límite de mora de {comparison}"),
                              "clarify", "limite_ambiguo")
        self.assertEqual(it.find_cap(it.plain("con un límite de mora de 4,8 %")),
                         ({"cap_quantile": None, "cap_value_pct": 4.8}, None))

    def test_a_cap_keeps_its_sign_and_is_never_doubled(self):
        a = self.ask("Al cierre de octubre de 2023, ¿qué asignación había con un límite de mora de -4,8 %?")
        self.assertAnswer(a, "refuse", "limite_fuera_de_rango", cap_value_pct=-4.8)
        self.assertAnswer(self.ask("En octubre de 2023, con un límite de 5 % y el percentil 90, ¿qué había?"),
                          "clarify", "limite_ambiguo")
        self.assertAnswer(self.ask("¿Asignaba más del 50 % a pymes en octubre de 2023?"), "clarify", "limite_ambiguo")
        self.assertAnswer(self.ask("Si el límite fuera 12 %, ¿qué asignación habría?"), "refuse",
                          "limite_fuera_de_rango")                           # refusal before the missing date

    def test_a_follow_up_date_replaces_the_previous_one_or_is_asked_for(self):
        self.assertAnswer(self.ask("¿Y al cierre de 2024-05-31?", self.september), "ok", decision="2024-05-31",
                          models=["boosting"])
        self.assertAnswer(self.ask("¿Y en el año 2024?", self.september), "clarify", "falta_fecha")
        self.assertAnswer(self.ask("¿Y el 15/05/2024?", self.september), "clarify", "fecha_no_es_cierre")
        self.assertAnswer(self.ask("¿Y en 2019?", self.september), "refuse", "fecha_fuera_de_rango")
        self.assertAnswer(self.ask("Compara octubre de 2023 con mayo de 2024"), "clarify", "varias_fechas")
        self.assertAnswer(self.ask("¿Y en mayo de 2024?", self.september), "ok", decision="2024-05-31")

    def test_an_unrecognised_choice_is_refused_but_an_omitted_one_takes_the_default(self):
        self.assertAnswer(self.ask("Al cierre de octubre de 2023, usa el modelo ARIMA para la asignación"), "refuse",
                          "modelo_no_disponible")
        self.assertAnswer(self.ask("Al cierre de octubre de 2023, usa el modelo Theta"), "refuse",
                          "modelo_no_disponible")
        self.assertAnswer(self.ask("Al cierre de octubre de 2023, ¿qué sugería cada modelo?"), "ok",
                          models=list(sc.MODELS))
        self.assertAnswer(self.ask("Con el mapeo por sector, ¿qué había en octubre de 2023?"), "refuse",
                          "opcion_no_disponible")
        self.assertAnswer(self.ask("Con fondeo a la tasa IBR, ¿qué había en octubre de 2023?"), "refuse",
                          "opcion_no_disponible")
        self.assertAnswer(self.ask("¿Qué había en octubre de 2023?"), "ok", mapping="by_size", funding="average_cuif")

    def test_the_json_entry_refuses_unknown_and_malformed_fields(self):
        def code(scenario):
            with self.assertRaises(sc.Refusal) as caught:
                sc.run(scenario, self.inputs)
            return caught.exception.code
        self.assertEqual(code({"decision": "2023-10-31", "model": "ridge", "cap_value": 3.0}), "campo_no_reconocido")
        for bad in ({"models": 42}, {"models": "ridge"}, {"cap_value_pct": "4,8"}, {"cap_value_pct": True},
                    {"cap_value_pct": float("nan")}, {"cap_quantile": 0.9}, {"decision": 20231031}):
            self.assertEqual(code({"decision": "2023-10-31", **bad}), "campo_mal_formado", bad)
        self.assertEqual(code(["2023-10-31"]), "campo_mal_formado")
        self.assertEqual(code({"decision": "2023-10-31", "cap_value_pct": -4.8}), "limite_fuera_de_rango")
        self.assertEqual(code({"decision": "2023-10-31", "mapping": "by_sector"}), "opcion_no_disponible")
        self.assertEqual(code({"decision": "2023-10-31", "models": ["arima"]}), "modelo_no_disponible")
        self.assertEqual(code({"decision": "2023-10-31", "models": []}), "modelo_no_disponible")
        omitted = sc.run({"decision": "2023-10-31"}, self.inputs)["scenario"]
        self.assertEqual(sc.run(omitted, self.inputs)["scenario"], omitted)   # null fields count as omitted
        self.assertEqual({k: omitted[k] for k in sc.DEFAULTS}, sc.DEFAULTS)


class RecordedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = sc.Inputs()
        cls.recorded = json.loads(RESULTS.read_text())

    def test_the_runner_reproduces_every_recorded_plan(self):
        checked = 0
        for scope_p in sc.REPORTS:
            records = self.inputs.records(scope_p)
            groups = {}
            for (scope, d, m, q), r in records.items():
                if m != "perfect_foresight":
                    groups.setdefault((scope, d, q), []).append(m)
            for (scope, d, q), models in groups.items():
                run = sc.run({"decision": d, "scope": scope, "cap_quantile": q, "models": models,
                              "product_scope": scope_p}, self.inputs)
                for plan in run["versions"][scope_p]["plans"]:
                    r = records[scope, d, plan["model"], q]
                    for s, x in r["shares"].items():
                        self.assertAlmostEqual(plan["shares_pct"][s] / 100, x, delta=2e-6)
                    self.assertEqual(plan.get("breach"), r.get("breach"))
                    checked += 1
        self.assertEqual(checked, 2 * 3168)

    def test_why_the_october_2023_allocation_changed(self):
        run = sc.run({"decision": "2023-10-31", "intent": "why_changed", "models": ["carry_forward", "boosting"]},
                     self.inputs)
        self.assertTrue(run["same_forecasts_and_cap"])
        text = ex.explain(run)["text"]
        for phrase in ("pasó de empresarial a pymes", "pymes gana 0,013 pp más que empresarial",
                       "pasó de asignar 100 % empresarial a asignar 96,8 % empresarial y 3,2 % pymes",
                       "pasó de 3,094 pp a 2,058 pp", "de un exceso de 0,329 pp sobre el límite a un exceso de 0,460 pp",
                       "La asignación no cambió para boosting"):
            self.assertIn(phrase, text)
        self.assertEqual(ae.unsupported_numbers(text, run), [])

    def test_lesson_11_worked_question_and_check(self):
        run = sc.run({"decision": "2023-10-31", "intent": "outcome"}, self.inputs)
        v = run["versions"]["matched"]
        m, plans = v["margins_pp"], {p["model"]: p for p in v["plans"]}
        cf, r = plans["carry_forward"], plans["carry_forward"]["forecast_pct"]
        x21 = (v["cap_pct"] - r["20"]) / (r["21"] - r["20"])
        self.assertAlmostEqual(x21, 0.031965, places=6)
        self.assertAlmostEqual(cf["shares_pct"]["21"] / 100, x21, delta=2e-6)
        self.assertAlmostEqual(m["20"] + x21 * (m["21"] - m["20"]), 2.057720, places=6)
        self.assertAlmostEqual((m["21"] - m["20"]) / (r["21"] - r["20"]), 0.003542, places=6)
        self.assertAlmostEqual(cf["shadow_price_pp_per_pp"], 0.003542, places=6)
        self.assertAlmostEqual(cf["realized_arrears_pct"] - v["cap_pct"], 0.460231, places=6)
        self.assertLess(plans["boosting"]["realized_arrears_pct"], v["cap_pct"])
        # The check's second part: a true number with a false label passes the number check.
        self.assertEqual(plans["boosting"]["shares_pct"]["21"], 0.0)
        self.assertEqual(ae.unsupported_numbers("Boosting: 11 % corporativo y 89 % pymes.", run), [])
        self.assertEqual(ae.unsupported_numbers("Ridge: precio sombra de 0,0036 pp.", run), [])
        self.assertEqual(ae.unsupported_numbers("Precio sombra de 0,0034 pp.", run), ["0,0034"])

    def test_the_evaluation_meets_its_fixed_criteria_and_regenerates(self):
        summary = self.recorded["summary"]
        self.assertEqual(summary["development"]["interpretation_correct"], 20)
        self.assertGreaterEqual(summary["held_out"]["interpretation_correct"], 8)
        for split in summary.values():
            self.assertEqual(split["faithful"], split["answered"])
            self.assertEqual(split["attributed"], split["answered"])
            self.assertEqual(split["solver_mismatches"], 0)
        self.assertEqual(json.loads(json.dumps(ae.evaluate(inputs=self.inputs), ensure_ascii=False)), self.recorded)

    def test_questions_cover_the_handoff(self):
        questions = json.loads(ae.QUESTIONS.read_text())["questions"]
        self.assertGreaterEqual(len(questions), 20)
        text = " ".join(q["question"] for q in questions)
        for q in ("Al cierre de octubre de 2023", "¿Qué pasó después?", "¿Por qué cambió la asignación?"):
            self.assertIn(q, text)
        self.assertTrue({"refuse", "clarify"} <= {q["status"] for q in questions})


if __name__ == "__main__":
    unittest.main()
