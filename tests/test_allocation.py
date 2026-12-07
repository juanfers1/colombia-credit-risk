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
    def test_segment_view_weights_forecasts_and_separates_denominators(self):
        origins = {("1", "pymes"): {"weight_gross_cop": 100.0}, ("2", "pymes"): {"weight_gross_cop": 300.0}}
        predictions = {"m": {("1", "pymes"): 4.0, ("2", "pymes"): 8.0}}
        book = {(10, "1", "21"): (D(200), D(10)), (10, "2", "21"): (D(300), D(30))}
        view = al.segment_view(predictions, origins, book, 10)["21"]
        self.assertEqual(view["forecast"]["m"], D(7))                     # (100*4 + 300*8) / 400
        self.assertEqual(view["realized"], D(8))                          # 100 * 40 / 500: realized growth
        self.assertEqual(view["frozen"], D(10))                           # 100 * 40 / 400: origin gross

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

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes minutes")
    def test_recorded_results_regenerate(self):
        report = al.evaluate(load_snapshot(SNAPSHOT), json.loads(al.CALIBRATION.read_text()),
                             cal.load(ROOT / "data/reference/calibration-17e9e8d16307.json.gz"))
        self.assertEqual(json.loads(json.dumps(report)), self.recorded)


if __name__ == "__main__":
    unittest.main()
