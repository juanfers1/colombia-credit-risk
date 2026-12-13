"""The passive mix of lesson 9, section 8, and the facts that section relies on."""

import json
import unittest
from decimal import Decimal as D

from scripts import calibration as cal
from scripts import passive

REPORT = passive.ROOT / "docs" / "passive-2026-12-13.json"
ALLOC = json.loads(passive.ALLOCATIONS.read_text())
CALIB = {d["decision"]: d for d in json.loads(passive.CALIBRATION.read_text())["decisions"]}
SYSTEM = [p for p in ALLOC["plans"] if p["scope"] == "system" and p["cap_quantile"] == "0.75"]
REALIZED = {p["decision"]: p["forecast_pct"] for p in SYSTEM if p["model"] == "perfect_foresight"}


class PassiveTests(unittest.TestCase):
    def test_the_committed_report_regenerates(self):
        self.assertEqual(json.loads(REPORT.read_text()), passive.evaluate())

    def test_lesson_numbers(self):
        s = {r["cap_quantile"]: r for r in passive.evaluate()["summary"]}
        self.assertEqual([s[q]["breaches"] for q in ("0.5", "0.75", "0.9")], [3, 0, 0])
        self.assertEqual(s["0.75"]["mean_margin_pp"], 1.554171)
        self.assertEqual((s["0.75"]["least_room_pp"], s["0.75"]["carry_forward_mean_move"]), (0.664286, 0.491428))

    def test_worked_decision(self):
        p = next(r for r in passive.evaluate()["plans"] if (r["decision"], r["cap_quantile"]) == ("2023-10-31", "0.75"))
        self.assertEqual((p["margin_pp"], p["realized_arrears_pct"], p["room_pp"], p["carry_forward_moves"]),
                         (1.915119, 3.59357, 1.317644, 0.836278))


class BindingPlanTests(unittest.TestCase):
    def test_a_binding_plan_breaches_exactly_when_it_underpredicts_its_own_mix(self):
        for model in ("carry_forward", "boosting", "buffer_expanding_q0.9"):
            plans = [p for p in SYSTEM if p["model"] == model]
            binding = [p for p in plans if p["cap_binds"]]
            self.assertEqual(len(binding), 44, model)
            for p in binding:
                short = sum(D(str(p["shares"][s])) * (D(str(REALIZED[p["decision"]][s])) - D(str(p["forecast_pct"][s])))
                            for s in p["shares"])
                self.assertEqual(short > 0, p["breach"], (model, p["decision"]))
            self.assertFalse(any(p["breach"] for p in plans if not p["cap_binds"]))

    def test_the_median_buffer_varies_and_freezing_it_costs_two_breaches(self):
        series = sorted((b["decision"], b["buffer_expanding_q0.5"]) for b in ALLOC["buffers"] if b["scope"] == "system")
        values = [v for _, v in series]
        self.assertEqual((min(values), max(values)), (-0.014877, 0.106306))
        first = D(str(values[0]))
        breaches, total, n = 0, D(0), 0
        for p in (p for p in SYSTEM if p["model"] == "carry_forward"):
            m = {s: D(str(v)) for s, v in CALIB[p["decision"]]["plans"][passive.CONFIG]["margin_pp"].items()}
            plan = cal.solve(m, {s: D(str(v)) + first for s, v in p["forecast_pct"].items()}, D(str(p["cap_pct"])))
            x = plan["shares"]
            breaches += sum(x[s] * D(str(REALIZED[p["decision"]][s])) for s in x) > D(str(p["cap_pct"])) + passive.TOLERANCE
            total, n = total + plan["margin_pp"], n + 1
        self.assertEqual((breaches, round(float(total / n), 4)), (27, 1.6512))


if __name__ == "__main__":
    unittest.main()
