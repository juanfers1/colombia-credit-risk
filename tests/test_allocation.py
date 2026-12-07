import json
import os
import unittest
from decimal import Decimal
from pathlib import Path

from scripts import allocation as al
from scripts import calibration as cal
from scripts.coverage import load_snapshot

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"
RESULTS = ROOT / "docs/allocations-2026-12-07.json"
D = Decimal


class LogicTests(unittest.TestCase):
    def test_segment_views_weight_forecasts_and_separate_denominators(self):
        origins = {("1", "pymes"): {"weight_gross_cop": 100.0, "outcome_pp": 5.0},
                   ("2", "pymes"): {"weight_gross_cop": 300.0, "outcome_pp": 10.0},
                   ("3", "pymes"): {"weight_gross_cop": 100.0, "outcome_pp": None}}   # no report at d + 3
        predictions = {"m": {("1", "pymes"): 4.0, ("2", "pymes"): 8.0, ("3", "pymes"): 2.0}}
        book = {(10, "1", "21"): (D(200), D(10)), (10, "2", "21"): (D(300), D(30))}
        self.assertEqual(al.segment_forecasts(predictions, origins)["21"]["m"], D(6))  # (400+2400+200)/500
        view = al.segment_outcomes(origins, book, 10)["21"]
        self.assertEqual(view["realized"], D(8))                          # 100 * 40 / 500: realized growth
        self.assertEqual(view["frozen"], D(10))                           # 100 * 40 / 400: origin gross

    def test_buffers_use_only_errors_public_at_the_decision(self):
        errors = {d: {"19": D(d), "20": D(d), "21": D(d)} for d in range(100, 131)}
        b = al.buffers(errors, 130)                                       # usable: d' + 6 <= 130
        self.assertEqual(b["buffer_expanding_q0.5"], D(112))              # median of 100..124
        self.assertEqual(b["buffer_expanding_q0.9"], D(122))              # ceil(0.9 * 75) = 68th of 75
        later = al.buffers(errors, 154)                                   # usable: 100..130 (all 31 dates)
        self.assertEqual(later["buffer_expanding_q0.5"], D(115))          # 47th of 93
        self.assertEqual(later["buffer_recent_q0.5"], D(118))             # 36th of 72: dates 107..130
        self.assertIsNone(al.buffers(errors, 105)["buffer_expanding_q0.5"])

    def test_a_uniform_buffer_is_a_tighter_cap(self):
        margins, risks = {"19": D("2.6"), "20": D("3.1"), "21": D("3.0")}, {"19": D(2), "20": D(5), "21": D(9)}
        for b in (D("0.3"), D("-0.2"), D("1.1")):
            shifted = cal.solve(margins, {s: r + b for s, r in risks.items()}, D("4.9"))
            tighter = cal.solve(margins, risks, D("4.9") - b)
            self.assertEqual(shifted["shares"], tighter["shares"])

    def test_a_plan_at_its_cap_does_not_breach(self):
        view = {"19": {"realized": D(2), "frozen": D(2)}, "20": {"realized": D(8), "frozen": D(9)}}
        plan = cal.solve({"19": D(1), "20": D(2)}, {"19": D(2), "20": D(8)}, D(5))
        scored = al.score_plan(plan, view, {"19": D(1), "20": D(2)}, D(5))
        self.assertFalse(scored["breach"])
        self.assertTrue(scored["breach_only_if_frozen"])                  # 0.5*2 + 0.5*9 = 5.5 > 5

    def test_newey_west_matches_hand_calculation(self):
        mean, se = al.newey_west([1.0, 3.0, 2.0, 4.0], lag=1)
        # e = (-1.5, 0.5, -0.5, 1.5); gamma0 = 5/4; gamma1 = (-0.75 - 0.25 - 0.75)/4 = -7/16
        # var = 5/4 + 2 * (1/2) * (-7/16) = 13/16; se = sqrt(13/16 / 4)
        self.assertEqual(mean, 2.5)
        self.assertAlmostEqual(se, (13 / 64) ** 0.5, places=12)


class DecisionDateTests(unittest.TestCase):
    def test_plan_inputs_ignore_every_record_after_the_newest_public_month(self):
        rows = load_snapshot(SNAPSHOT)
        calibration = json.loads(al.CALIBRATION.read_text())
        snapshot = cal.load(ROOT / "data/reference/calibration-17e9e8d16307.json.gz")
        d = cal.index("2026-09-30")                                       # newest decision, no outcome yet
        full, origins = al.plan_inputs(rows, calibration, [d], snapshot)
        cut = [r for r in rows if cal.index(r["fecha_corte"]) <= d - al.LAG]
        self.assertEqual(al.plan_inputs(cut, calibration, [d], snapshot)[0], full)
        self.assertTrue(origins[d] and all(p["outcome_pp"] is None for p in origins[d].values()))
        self.assertEqual(set(full[d]), {"system", "bank_7"})
        self.assertEqual(set(full[d]["system"]["forecast"]), {*al.MODELS, *al.BUFFERS})


class RecordedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recorded = json.loads(RESULTS.read_text())

    def test_models_are_scored_on_the_same_dates(self):
        counts = {(s["model"], s["cap_quantile"]): s["dates"] for s in self.recorded["summary"]}
        self.assertEqual(set(counts.values()), {self.recorded["decisions"]})

    def test_perfect_foresight_never_breaches(self):
        self.assertTrue(all(not p["breach"] for p in self.recorded["plans"] + self.recorded["bank_plans"]
                            if p["model"] == "perfect_foresight" and p["feasible"]))

    def test_every_plan_respects_its_forecast(self):
        for p in self.recorded["plans"] + self.recorded["bank_plans"]:
            if p["feasible"]:
                risk = sum(p["shares"][s] * p["forecast_pct"][s] for s in p["shares"])
                self.assertLessEqual(risk, p["cap_pct"] + 1e-5)

    def test_frozen_counts_agree_with_plans(self):
        for summary, plans in (("summary", "plans"), ("bank_summary", "bank_plans")):
            for s in self.recorded[summary]:
                rows = [p for p in self.recorded[plans] if p["model"] == s["model"]
                        and p["cap_quantile"] == s["cap_quantile"] and p["feasible"]]
                frozen = sum(p["frozen_arrears_pct"] > p["cap_pct"] + 1e-9 for p in rows)
                self.assertEqual(s["frozen_breaches"], frozen)
                self.assertGreaterEqual(s["frozen_breaches"], s["breach_only_if_frozen"])

    def test_lesson_8_worked_decision(self):
        plans = {p["model"]: p for p in self.recorded["plans"]
                 if p["decision"] == "2023-10-31" and p["cap_quantile"] == "0.75"}
        carry, boosting, ridge = plans["carry_forward"], plans["boosting"], plans["ridge"]
        self.assertEqual(carry["shares"]["20"], 1.0)
        self.assertAlmostEqual(carry["breach_pp"], 0.328956, places=6)
        self.assertAlmostEqual(boosting["shares"]["20"], 0.890234, places=6)
        self.assertAlmostEqual(boosting["margin_pp"], 3.038894, places=6)
        self.assertFalse(boosting["breach"])
        self.assertTrue(ridge["breach"])                                  # the check: ridge holds all empresarial
        self.assertAlmostEqual(plans["perfect_foresight"]["shares"]["20"], 0.908037, places=6)

    def test_lesson_9_worked_buffer(self):
        plans = {p["model"]: p for p in self.recorded["plans"]
                 if p["decision"] == "2023-10-31" and p["cap_quantile"] == "0.75"}
        buffer = [b for b in self.recorded["buffers"] if b["scope"] == "system" and b["decision"] == "2023-10-31"][0]
        self.assertAlmostEqual(buffer["buffer_expanding_q0.75"], 0.512123, places=6)
        self.assertTrue(plans["buffer_expanding_q0.5"]["breach"])
        tightened = plans["buffer_expanding_q0.75"]
        self.assertAlmostEqual(tightened["shares"]["20"], 0.840769, places=6)
        self.assertAlmostEqual(tightened["margin_pp"], 3.013943, places=6)
        self.assertFalse(tightened["breach"])

    def test_pending_decisions_are_planned_but_not_scored(self):
        pending = self.recorded["pending_plans"]
        self.assertEqual({p["decision"] for p in pending}, {"2026-07-31", "2026-08-31", "2026-09-30"})
        self.assertTrue(all("breach" not in p and p["model"] != "perfect_foresight" for p in pending))
        self.assertEqual(self.recorded["decisions_planned"], 48)

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes minutes")
    def test_recorded_results_regenerate(self):
        report = al.evaluate(load_snapshot(SNAPSHOT), json.loads(al.CALIBRATION.read_text()),
                             cal.load(ROOT / "data/reference/calibration-17e9e8d16307.json.gz"))
        self.assertEqual(json.loads(json.dumps(report)), self.recorded)


if __name__ == "__main__":
    unittest.main()
