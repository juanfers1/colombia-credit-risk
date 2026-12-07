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
RESULTS = ROOT / "docs/allocations-2026-12-07.json"                     # all products, as first published
MATCHED = ROOT / "docs/allocations-matched-2026-12-07.json"              # primary: without overdrafts and cards
CALIBRATION_SNAPSHOT = ROOT / "data/reference/calibration-17e9e8d16307.json.gz"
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
        snapshot = cal.load(CALIBRATION_SNAPSHOT)
        excluded = cal.load_bridge(cal.BRIDGE_SNAPSHOT)["outside_f88_products"]
        d = cal.index("2026-09-30")                                       # newest decision, no outcome yet
        full, origins = al.plan_inputs(rows, calibration, [d], snapshot, excluded=excluded)
        cut = [r for r in rows if cal.index(r["fecha_corte"]) <= d - al.LAG]
        self.assertEqual(al.plan_inputs(cut, calibration, [d], snapshot, excluded=excluded)[0], full)
        with self.assertRaises(ValueError):                               # bank margins need the excluded rows
            al.plan_inputs(rows, calibration, [d], snapshot)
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
        report = al.evaluate(load_snapshot(SNAPSHOT), json.loads(al.ALL_PRODUCTS.read_text()),
                             cal.load(CALIBRATION_SNAPSHOT))
        self.assertEqual(json.loads(json.dumps(report)), self.recorded)


class MatchedTests(unittest.TestCase):
    """The primary report, without overdrafts and business cards, against what HANDOFF.md fixed in advance."""
    POLICIES = ("carry_forward", "boosting", "buffer_expanding_q0.5")

    @classmethod
    def setUpClass(cls):
        cls.recorded = json.loads(MATCHED.read_text())
        cls.all_products = json.loads(RESULTS.read_text())
        cls.bridge = json.loads((ROOT / "docs/bridge-2026-12-07.json").read_text())
        cls.counts = {scope: {(s["model"], s["cap_quantile"]): s for s in cls.recorded[key]}
                      for scope, key in (("system", "summary"), ("bank_7", "bank_summary"))}

    def plan(self, model, decision="2023-10-31", cap="0.75", report=None):
        return next(p for p in (report or self.recorded)["plans"] if p["model"] == model
                    and p["decision"] == decision and p["cap_quantile"] == cap)

    def test_generic_properties(self):
        r = self.recorded
        self.assertEqual(r["product_scope"], "matched")
        self.assertEqual({s["dates"] for s in r["summary"] + r["bank_summary"]}, {r["decisions"]})
        self.assertEqual((r["decisions"], r["decisions_planned"]), (45, 48))
        for p in r["plans"] + r["bank_plans"] + r["pending_plans"]:
            self.assertTrue(p["feasible"])
            risk = sum(p["shares"][s] * p["forecast_pct"][s] for s in p["shares"])
            self.assertLessEqual(risk, p["cap_pct"] + 1e-5)
            if p["model"] == "perfect_foresight":
                self.assertFalse(p["breach"])

    def test_breaches_reproduce_lesson_10(self):
        expected = {("system", "0.5"): (31, 29, 29), ("system", "0.75"): (29, 25, 25), ("system", "0.9"): (29, 26, 26),
                    ("bank_7", "0.5"): (24, 22, 23), ("bank_7", "0.75"): (25, 22, 23), ("bank_7", "0.9"): (26, 23, 25)}
        for (scope, q), counts in expected.items():
            self.assertEqual(tuple(self.counts[scope][m, q]["breaches"] for m in self.POLICIES), counts)
        criterion = next(c for c in self.bridge["criteria"] if c["comparison"] == "matched_vs_current")
        for order in criterion["orders"]:
            self.assertEqual({m: self.counts[order["scope"]][m, order["cap_quantile"]]["breaches"] for m in self.POLICIES},
                             order["breaches_new"])
        plans = {(p["scope"], p["decision"], p["model"], p["cap_quantile"]): p
                 for p in self.recorded["plans"] + self.recorded["bank_plans"]}
        for b in self.bridge["plans"]:                       # every plan, not only the counts
            p = plans[b["scope"], b["decision"], b["model"], b["cap_quantile"]]
            self.assertEqual(p["breach"], b["matched"]["breach"])
            for s, share in b["matched"]["shares"].items():
                self.assertAlmostEqual(p["shares"][s], share, delta=2e-6)   # the bridge re-solves rounded forecasts

    def test_bank_margins_equal_lesson_10(self):
        snapshot = cal.load(CALIBRATION_SNAPSHOT)
        excluded = cal.excluded_rows(snapshot, cal.load_bridge(cal.BRIDGE_SNAPSHOT)["outside_f88_products"], "matched")
        banks = cal.cuif_series(cal.cuif_values(snapshot["cuif"]["rows"], cal.ACCOUNTS))
        bank = [m for m in self.bridge["margins"] if m["scope"] == "bank_7"]
        self.assertEqual(len(bank), 45)
        for m in bank:
            margins = al.bank_margins(banks, snapshot, cal.index(m["decision"]), "7", minus=excluded)
            self.assertEqual(cal.rounded(margins), m["matched"])

    def test_conclusions_fixed_in_advance(self):
        for scope, counts in self.counts.items():
            for q in ("0.5", "0.75", "0.9"):
                b = lambda m: counts[m, q]["breaches"]
                self.assertLessEqual(b("boosting"), b("carry_forward"))                       # lesson 8
                self.assertLessEqual(abs(b("buffer_expanding_q0.5") - b("boosting")), 2)       # lesson 9
                self.assertEqual(b("perfect_foresight"), 0)
                for window in ("expanding", "recent"):                                         # buffers trade margin
                    rules = [counts[f"buffer_{window}_q{x}", q] for x in al.BUFFER_QUANTILES]
                    self.assertEqual([r["breaches"] for r in rules], sorted((r["breaches"] for r in rules), reverse=True))
                    self.assertEqual([r["mean_margin_pp"] for r in rules],
                                     sorted((r["mean_margin_pp"] for r in rules), reverse=True))

    def test_lesson_8_worked_decision_and_why_it_changed(self):
        carry, boosting, ridge = self.plan("carry_forward"), self.plan("boosting"), self.plan("ridge")
        self.assertEqual((carry["shares"]["21"], carry["margin_pp"], carry["breach_pp"]), (0.031965, 2.05772, 0.460231))
        self.assertEqual((boosting["shares"]["20"], boosting["margin_pp"]), (0.890234, 2.033871))
        self.assertFalse(boosting["breach"])
        self.assertEqual(self.plan("perfect_foresight")["shares"]["20"], 0.908037)
        self.assertEqual((ridge["shares"]["21"], ridge["margin_pp"], ridge["breach_pp"]), (0.034098, 2.057749, 0.468994))
        before = self.plan("carry_forward", report=self.all_products)                 # all products: all empresarial
        self.assertEqual((before["shares"]["20"], before["breach_pp"]), (1.0, 0.328956))
        self.assertEqual(self.plan("boosting", report=self.all_products)["shares"], boosting["shares"])

    def test_lesson_9_worked_buffer(self):
        median, tightened = self.plan("buffer_expanding_q0.5"), self.plan("buffer_expanding_q0.75")
        self.assertEqual((median["shares"]["21"], median["breach_pp"]), (0.026698, 0.438602))
        self.assertEqual((tightened["shares"]["20"], tightened["margin_pp"]), (0.840769, 2.023318))
        self.assertFalse(tightened["breach"])
        self.assertEqual(self.recorded["buffers"], self.all_products["buffers"])          # errors, not margins

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes minutes")
    def test_recorded_results_regenerate(self):
        report = al.evaluate(load_snapshot(SNAPSHOT), json.loads(al.CALIBRATION.read_text()),
                             cal.load(CALIBRATION_SNAPSHOT),
                             excluded=cal.load_bridge(cal.BRIDGE_SNAPSHOT)["outside_f88_products"])
        self.assertEqual(json.loads(json.dumps(report)), self.recorded)


if __name__ == "__main__":
    unittest.main()
