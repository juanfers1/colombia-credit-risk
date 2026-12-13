"""The analysis window is the snapshot's own: its newest month ends it.

So a newer snapshot extends every analysis without editing a constant, and the committed
2026-12-03 snapshot keeps its window, January 2015 to September 2026. The tests that
regenerate the committed coverage audit, modeling table, baseline, ridge and components
outputs from that snapshot (test_frozen_audit, test_modeling_table, test_baseline, test_ridge,
test_components) check that the change leaves every published result unchanged.
"""

import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import calibration_fetch as cf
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


class PartialReleaseTests(unittest.TestCase):
    """A newest month that drops reporters is refused before it can enter a score (review of PR #18)."""

    @classmethod
    def setUpClass(cls):
        cls.rows = cov.load_snapshot(ROOT / "data/reference" / (AUDIT["snapshot"]["file"] + ".gz"))
        cls.september = [r for r in cls.rows if r["fecha_corte"].startswith("2026-09")]
        cls.before = [r for r in cls.rows if not r["fecha_corte"].startswith("2026-09")]

    def test_the_committed_newest_month_is_complete(self):
        newest, report = cov.release_check(self.rows)
        self.assertEqual(newest, SEPTEMBER_2026)
        self.assertEqual({name: r["kept"] for name, r in report.items()}, {n: 1 for n in report})
        # The worst earlier month: Multibank (61) stopped after January 2020.
        self.assertAlmostEqual(float(report["empresarial"]["historical_min"]), 0.99895, places=5)

    def test_a_partly_loaded_month_is_refused(self):
        partial = self.before + self.september[:1]
        with self.assertRaisesRegex(cov.IncompleteRelease, "2026-09 looks partially published"):
            cov.last_month(partial)
        with self.assertRaises(cov.IncompleteRelease):
            decision_months(partial)

    def test_one_missing_bank_or_segment_is_refused(self):
        largest = max(self.september, key=lambda r: float(r[cov.GROSS]))
        without_bank = self.before + [r for r in self.september if r["codigo_entidad"] != largest["codigo_entidad"]]
        without_pymes = self.before + [r for r in self.september if str(r["unicap"]) != "21"]
        for rows in (without_bank, without_pymes):
            with self.assertRaises(cov.IncompleteRelease):
                cov.last_month(rows)

    def test_a_bank_with_an_unusable_balance_does_not_count_as_reporting(self):
        largest = max(self.september, key=lambda r: float(r[cov.GROSS]))
        zeroed = [dict(r, **{cov.GROSS: "0"}) if r["codigo_entidad"] == largest["codigo_entidad"] else r
                  for r in self.september]
        with self.assertRaises(cov.IncompleteRelease):
            cov.last_month(self.before + zeroed)

    def test_an_explained_drop_is_accepted(self):
        partial = self.before + self.september[:1]
        with patch.dict(cov.EXPLAINED_DROPS, {"2026-09": "test only"}):
            self.assertEqual(cov.last_month(partial), SEPTEMBER_2026)

    def test_the_allocation_refuses_a_partial_month_before_planning(self):
        from scripts import allocation
        with self.assertRaises(cov.IncompleteRelease):
            allocation.evaluate(self.before + self.september[:1], {"decisions": []})


class RevisionCacheTests(unittest.TestCase):
    """A cached answer is reused only under the source revision it was fetched at."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)
        self.path = self.cache / ("rates-" + hashlib.sha256(b"rates\nselect 1").hexdigest()[:20] + ".json")

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, revision, answer):
        with patch("scripts.calibration_fetch.read_json", return_value=answer) as read:
            rows = cf.query("rates", "select 1", revision, cache=self.cache)
        return rows, read.call_count

    def test_same_revision_reads_the_cache(self):
        self.assertEqual(self.fetch("r1", [{"a": "1"}]), ([{"a": "1"}], 1))
        self.assertEqual(self.fetch("r1", [{"a": "changed"}]), ([{"a": "1"}], 0))

    def test_a_new_revision_or_an_unstamped_cache_is_fetched_again(self):
        self.fetch("r1", [{"a": "1"}])
        self.assertEqual(self.fetch("r2", [{"a": "2"}]), ([{"a": "2"}], 1))
        self.path.write_text(json.dumps([{"a": "old"}]))              # the format before this change
        self.assertEqual(self.fetch("r2", [{"a": "3"}]), ([{"a": "3"}], 1))
        self.assertEqual(json.loads(self.path.read_text()), {"rows_updated_at": "r2", "rows": [{"a": "3"}]})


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
