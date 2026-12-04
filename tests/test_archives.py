import json
import os
import struct
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from scripts import boosting, components, ridge
from scripts.archives import MANIFEST, PINNED, extract, load_panel, read_workbook
from scripts.compare_archives import compare
from scripts.coverage import load_snapshot
from scripts.modeling_table import build, month_end
from scripts.realtime import (as_rows, candidate_dates, evaluate, feasible, generated, revisions)
from scripts.xls import _rk, _Segments

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"
RESULTS = ROOT / "docs/realtime-2026-12-04.json"


class XlsTests(unittest.TestCase):
    def test_rk_numbers(self):
        self.assertEqual(_rk((1234 << 2) | 2), 1234)                     # integer
        self.assertEqual(_rk((1234 << 2) | 3), 12.34)                    # integer / 100
        self.assertEqual(_rk(((1 << 30) - 5) << 2 | 2), -5)              # negative integer
        high = struct.unpack("<Q", struct.pack("<d", 2.5))[0] >> 32
        self.assertEqual(_rk(high & 0xFFFFFFFC), 2.5)                   # truncated double

    def test_string_split_across_continue_restates_width(self):
        # "Pymes" starts as 8-bit text, then a CONTINUE record switches to UTF-16.
        reader = _Segments([b"Pym", b"\x01" + "es".encode("utf-16-le")])
        self.assertEqual(reader.chars(5, 0), "Pymes")


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text())
        cls.panel = load_panel()

    def test_manifest_covers_every_month_once(self):
        months = [w["month"] for w in self.manifest["workbooks"]]
        self.assertEqual(len(months), 104)
        self.assertEqual(len(set(months)), 104)
        self.assertEqual((months[0], months[-1]), ("2015-01", "2023-08"))

    def test_every_workbook_reproduces_its_published_indicator(self):
        worst = {r["month"]: max(abs(c["rebuilt_minus_published_bp"]) for c in r["checks"])
                 for r in self.panel["releases"]}
        self.assertLess(max(worst.values()), 1)
        self.assertEqual(sorted(m for m, w in worst.items() if w > 1e-6),
                         ["2015-01", "2015-02", "2015-03", "2016-10", "2017-08"])

    def test_2023_cells_match_the_existing_reconciliation(self):
        rows = load_snapshot(SNAPSHOT)
        for month, identifier in (("2023-07", "1068330"), ("2023-08", "1068637")):
            path = PINNED / f"{identifier}.xlsx"
            _, records = extract(path.read_bytes(), month)
            for check in compare(rows, path, month):
                code = {"corporativo": "19", "empresarial": "20", "pymes": "21"}[check["segment"]]
                selected = [r for r in records if r["segment_code"] == code]
                # compare_archives sums the 17-digit text Excel writes; extract() keeps the
                # shortest decimal of the same double, so the sums agree to a fraction of a peso.
                for field, column in (("gross", "workbook_gross_cop"), ("current", "workbook_current_cop")):
                    self.assertLess(abs(sum(Decimal(r[field]) for r in selected) - Decimal(check[column])),
                                    Decimal("0.01"))

    def test_month_label_must_match(self):
        with self.assertRaisesRegex(ValueError, "not 2023-07"):
            extract((PINNED / "1068637.xlsx").read_bytes(), "2023-07")

    def test_legacy_and_current_formats_read_alike(self):
        sheets = read_workbook((PINNED / "1068330.xlsx").read_bytes())
        self.assertEqual(sheets["Bancos"][3, 1], "Fecha de Balance: 2023-07-31")


class AvailabilityTests(unittest.TestCase):
    RELEASED = {2020 * 12 + 4: date(2020, 10, 23), 2020 * 12 + 5: date(2020, 10, 23),
                2020 * 12 + 6: date(2020, 10, 23)}

    def test_a_workbook_generated_after_the_decision_is_unavailable(self):
        september = 2020 * 12 + 8                     # newest month at lag 3 is June 2020
        self.assertFalse(feasible(september, 3, self.RELEASED, 0))
        october = 2020 * 12 + 9                       # 31 October 2020, after the 23 October generation
        self.assertTrue(feasible(october, 3, self.RELEASED, 0))
        self.assertFalse(feasible(october, 3, self.RELEASED, 31))

    def test_later_release_cannot_change_an_earlier_forecast(self):
        records = load_panel()["records"]
        decision = 2021 * 12 + 11                     # 31 December 2021; newest month at lag 3 is September
        later = "2021-10"                             # first unpublished month under the lag
        altered = [dict(r, current=str(Decimal(r["current"]) / 2)) if r["month"] == later else r
                   for r in records]
        outputs = []
        for rows in (as_rows(records), as_rows(altered)):
            direct, carry, dated, _ = components.forecasts(rows, "forecast_3m", 3, "full", [decision])
            boosted = boosting.evaluate_boosting(rows, "forecast_3m", 3, "full", [decision])[0]
            outputs.append([[p["prediction_pp"] for p in by_date[decision]]
                            for by_date in (carry, direct, boosted, dated["gross_only"], dated["selected"])])
        self.assertEqual(outputs[0], outputs[1])
        table, _ = build(as_rows(altered), 3, 6)
        self.assertTrue(any(r["month_end"] == month_end(2021 * 12 + 9) for r in table))

    def test_candidate_dates_need_an_archived_origin_and_target(self):
        released = generated(load_panel()["releases"])
        dates = candidate_dates(3, 3, released)
        self.assertEqual((month_end(dates[0]), month_end(dates[-1])), (date(2017, 12, 31), date(2023, 5, 31)))

    def test_a_missing_target_workbook_removes_the_date(self):
        released = generated(load_panel()["releases"])
        target = 2020 * 12 + 5                        # June 2020, the target of the 31 March 2020 decision
        gap = {m: g for m, g in released.items() if m != target}
        self.assertIn(target - 3, candidate_dates(3, 3, released))
        self.assertNotIn(target - 3, candidate_dates(3, 3, gap))

    def test_an_empty_decision_list_scores_no_dates(self):
        direct, carry, dated, choices = components.forecasts(as_rows(load_panel()["records"]),
                                                             "forecast_3m", 3, "full", [])
        self.assertEqual((direct, carry, choices), ({}, {}, []))
        self.assertTrue(all(by_date == {} for by_date in dated.values()))


class FrozenRealtimeTests(unittest.TestCase):
    def setUp(self):
        self.recorded = json.loads(RESULTS.read_text())

    def test_revisions_regenerate(self):
        self.assertEqual(revisions(load_snapshot(SNAPSHOT), load_panel()["records"]),
                         self.recorded["revisions"])

    def test_every_model_is_scored_on_the_same_pairs(self):
        groups = {}
        for r in self.recorded["results"]:
            key = (r["target"], r["lag_months"], r["release_delay_days"], r["truth"])
            groups.setdefault(key, set()).add((r["pairs"], r.get("decision_dates")))
        self.assertTrue(all(len(v) == 1 for v in groups.values()))

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes minutes")
    def test_recorded_results_regenerate(self):
        regenerated = evaluate(load_snapshot(SNAPSHOT), load_panel())
        self.assertEqual(regenerated, {k: v for k, v in self.recorded.items() if k != "snapshot_sha256"})


if __name__ == "__main__":
    unittest.main()
