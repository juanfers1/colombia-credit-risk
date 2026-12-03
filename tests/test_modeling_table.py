import hashlib
import json
import unittest
from calendar import monthrange
from datetime import date
from decimal import Decimal
from pathlib import Path

from scripts.coverage import BUCKETS, CURRENT, GROSS, WHERE, load_snapshot
from scripts.modeling_table import CLIENTS, _text, build, to_csv, usable_for_training

ROOT = Path(__file__).resolve().parents[1]


def row(index, gross="100", current="90", buckets=("6", "3", "1", "0"), bank="1", segment="19"):
    year, month = divmod(2015 * 12 + index, 12)
    month += 1
    return {GROSS: gross, CURRENT: current, **dict(zip(BUCKETS, buckets)), CLIENTS: "2",
            "renglon": "5", "codigo_entidad": bank, "nombreentidad": f"Bank {bank}", "unicap": segment,
            "fecha_corte": f"{year}-{month:02}-{monthrange(year, month)[1]:02}T00:00:00.000"}


def by_month(table):
    return {r["month_end"]: r for r in table}


class ModelingTableTests(unittest.TestCase):
    def test_exact_three_calendar_month_join_across_a_missing_period(self):
        # January, February, March and May 2015 are reported; April is missing.
        table, summary = build([row(0), row(1), row(2), row(4, current="80")])
        rows = by_month(table)
        january, february, may = rows[date(2015, 1, 31)], rows[date(2015, 2, 28)], rows[date(2015, 5, 31)]
        self.assertEqual(january["target_month_end"], date(2015, 4, 30))
        self.assertEqual(january["target_status"], "not_reported")
        self.assertIsNone(january["target_ratio_residual"])
        self.assertEqual(february["target_month_end"], date(2015, 5, 31))
        self.assertEqual(february["target_status"], "observed")
        self.assertEqual(february["target_ratio_residual"], Decimal("0.2"))
        self.assertEqual(may["months_since_previous_report"], 2)
        self.assertEqual(summary["full_panel"]["rows_after_reporting_gap"], 1)

    def test_excluded_observation_is_kept_and_cannot_be_a_label(self):
        table, summary = build([row(0), row(3, gross="0", current="0"), row(1, current="120")])
        rows = by_month(table)
        invalid_target, over_gross = rows[date(2015, 4, 30)], rows[date(2015, 2, 28)]
        for record in (invalid_target, over_gross):
            self.assertFalse(record["valid_balance"])
            self.assertIsNone(record["ratio_residual"])
            self.assertIsNone(record["residual_overdue_cop"])
        self.assertEqual(rows[date(2015, 1, 31)]["target_status"], "invalid_balance")
        self.assertFalse(usable_for_training(rows[date(2015, 1, 31)], date(2030, 1, 1)))
        self.assertEqual(summary["full_panel"]["valid_rows"], 1)
        self.assertEqual(summary["full_panel"]["labelled_pairs"], 0)

    def test_label_becomes_usable_only_after_its_assumed_release(self):
        records = [row(1), row(4)]
        february = by_month(build(records, lag=3)[0])[date(2015, 2, 28)]
        self.assertEqual(february["available_on"], date(2015, 5, 31))
        self.assertEqual(february["target_available_on"], date(2015, 8, 31))
        self.assertFalse(usable_for_training(february, date(2015, 8, 30)))
        self.assertTrue(usable_for_training(february, date(2015, 8, 31)))
        faster = by_month(build(records, lag=2)[0])[date(2015, 2, 28)]
        self.assertEqual(faster["target_available_on"], date(2015, 7, 31))

    def test_both_numerators_bucket_gap_and_three_month_plus_measure(self):
        table, summary = build([row(0, gross="200", current="150", buckets=("20", "10", "5", "10"))])
        record = table[0]
        self.assertEqual(record["residual_overdue_cop"], Decimal("50"))
        self.assertEqual(record["bucket_overdue_cop"], Decimal("45"))
        self.assertEqual(record["overdue_3m_plus_cop"], Decimal("25"))
        self.assertEqual(record["bucket_gap_cop"], Decimal("5"))
        self.assertEqual(record["bucket_gap_bp"], Decimal("250"))
        self.assertTrue(record["bucket_gap_over_1_cop"])
        self.assertEqual(record["ratio_3m_plus"], Decimal("0.125"))
        self.assertEqual(record["clients_over_30_days"], Decimal("2"))
        self.assertEqual(summary["full_panel"]["bucket_gaps_over_1_cop"], 1)

    def test_tiny_negative_gap_prints_as_unsigned_zero(self):
        record = build([row(0, gross="10000000000000", current="9999999999990",
                            buckets=("6", "3", "1", "0.02"))])[0][0]
        self.assertEqual(record["bucket_gap_cop"], Decimal("-0.02"))
        self.assertEqual(_text(record["bucket_gap_bp"]), "0.000000")
        self.assertFalse(record["bucket_gap_over_1_cop"])

    def test_month_range_matches_the_frozen_extraction_query(self):
        audit = json.loads((ROOT / "docs/coverage-2026-12-03.json").read_text())
        self.assertEqual(WHERE, audit["snapshot"]["where"])

    def test_unusable_bucket_keeps_the_primary_numerator(self):
        record = build([row(0, buckets=("6", "x", "1", "0"))])[0][0]
        self.assertTrue(record["valid_balance"])
        self.assertEqual(record["ratio_residual"], Decimal("0.1"))
        self.assertIsNone(record["bucket_overdue_cop"])
        self.assertIsNone(record["ratio_3m_plus"])

    def test_beyond_snapshot_is_distinct_from_not_reported(self):
        table, _ = build([row(140)])  # September 2026, the last snapshot month
        self.assertEqual(table[0]["target_status"], "beyond_snapshot")

    def test_rejects_duplicates_and_non_month_ends(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            build([row(0), row(0)])
        bad = row(0)
        bad["fecha_corte"] = "2015-01-30T00:00:00.000"
        with self.assertRaisesRegex(ValueError, "month-end"):
            build([bad])

    def test_output_is_sorted_and_independent_of_input_order(self):
        records = [row(2, bank="10"), row(0, bank="9"), row(1, bank="9", segment="21"), row(0, bank="9", segment="21")]
        first = to_csv(build(records)[0])
        self.assertEqual(first, to_csv(build(list(reversed(records)))[0]))
        keys = [line.split(",")[:5] for line in first.decode().splitlines()[1:]]
        self.assertEqual([k[0] for k in keys], ["9", "9", "9", "10"])

    def test_frozen_snapshot_regenerates_the_recorded_table(self):
        manifest = json.loads((ROOT / "docs/modeling-table-2026-12-03.json").read_text())
        snapshot = ROOT / "data/reference" / f"{manifest['table']['snapshot_sha256']}.json.gz"
        table, summary = build(load_snapshot(snapshot), manifest["publication_lag_months"])
        self.assertEqual(hashlib.sha256(to_csv(table)).hexdigest(), manifest["table"]["sha256"])
        self.assertEqual(summary, {k: v for k, v in manifest.items() if k != "table"})


if __name__ == "__main__":
    unittest.main()
