"""Claim-level checks and the scorer for recorded language-model runs.

The runs here are built from the rule-based pipeline and then altered: they test the
scoring logic only and produce no reported result. Recorded model runs are scored
by CommittedRunTests, which reads the recorded run from docs/."""

import copy
import json
import os
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scripts import assistant_eval as ae
from scripts import claims as cl
from scripts import explain as ex
from scripts import interpret as it
from scripts import llm_eval as le
from scripts import llm_record as lr
from scripts import scenario as sc

QUESTIONS = json.loads(ae.QUESTIONS.read_text())["questions"]
BY_ID = {q["id"]: q for q in QUESTIONS}
INPUTS = sc.Inputs()
SOURCES = json.loads(ex.SOURCES.read_text())


def claim(model, segment, field, value, decimals, version="matched"):
    return {"version": version, "model": model, "segment": segment, "field": field, "value": value,
            "decimals": decimals}


def rule_based_run():
    """A run file whose outputs are the rule-based pipeline's, in the recorded format."""
    outputs = []
    for q in QUESTIONS:
        context = BY_ID[q["context"]]["scenario"] if q["context"] else None
        a = it.interpret(q["question"], INPUTS, context)
        o = {"id": q["id"], "interpretation": {"status": a["status"], "reason": a["reason"], "scenario": a["scenario"]},
             "phrasing": None}
        if a["status"] == "ok":
            e = ex.explain(sc.run(a["scenario"], INPUTS))
            o["phrasing"] = {"text": e["text"], "claims": e["claims"], "citations": e["citations"]}
        outputs.append(o)
    return {"provider": "none", "model": "rule-based", "recorded_utc": "2026-12-08T00:00:00Z", "outputs": outputs}


class ClaimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = sc.run(BY_ID["q01"]["scenario"], INPUTS)     # 31 October 2023, cap p75

    def test_a_number_right_for_another_key_is_rejected(self):
        # Lesson 11's text check accepts this sentence, because 89 is boosting's empresarial share.
        self.assertEqual(ae.unsupported_numbers("Boosting: 11 % corporativo y 89 % pymes.", self.result), [])
        problems = cl.claim_problems([claim("boosting", "19", "shares_pct", 11, 0),
                                      claim("boosting", "21", "shares_pct", 89, 0)], self.result)
        self.assertEqual(problems, ["claim 1: boosting/21/shares_pct is 0, not 89"])

    def test_values_are_compared_at_the_precision_shown(self):
        self.assertEqual(cl.claim_problems([claim("ridge", None, "shadow_price_pp_per_pp", 0.0036, 4)], self.result), [])
        self.assertEqual(cl.claim_problems([claim("ridge", None, "shadow_price_pp_per_pp", 0.0035, 4)], self.result),
                         ["claim 0: ridge/-/shadow_price_pp_per_pp is 0.0036, not 0.0035"])
        self.assertEqual(cl.claim_problems([claim(None, "21", "margins_pp", 2.071, 3)], self.result), [])
        self.assertEqual(cl.claim_problems([claim(None, None, "cap_pct", 4.91, 2)], self.result), [])

    def test_keys_that_do_not_exist_are_rejected(self):
        problems = cl.claim_problems([
            claim("lstm", None, "margin_pp", 2.058, 3),
            claim("ridge", None, "margin", 2.058, 3),
            claim("ridge", None, "shares_pct", 96.6, 1),
            claim("ridge", "22", "shares_pct", 0, 1),
            claim("ridge", None, "margin_pp", 2.058, 3, version="all_products"),
            {"model": "ridge", "value": 1}], self.result)
        self.assertEqual(problems, ["claim 0: no plan for model 'lstm'",
                                    "claim 1: 'margin' is not a field of a plan",
                                    "claim 2: 'shares_pct' needs segment",
                                    "claim 3: no segment '22' in 'shares_pct'",
                                    "claim 4: no version 'all_products'",
                                    "claim 5: needs exactly the keys version, model, segment, field, value, decimals"])

    def test_booleans_must_match_exactly(self):
        self.assertEqual(cl.claim_problems([claim("boosting", None, "cap_binds", True, 0)], self.result), [])
        self.assertEqual(cl.claim_problems([claim("boosting", None, "cap_binds", False, 0)], self.result),
                         ["claim 0: cap_binds is True, not False"])

    def test_every_number_in_the_text_needs_a_claim(self):
        claims = [claim("boosting", "19", "shares_pct", 11.0, 1), claim("boosting", "20", "shares_pct", 89.0, 1)]
        text = "Decisión del 31 de octubre de 2023, percentil 75. Boosting: 11 % corporativo y 89 % empresarial; 2,034 pp."
        self.assertEqual(cl.text_without_claims(text, claims, self.result["scenario"]), ["2,034"])

    def test_lesson_check(self):
        claims = [claim("ridge", None, "margin_pp", 2.058, 3), claim("boosting", None, "margin_pp", 2.058, 3),
                  claim("ridge", None, "shadow_price_pp_per_pp", 0.004, 3)]
        self.assertEqual(cl.claim_problems(claims, self.result), ["claim 1: boosting/-/margin_pp is 2.034, not 2.058"])
        text = "Ridge: margen de 2,06 pp; boosting: 2,034 pp."
        self.assertEqual(ae.unsupported_numbers(text, self.result), [])
        self.assertEqual(cl.text_without_claims(text, claims, self.result["scenario"]), ["2,034"])
        self.assertEqual(round(0.05 ** (1 / 10), 3), 0.741)
        self.assertEqual(round(0.05 ** (1 / 20), 3), 0.861)

    def test_rule_based_answers_state_only_correct_claims(self):
        count = 0
        for q in QUESTIONS:
            if q["status"] != "ok":
                continue
            result = sc.run(q["scenario"], INPUTS)
            e = ex.explain(result)
            count += len(e["claims"])
            self.assertEqual(cl.claim_problems(e["claims"], result), [], q["id"])
            self.assertEqual(cl.text_without_claims(e["text"], e["claims"], result["scenario"]), [], q["id"])
        self.assertEqual(count, 349)


class RunScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recorded = rule_based_run()

    def score(self, run):
        return {r["id"]: r for r in le.evaluate(run, QUESTIONS, INPUTS, SOURCES)}

    def test_a_run_equal_to_the_rule_based_pipeline_scores_the_same(self):
        llm = le.summarize(le.evaluate(self.recorded, QUESTIONS, INPUTS, SOURCES))
        base = le.summarize(le.rule_based(QUESTIONS, INPUTS, SOURCES))
        self.assertEqual(llm, base)
        self.assertEqual(llm["held_out"], {"questions": 10, "interpretation_correct": 10, "answered": 8, "phrased": 8,
                                           "faithful": 8, "claims_correct": 8, "text_covered_by_claims": 8,
                                           "attributed": 8, "silent_wrong": 0, "end_to_end": 10})

    def test_an_invalid_choice_becomes_the_pipelines_refusal(self):
        run = copy.deepcopy(self.recorded)
        o = next(o for o in run["outputs"] if o["id"] == "q01")
        o["interpretation"]["scenario"]["cap_value_pct"] = 9.0
        o["interpretation"]["scenario"]["cap_quantile"] = None
        row = self.score(run)["q01"]
        self.assertEqual((row["status"], row["reason"], row["interpretation_correct"]),
                         ("refuse", "limite_fuera_de_rango", False))

    def test_omitted_fields_take_defaults_and_a_missing_date_needs_clarifying(self):
        run = copy.deepcopy(self.recorded)
        o = next(o for o in run["outputs"] if o["id"] == "q01")
        o["interpretation"]["scenario"] = {"decision": "2023-10-31"}
        self.assertTrue(self.score(run)["q01"]["interpretation_correct"])
        o["interpretation"]["scenario"] = {}
        self.assertEqual(self.score(run)["q01"]["status"], "clarify")
        o["interpretation"] = {"status": "maybe"}
        self.assertEqual(self.score(run)["q01"]["status"], "malformed")

    def test_a_wrong_claim_fails_even_when_the_text_passes(self):
        run = copy.deepcopy(self.recorded)
        o = next(o for o in run["outputs"] if o["id"] == "q01")
        c = next(c for c in o["phrasing"]["claims"] if c["model"] == "boosting" and c["field"] == "margin_pp")
        c["model"] = "ridge"                                     # 2.034 is boosting's margin, not ridge's
        row = self.score(run)["q01"]
        self.assertEqual(row["unsupported_numbers"], [])
        self.assertEqual(len(row["claim_problems"]), 1)

    def test_a_number_without_a_claim_and_a_missing_phrasing_are_reported(self):
        run = copy.deepcopy(self.recorded)
        o = next(o for o in run["outputs"] if o["id"] == "q01")
        o["phrasing"]["text"] += " El margen promedio fue 2,050 pp."
        row = self.score(run)["q01"]
        self.assertEqual((row["unsupported_numbers"], row["numbers_without_claims"]), (["2,050"], ["2,050"]))
        o["phrasing"] = None
        self.assertTrue(self.score(run)["q01"]["phrasing_missing"])


class SanityTests(unittest.TestCase):
    """The scores must separate a perfect run from runs that carry no information."""

    def run_of(self, answer):
        return {"outputs": [dict(id=q["id"], **answer(q)) for q in QUESTIONS]}

    def summary(self, answer):
        return le.summarize(le.evaluate(self.run_of(answer), QUESTIONS, INPUTS, SOURCES))

    def test_the_expected_answers_score_every_question(self):
        def perfect(q):
            if q["status"] != "ok":
                return {"interpretation": {"status": q["status"], "reason": q["reason"]}}
            return {"interpretation": {"status": "ok", "scenario": q["scenario"]},
                    "phrasing": ex.explain(sc.run(sc.normalize(q["scenario"]), INPUTS))}
        for split, s in self.summary(perfect).items():
            self.assertEqual((s["end_to_end"], s["silent_wrong"]), (s["questions"], 0), split)

    def test_answers_that_ignore_the_question_score_almost_nothing(self):
        default = sc.normalize({"decision": "2023-10-31"})
        guesses = {"empty": lambda q: {},
                   "always refuse": lambda q: {"interpretation": {"status": "refuse", "reason": "fecha_fuera_de_rango"}},
                   "always clarify": lambda q: {"interpretation": {"status": "clarify", "reason": "falta_fecha"}},
                   "one fixed scenario": lambda q: {"interpretation": {"status": "ok", "scenario": default},
                                                    "phrasing": ex.explain(sc.run(default, INPUTS))}}
        for name, answer in guesses.items():
            s = self.summary(answer)
            self.assertLessEqual(sum(v["end_to_end"] for v in s.values()), 3, name)
        fixed = self.summary(guesses["one fixed scenario"])
        # Its claims are all true of the scenario it chose, so it must count as answering the wrong question.
        self.assertEqual(sum(v["claims_correct"] for v in fixed.values()), 30)
        self.assertEqual(sum(v["silent_wrong"] for v in fixed.values()), 29)


class SecondAuthorTests(unittest.TestCase):
    """Lesson 13, section 5: the rule-based pipeline on questions it was not written for."""

    def test_the_rule_based_pipeline_on_the_second_authors_questions(self):
        path = ae.QUESTIONS.parent / "second-author" / "questions-2026-12-08.json"
        questions = [{"split": "second_author", **q} for q in json.loads(path.read_text())["questions"]]
        rows = le.rule_based(questions, INPUTS, SOURCES)
        self.assertEqual(le.summarize(rows)["second_author"],
                         {"questions": 20, "interpretation_correct": 9, "answered": 11, "phrased": 11, "faithful": 11,
                          "claims_correct": 11, "text_covered_by_claims": 11, "attributed": 11, "silent_wrong": 9,
                          "end_to_end": 9})
        silent = [r["id"] for r in rows if r["status"] == "ok" and not r["interpretation_correct"]]
        self.assertEqual(silent, ["s02", "s03", "s05", "s06", "s07", "s08", "s10", "s11", "s19"])


class CommittedRunTests(unittest.TestCase):
    """Lesson 13, sections 7 and 8: rescore the recorded Qwen4 run and the hybrid from the file, offline."""

    @classmethod
    def setUpClass(cls):
        docs = ae.QUESTIONS.parent
        cls.recorded = json.loads((docs / "llm-run-2026-12-12.json").read_text())
        cls.report = le.report(cls.recorded, [ae.QUESTIONS, docs / "second-author" / "questions-2026-12-08.json"])
        cls.committed = json.loads((docs / "llm-eval-2026-12-12.json").read_text())

    def test_the_run_names_its_weights_and_settings(self):
        self.assertEqual(self.recorded["weights"], "mlx-community/Qwen4-35B-A3B-oQ4e-mtp@1818a053e7a73515b84be7661dd628c4db7e375f")
        self.assertEqual(self.recorded["settings"], {"temperature": 0.0, "seed": 0, "max_tokens": 16384,
                                                "chat_template_kwargs": {"reasoning_effort": "low"}})
        self.assertEqual(len(self.recorded["outputs"]), 50)

    def test_rescoring_reproduces_the_committed_evaluation(self):
        self.assertEqual(json.loads(json.dumps(self.report, ensure_ascii=False)), self.committed)

    def test_headline_scores(self):
        llm = self.report["summary"]["language_model"]
        self.assertEqual({k: (v["end_to_end"], v["silent_wrong"], v["interpretation_correct"]) for k, v in llm.items()},
                         {"development": (15, 1, 19), "held_out": (6, 1, 9), "second_author": (18, 0, 20)})
        self.assertEqual(self.report["paired_end_to_end"]["language_model_vs_rule_based"]["second_author"],
                         {"both": 9, "language_model_only": 9, "rule_based_only": 0, "neither": 2,
                          "sign_test_p": 0.003906})
        silent = [r["id"] for r in self.report["rows"]["language_model"]
                  if r["status"] == "ok" and not r["interpretation_correct"]]
        self.assertEqual(silent, ["q05", "q24"])

    def test_the_hybrid_scores_what_section_8_derives(self):
        # end_to_end equals the model's correct interpretations, because the rule phraser passes on
        # every expected scenario; silent_wrong equals the model's.
        llm, hybrid = self.report["summary"]["language_model"], self.report["summary"]["hybrid"]
        for split in llm:
            self.assertEqual(hybrid[split]["end_to_end"], llm[split]["interpretation_correct"])
            self.assertEqual(hybrid[split]["silent_wrong"], llm[split]["silent_wrong"])
        self.assertEqual({k: v["end_to_end"] for k, v in hybrid.items()},
                         {"development": 19, "held_out": 9, "second_author": 20})
        self.assertEqual(self.report["paired_end_to_end"]["hybrid_vs_rule_based"]["second_author"],
                         {"both": 9, "hybrid_only": 11, "rule_based_only": 0, "neither": 0, "sign_test_p": 0.000977})

    def test_the_rule_phraser_passes_on_every_expected_scenario(self):
        path = ae.QUESTIONS.parent / "second-author" / "questions-2026-12-08.json"
        expected = QUESTIONS + json.loads(path.read_text())["questions"]
        answerable = [q for q in expected if q["status"] == "ok"]
        self.assertEqual(len(answerable), 30)
        for q in answerable:
            result = sc.run(q["scenario"], INPUTS)
            self.assertTrue(le.phrasing_passes(le.score_phrasing(ex.explain(result), result, SOURCES)), q["id"])


class RecorderTests(unittest.TestCase):
    def test_json_is_read_after_reasoning_and_prose(self):
        self.assertEqual(lr.parse_json('<think>maybe {"a": 1}</think>Claro: {"status": "ok", "x": "}"} fin'),
                         {"status": "ok", "x": "}"})
        self.assertEqual(lr.parse_json('```json\n{"a": {"b": [1, 2]}}\n```'), {"a": {"b": [1, 2]}})
        self.assertIsNone(lr.parse_json("no puedo responder"))
        self.assertIsNone(lr.parse_json('{"a": '))

    def test_prompts_name_every_choice_and_code(self):
        prompt = lr.interpreter_prompt(INPUTS)
        for value in (*sc.MODELS, *sc.EXTRA_MODELS, *lr.REFUSALS, *lr.CLARIFICATIONS, "2022-10-31", "2026-09-30",
                      "2026-06-30", "3.817188", "5.507286", "by_credit_type", "marginal_cdt", "all_allowance"):
            self.assertIn(value, prompt)
        phraser = lr.phraser_prompt()
        for key in ex.PASSAGES:
            self.assertIn(key, phraser)
        for field in (*cl.PLAN_FIELDS, *cl.VERSION_FIELDS):
            if field not in ("cap_binds", "breach", "feasible"):
                self.assertIn(field, phraser)

    def test_a_recorded_run_is_scored_like_the_pipeline_it_records(self):
        # A stand-in model that answers with the rule-based pipeline's output, wrapped in prose.
        answers = {o["id"]: o for o in rule_based_run()["outputs"]}
        order = iter(QUESTIONS)
        state = {}

        def complete(system, user):
            if system.startswith("You map"):
                state["q"] = next(order)
                return "<think>...</think>" + json.dumps(answers[state["q"]["id"]]["interpretation"]), "stand-in"
            return "Respuesta: " + json.dumps(answers[state["q"]["id"]]["phrasing"]), "stand-in"

        prompts, outputs = lr.record(QUESTIONS, complete, INPUTS)
        self.assertEqual(set(prompts), {"interpreter", "phraser"})
        run = {"provider": "local", "model": "stand-in", "recorded_utc": "2026-12-08T00:00:00Z", "outputs": outputs}
        self.assertEqual(le.summarize(le.evaluate(run, QUESTIONS, INPUTS, SOURCES)),
                         le.summarize(le.rule_based(QUESTIONS, INPUTS, SOURCES)))
        self.assertEqual(sum(o["phrasing"] is not None for o in outputs), 20)

    def test_only_a_local_server_is_called_and_its_key_is_not_recorded(self):
        with self.assertRaisesRegex(ValueError, "not a local server"):
            lr.Server("https://api.example.com/v1", "m")
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"], seen["auth"] = self.path, self.headers.get("Authorization")
                seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                reply = json.dumps({"model": "served", "choices": [{"message": {"content": "{}"}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args):
                pass

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        # A proxy in the environment must not see the local requests or the key: port 9 refuses them.
        proxies = {k: "http://127.0.0.1:9" for k in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy")}
        env = mock.patch.dict(os.environ, {**proxies, "NO_PROXY": "", "no_proxy": ""})
        env.start()
        try:
            server = lr.Server(f"http://127.0.0.1:{httpd.server_port}/v1", "m")
            self.assertEqual(server("sys", "user"), ("{}", "served"))
            self.assertIsNone(seen["auth"])
            keyed = lr.Server(f"http://127.0.0.1:{httpd.server_port}/v1", "m", api_key="local-test-key")
            keyed("sys", "user")
            self.assertEqual(seen["auth"], "Bearer local-test-key")
            self.assertNotIn("local-test-key", json.dumps(keyed.settings))
        finally:
            env.stop()
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(seen["path"], "/v1/chat/completions")
        self.assertEqual((seen["body"]["temperature"], seen["body"]["seed"]), (0.0, 0))
        self.assertEqual([m["role"] for m in seen["body"]["messages"]], ["system", "user"])
        self.assertNotIn("chat_template_kwargs", seen["body"])

    def test_malformed_output_is_scored_not_raised(self):
        self.assertEqual(le.pipeline({"status": "ok", "reason": None, "scenario": "2023-10-31"}, INPUTS),
                         ("malformed", None, None))
        self.assertEqual(le.pipeline({"status": "ok", "reason": None, "scenario": ["x"]}, INPUTS),
                         ("malformed", None, None))
        result = sc.run(BY_ID["q01"]["scenario"], INPUTS)
        good = ex.explain(result)
        for bad in ({**good, "citations": "w9zh-vetq"}, {**good, "claims": {"field": "cap_pct"}},
                    {**good, "claims": ["2.06"]}, {**good, "citations": [None]}):
            row = le.score_phrasing(bad, result, SOURCES)
            self.assertFalse(le.phrasing_passes(row))

    def test_sign_test_matches_lesson_13(self):
        # all b discordant pairs on one side: p = 2 * 2**-b (lesson 13, section 4)
        self.assertEqual(le.sign_test(4, 0), 0.125)
        self.assertEqual(le.sign_test(0, 5), 0.0625)
        self.assertAlmostEqual(le.sign_test(6, 0), 0.03125)
        # 7 against 1: 2 * (1 + 8) / 256
        self.assertAlmostEqual(le.sign_test(7, 1), 18 / 256)
        self.assertEqual(le.sign_test(3, 3), 1.0)
        self.assertEqual(le.sign_test(0, 0), 1.0)

    def test_reasoning_effort_is_sent_and_recorded(self):
        server = lr.Server("http://127.0.0.1:9/v1", "m", reasoning_effort="low")
        self.assertEqual(server.settings["chat_template_kwargs"], {"reasoning_effort": "low"})


if __name__ == "__main__":
    unittest.main()
