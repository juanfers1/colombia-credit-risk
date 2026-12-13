"""The demo page is built offline from committed files, and plots exactly what they contain."""

import html
import json
import re
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import demo

ALLOCATIONS = json.loads(demo.ALLOCATIONS.read_text())
PASSIVE = {r["cap_quantile"]: r for r in json.loads(demo.PASSIVE.read_text())["summary"]}
# findings.md, section 2: (breaches of 45, mean quarterly margin to 4 decimals)
FINDINGS_TABLE = {"passive": (0, 1.5542), "carry_forward": (29, 1.6523), "boosting": (25, 1.6496), "buffer_expanding_q0.5": (25, 1.6494),
                  "buffer_expanding_q0.75": (11, 1.6231), "buffer_expanding_q0.9": (2, 1.5942),
                  "perfect_foresight": (0, 1.6442)}


def no_network(*args, **kwargs):
    raise AssertionError("the demo must not open a network connection")


class ChartTests(unittest.TestCase):
    def test_points_are_the_allocation_summary_at_the_75th_percentile_cap(self):
        rows = {(r["model"], r["cap_quantile"]): r for r in ALLOCATIONS["summary"]}
        rows["passive", "0.75"] = dict(PASSIVE["0.75"], dates=PASSIVE["0.75"]["decisions"])
        points = demo.chart_points()
        self.assertEqual([p["model"] for p in points], list(FINDINGS_TABLE))
        for p in points:
            r = rows[(p["model"], "0.75")]
            self.assertEqual((p["breaches"], p["mean_margin_pp"], p["decisions"]),
                             (r["breaches"], r["mean_margin_pp"], r["dates"]))
            self.assertEqual((p["breaches"], round(p["mean_margin_pp"], 4)), FINDINGS_TABLE[p["model"]])

    def test_the_built_page_plots_the_file_values(self):
        with mock.patch.object(socket, "socket", no_network), tempfile.TemporaryDirectory() as tmp:
            page = demo.build(Path(tmp) / "index.html").read_text()
        plotted = {m: (int(b), float(v)) for m, b, v in
                   re.findall(r'data-model="([^"]+)" data-breaches="(\d+)" data-margin="([\d.]+)"', page)}
        rows = {r["model"]: r for r in ALLOCATIONS["summary"] if r["cap_quantile"] == "0.75"}
        rows["passive"] = PASSIVE["0.75"]
        self.assertEqual(plotted, {m: (rows[m]["breaches"], rows[m]["mean_margin_pp"]) for m in FINDINGS_TABLE})

    def test_points_sit_where_their_values_say(self):
        for p in demo.chart_points():
            self.assertAlmostEqual(demo.sx(p["breaches"]),
                                   demo.LEFT + (demo.W - demo.LEFT - demo.RIGHT) * p["breaches"] / demo.X_MAX)
            self.assertTrue(demo.TOP <= demo.sy(p["mean_margin_pp"]) <= demo.H - demo.BOTTOM, p["model"])
            self.assertTrue(0 <= p["breaches"] <= demo.X_MAX, p["model"])

    def test_each_hover_target_reaches_its_own_point(self):
        """Boosting's ring sits under the median buffer's dot: the dot's hit area must not cover the ring."""
        page = demo.OUT.read_text()
        circles = {m: (float(x), float(y), float(hit), float(r)) for m, x, y, hit, r in re.findall(
            r'data-model="([^"]+)"[^>]*><circle class="hit" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/>'
            r'<circle class="dot" cx="[\d.]+" cy="[\d.]+" r="([\d.]+)"', page)}
        bx, by, _, ring = circles["boosting"]
        mx, my, hit, _ = circles["buffer_expanding_q0.5"]
        self.assertLess(((bx - mx) ** 2 + (by - my) ** 2) ** 0.5 + hit, ring)

    def test_the_committed_page_is_the_built_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            fresh = demo.build(Path(tmp) / "index.html").read_text()
        self.assertEqual(demo.OUT.read_text(), fresh)


class PerfectForesightTests(unittest.TestCase):
    """Lesson 9, section 7: a plan that earns more than perfect foresight at its decision breaches."""

    def test_more_margin_than_perfect_foresight_means_a_breach(self):
        for plans in (ALLOCATIONS["plans"], ALLOCATIONS["bank_plans"]):
            bound = {(p["scope"], p["decision"], p["cap_quantile"]): p for p in plans if p["model"] == "perfect_foresight"}
            self.assertTrue(all(p["feasible"] and not p["breach"] for p in bound.values()))
            above = [p for p in plans if p["model"] != "perfect_foresight" and p["feasible"]
                     and p["margin_pp"] > bound[(p["scope"], p["decision"], p["cap_quantile"])]["margin_pp"] + 1e-9]
            self.assertTrue(above)
            self.assertEqual([p for p in above if not p["breach"]], [])
        system_above = [p for p in ALLOCATIONS["plans"] if p["model"] != "perfect_foresight" and p["feasible"] and
                        p["margin_pp"] > next(q["margin_pp"] for q in ALLOCATIONS["plans"] if q["model"] == "perfect_foresight"
                                              and (q["decision"], q["cap_quantile"]) == (p["decision"], p["cap_quantile"])) + 1e-9]
        self.assertEqual(len(system_above), 676)

    def test_no_policy_without_breaches_beats_perfect_foresight_on_average(self):
        rows = {(r["model"], r["cap_quantile"]): r for r in ALLOCATIONS["summary"]}
        for (model, cap), r in rows.items():
            if r["breaches"] == 0:
                self.assertLessEqual(r["mean_margin_pp"], rows[("perfect_foresight", cap)]["mean_margin_pp"], model)


class AssistantTests(unittest.TestCase):
    def test_four_rule_answers_and_one_transfer_question(self):
        cases = demo.assistant_cases()
        self.assertEqual([c["id"] for c in cases], ["q01", "q04", "q11", "q13", "s02"])
        self.assertEqual([c["answers"][0]["status"] for c in cases[:4]], ["ok", "ok", "refuse", "clarify"])
        self.assertTrue(all(c["answers"][0]["correct"] for c in cases[:4]))
        rules, hybrid = cases[4]["answers"]
        self.assertTrue(rules["pipeline"].startswith("Rules"))
        self.assertTrue(hybrid["pipeline"].startswith("Hybrid"))
        self.assertFalse(rules["correct"])
        self.assertEqual(rules["wrong_fields"], {"cap_quantile": ("0.75", "0.5")})
        self.assertTrue(hybrid["correct"])
        self.assertIn("percentil 50", hybrid["text"])

    def test_every_answer_cites_dated_sources(self):
        answers = [a for c in demo.assistant_cases() for a in c["answers"] if a["status"] == "ok"]
        self.assertEqual(len(answers), 4)                          # q01, q04, and both answers to s02
        page = demo.OUT.read_text()
        self.assertEqual(page.count("<p>Fuentes</p>"), len(answers))
        for a in answers:
            self.assertTrue(a["citations"])
            for c in a["citations"]:
                self.assertTrue(c["retrieved_utc"] and c["url"].startswith("https://www.datos.gov.co/"))
                self.assertIn(html.escape(c["passage"]), page)


if __name__ == "__main__":
    unittest.main()
