"""The analysis window is the snapshot's own: its newest month ends it.

So a newer snapshot extends every analysis without editing a constant, and the committed
2026-12-03 snapshot keeps its window, January 2015 to September 2026. The tests that
regenerate the committed coverage audit, modeling table, baseline, ridge and components
outputs from that snapshot (test_frozen_audit, test_modeling_table, test_baseline, test_ridge,
test_components) check that the change leaves every published result unchanged.
"""

import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import coverage as cov
from scripts.baseline import decision_months
from scripts.modeling_table import build, month_index
from tests.test_modeling_table import by_month, row

ROOT = Path(__file__).resolve().parents[1]
AUDIT = json.loads((ROOT / "docs/coverage-2026-12-03.json").read_text())
SEPTEMBER_2026 = 2026 * 12 + 8


class CommittedSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = cov.load_snapshot(ROOT / "data/reference" / (AUDIT["snapshot"]["file"] + ".gz"))

    def test_the_committed_window_ends_in_september_2026(self):
        self.assertEqual(cov.last_month(self.rows), SEPTEMBER_2026)
        self.assertEqual(cov.LAST_MONTH, SEPTEMBER_2026)
        self.assertEqual(cov.where(), AUDIT["snapshot"]["where"])
        dates = decision_months(self.rows)
        self.assertEqual((dates[0], dates[-1], len(dates)), (2017 * 12 + 11, 2026 * 12 + 5, 103))

    def test_a_shorter_snapshot_ends_its_own_window_earlier(self):
        """Real rows, with September 2026 left out: the decisions stop one month earlier."""
        shorter = [r for r in self.rows if not r["fecha_corte"].startswith("2026-09")]
        self.assertEqual(cov.last_month(shorter), SEPTEMBER_2026 - 1)
        self.assertEqual(decision_months(shorter)[-1], 2026 * 12 + 4)          # May 2026
        full, short = cov.summarize(self.rows), cov.summarize(shorter)
        # A bank complete through September is also complete through August.
        self.assertGreaterEqual(short["complete_codes_all_segments"], full["complete_codes_all_segments"])


class NewerMonthTests(unittest.TestCase):
    """Synthetic rows (logic only): one bank, one segment, months 0..n-1 from January 2015."""

    def test_a_later_month_turns_a_pending_label_into_an_observed_one(self):
        horizon = 3
        before, _ = build([row(m) for m in range(10)], 3, horizon)
        after, _ = build([row(m) for m in range(11)], 3, horizon)
        # Months run January–October 2015, then January–November. August's label is November.
        self.assertEqual(by_month(before)[date(2015, 8, 31)]["target_status"], "beyond_snapshot")
        self.assertEqual(by_month(after)[date(2015, 8, 31)]["target_status"], "observed")
        self.assertEqual(by_month(before)[date(2015, 7, 31)]["target_status"], "observed")

    def test_completeness_is_judged_over_the_snapshot_window(self):
        rows = [row(m, segment=s) for m in range(6) for s in ("19", "20", "21")]
        rows += [row(m, bank="2", segment=s) for m in range(5) for s in ("19", "20", "21")]
        table, _ = build(rows, 3, 3)
        complete = {r["bank_code"] for r in table if r["balanced_panel"]}
        self.assertEqual(complete, {"1"})                                # bank 2 lacks the newest month
        self.assertEqual(cov.summarize(rows)["complete_codes_all_segments"], 1)

    def test_last_month_reads_reporting_rows_only(self):
        rows = [row(0), dict(row(5), renglon="10")]
        self.assertEqual(cov.last_month(rows), 2015 * 12)
        with self.assertRaisesRegex(ValueError, "no reporting rows"):
            cov.last_month([dict(row(0), renglon="10")])


class ExtractionWindowTests(unittest.TestCase):
    def test_parse_month(self):
        self.assertEqual(cov.parse_month("2026-10"), SEPTEMBER_2026 + 1)
        with self.assertRaises(ValueError):
            cov.parse_month("2026-13")

    @patch("scripts.coverage.read_json")
    def test_fetch_through_a_later_month(self, read):
        metadata = {"rowsUpdatedAt": 1}
        read.side_effect = [metadata, [], metadata]
        list(cov.fetch_rows(cov.parse_month("2026-12")))
        where = parse_qs(urlsplit(read.call_args_list[1].args[0]).query)["$where"][0]
        self.assertIn("fecha_corte < '2027-01-01T00:00:00'", where)
        self.assertIn("fecha_corte >= '2015-01-01T00:00:00'", where)


if __name__ == "__main__":
    unittest.main()
