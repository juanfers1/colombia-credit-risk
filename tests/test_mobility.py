"""Lesson 9, section 9: the allocation with a monthly limit on how much of the book moves."""

import json
import os
import random
import unittest
from fractions import Fraction as F
from itertools import product
from pathlib import Path

from scripts import coverage as cov
from scripts import lp
from scripts import mobility as mob
from scripts import passive

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"
REPORT = ROOT / "docs" / "mobility-2026-12-13.json"
ALLOCATIONS = json.loads((ROOT / "docs" / "allocations-matched-2026-12-07.json").read_text())


class SolverTests(unittest.TestCase):
    """Logic checks on hand-solvable inputs (synthetic numbers, as AGENTS.md allows for unit tests)."""
    M = {"19": F(1), "20": F(2), "21": F(3)}
    R = {"19": F(2), "20": F(5), "21": F(9)}
    P = {"19": F(6, 10), "20": F(2, 10), "21": F(2, 10)}

    def test_the_lesson_check(self):
        x, infeasible = mob.solve(self.M, self.R, F(5), self.P, F(1, 10))
        self.assertEqual((x, infeasible), ({"19": F(1, 2), "20": F(1, 5), "21": F(3, 10)}, False))
        x, infeasible = mob.solve(self.M, self.R, F(3), self.P, F(1, 10))
        self.assertEqual((x, infeasible), ({"19": F(7, 10), "20": F(1, 5), "21": F(1, 10)}, True))

    def test_no_limit_is_the_unrestricted_corner(self):
        x, _ = mob.solve(self.M, self.R, F(5), self.P, None)
        self.assertEqual(x, {"19": F(0), "20": F(1), "21": F(0)})   # margin 2 beats 13/7 for 4/7, 0, 3/7

    def test_eight_half_planes_are_the_l1_ball(self):
        rng = random.Random(0)
        for _ in range(200):
            z = [F(rng.randint(-50, 50), 7) for _ in range(3)]
            self.assertEqual(max(sum(s * v for s, v in zip(sigma, z)) for sigma in product((-1, 1), repeat=3)),
                             sum(abs(v) for v in z))


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = cov.load_snapshot(SNAPSHOT)
        cls.report = mob.rounded(mob.evaluate(cls.rows, lookahead=False))
        cls.committed = json.loads(REPORT.read_text())

    def test_the_committed_report_regenerates(self):
        expected = dict(self.committed, perfect_foresight_lookahead=[])
        self.assertEqual(expected, self.report)

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes about 40 seconds")
    def test_the_committed_lookahead_regenerates(self):
        self.assertEqual(self.committed, mob.rounded(mob.evaluate(self.rows)))

    def test_delta_is_calibrated_before_the_first_decision(self):
        c = self.report["delta_calibration"]
        self.assertEqual(c["report_months"], ["2015-01", "2022-07"])
        self.assertEqual(c["deltas"], {"median": 0.005716, "p90": 0.018763, "p99": 0.054956})

    def test_no_limit_reproduces_the_unrestricted_plans(self):
        ref = {(r["model"], r["cap_quantile"]): r for r in ALLOCATIONS["summary"]}
        rows = [r for r in self.report["summary"] if r["delta"] == "unbounded"]
        self.assertEqual(len(rows), 18)
        for r in rows:
            a = ref[r["model"], r["cap_quantile"]]
            self.assertEqual((r["breaches"], r["mean_margin_pp"]), (a["breaches"], a["mean_margin_pp"]))
        plans = {(p["model"], p["decision"]): p for p in ALLOCATIONS["plans"]
                 if p["scope"] == "system" and p["cap_quantile"] == "0.75"}
        for path in (p for p in self.report["paths"] if p["delta"] == "unbounded"):
            for plan in path["plans"]:
                for s, v in plan["shares"].items():
                    self.assertAlmostEqual(v, plans[path["model"], plan["decision"]]["shares"][s], delta=2e-6)  # both rounded to 6

    def test_bounded_plans_respect_the_limit(self):
        deltas = self.report["delta_calibration"]["deltas"]
        for path in (p for p in self.report["paths"] if p["delta"] != "unbounded"):
            self.assertTrue(all(plan["moved"] <= deltas[path["delta"]] for plan in path["plans"]), path["delta"])

    def test_perfect_foresight_breaches_exactly_when_it_cannot_reach_the_cap(self):
        for r in self.report["summary"]:
            if r["model"] == "perfect_foresight":
                self.assertEqual(r["breaches"], r["infeasible"], (r["delta"], r["cap_quantile"]))

    def test_lesson_table(self):
        got = {(r["delta"], r["model"]): (r["breaches"], round(r["mean_margin_pp"], 4))
               for r in self.report["summary"] if r["cap_quantile"] == "0.75"}
        self.assertEqual([got[d, "carry_forward"] for d in ("median", "p90", "p99", "unbounded")],
                         [(13, 1.5954), (21, 1.6042), (30, 1.6239), (29, 1.6523)])
        self.assertEqual([got[d, "buffer_expanding_q0.9"] for d in ("median", "p90", "p99", "unbounded")],
                         [(0, 1.5615), (0, 1.5637), (2, 1.5773), (2, 1.5942)])
        self.assertEqual([got[d, "perfect_foresight"] for d in ("median", "p90", "p99", "unbounded")],
                         [(9, 1.596), (8, 1.6037), (2, 1.6217), (0, 1.6442)])


class LookaheadTests(unittest.TestCase):
    """Lesson 9, section 10: planning several months at once with the realized ratios."""

    @classmethod
    def setUpClass(cls):
        from fractions import Fraction
        cal = {d["decision"]: d for d in json.loads(passive.CALIBRATION.read_text())["decisions"]}
        pf = sorted((p for p in ALLOCATIONS["plans"] if p["scope"] == "system" and p["cap_quantile"] == "0.75"
                     and p["model"] == "perfect_foresight"), key=lambda p: p["decision"])
        cls.M = [{s: Fraction(str(v)) for s, v in cal[p["decision"]]["plans"][passive.CONFIG]["margin_pp"].items()}
                 for p in pf]
        cls.R = [{s: Fraction(str(v)) for s, v in p["forecast_pct"].items()} for p in pf]
        cls.C = [Fraction(str(p["cap_pct"])) for p in pf]
        report = json.loads(REPORT.read_text())
        cls.start = {s: Fraction(str(v)) for s, v in report["start"]["mix"].items()}
        cls.delta = Fraction(str(report["delta_calibration"]["deltas"]["p90"]))
        cls.lookahead = {(r["delta"], r["cap_quantile"], r["horizon_months"]): (r["breaches"], r["mean_margin_pp"])
                         for r in report["perfect_foresight_lookahead"]}
        cls.fixed = {r["cap_quantile"]: (r["breaches"], r["mean_margin_pp"]) for r in report["fixed_start"]}

    def test_the_full_horizon_oracle(self):
        path, excess = mob.plan_path(self.M, self.R, self.C, self.start, self.delta)
        margin = sum(sum(m[s] * x[s] for s in mob.SEGMENTS) for m, x in zip(self.M, path)) / len(path)
        self.assertEqual((sum(e > 0 for e in excess), round(float(margin), 6)), (0, 1.607382))
        self.assertEqual(self.lookahead["p90", "0.75", "full"], (0, 1.607382))
        self.assertTrue(all(mob.moved(a, b) <= self.delta for a, b in zip([self.start] + path, path)))

    def test_the_value_of_information_over_the_fixed_mix(self):
        self.assertEqual(self.fixed["0.75"], (0, 1.570457))
        self.assertEqual(self.fixed["0.5"][0], 25)
        self.assertAlmostEqual(self.lookahead["p90", "0.75", "full"][1] - self.fixed["0.75"][1], 0.036925, places=6)

    def test_one_month_of_lookahead_is_the_one_period_plan(self):
        one = {(r["delta"], r["cap_quantile"]): (r["breaches"], r["mean_margin_pp"])
               for r in json.loads(REPORT.read_text())["summary"] if r["model"] == "perfect_foresight"}
        for (d, q, h), v in self.lookahead.items():
            if h == 1:
                self.assertEqual(v, one[d, q], (d, q))

    def test_three_months_of_lookahead_avoid_every_breach_at_the_primary_pace(self):
        self.assertEqual([self.lookahead["p90", q, 3][0] for q in ("0.5", "0.75", "0.9")], [0, 0, 0])
        self.assertEqual(self.lookahead["p90", "0.75", 1][0], 8)


class TwoMonthExampleTests(unittest.TestCase):
    """The check of lesson 9, section 10 (synthetic inputs)."""

    def test_the_two_month_plan(self):
        m, r, p = {"19": F(1), "20": F(2), "21": F(3)}, {"19": F(2), "20": F(5), "21": F(9)}, \
            {"19": F(3, 5), "20": F(1, 5), "21": F(1, 5)}
        path, excess = mob.plan_path([m, m], [r, r], [F(5), F(17, 5)], p, F(1, 10))
        self.assertEqual(path, [{"19": F(37, 70), "20": F(3, 10), "21": F(6, 35)},
                                {"19": F(22, 35), "20": F(3, 10), "21": F(1, 14)}])
        self.assertEqual(excess, [0, 0])
        self.assertEqual(sum(m[s] * x[s] for x in path for s in m), F(216, 70))
        x1, _ = mob.solve(m, r, F(5), p, F(1, 10))
        x2, infeasible = mob.solve(m, r, F(17, 5), x1, F(1, 10))
        self.assertEqual((x1, sum(r[s] * x2[s] for s in r), infeasible),
                         ({"19": F(1, 2), "20": F(1, 5), "21": F(3, 10)}, F(4), True))


class SimplexTests(unittest.TestCase):
    def test_textbook_problem(self):
        self.assertEqual(lp.maximize({0: 3, 1: 5}, [({0: 1}, 4), ({1: 2}, 12), ({0: 3, 1: 2}, 18)], 2),
                         (F(36), [F(2), F(6)]))

    def test_phase_one_and_infeasibility(self):
        value, x = lp.maximize({0: 1, 1: 1}, [({0: 1, 1: 1}, 4), ({0: -1}, -1), ({1: -1}, -2)], 2)
        self.assertEqual(value, 4)
        self.assertTrue(x[0] >= 1 and x[1] >= 2 and x[0] + x[1] == 4)
        with self.assertRaises(lp.Infeasible):
            lp.maximize({0: 1}, [({0: 1}, 1), ({0: -1}, -2)], 1)

    def test_agrees_with_vertex_enumeration(self):
        rng = random.Random(1)
        for _ in range(300):
            m = {s: F(rng.randint(100, 300), 100) for s in mob.SEGMENTS}
            r = {s: F(rng.randint(100, 1000), 100) for s in mob.SEGMENTS}
            w = [rng.randint(1, 10) for _ in range(3)]
            p = {s: F(v, sum(w)) for s, v in zip(mob.SEGMENTS, w)}
            cap, delta = F(rng.randint(200, 900), 100), F(rng.randint(1, 30), 100)
            x, infeasible = mob.solve(m, r, cap, p, delta)
            rows = [(dict(enumerate(a)), b) for a, b in mob.constraints(r, cap, p, delta)]
            try:
                value, _ = lp.maximize({0: m["20"] - m["19"], 1: m["21"] - m["19"]}, rows, 2)
            except lp.Infeasible:
                self.assertTrue(infeasible)
                continue
            self.assertFalse(infeasible)
            self.assertEqual(value + m["19"], sum(m[s] * x[s] for s in mob.SEGMENTS))


if __name__ == "__main__":
    unittest.main()
