import unittest
from calendar import monthrange

from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from scripts.coverage import BUCKETS, CURRENT, GROSS, fetch_rows, summarize


def row(index, bank="1", segment="19"):
    year, month = divmod(2015 * 12 + index, 12)
    month += 1
    day = monthrange(year, month)[1]
    return {GROSS: "100.10", CURRENT: "90", **dict(zip(BUCKETS, ["10.10", "0", "0", "0"])),
            "renglon": "5", "codigo_entidad": bank, "unicap": segment, "fecha_corte": f"{year}-{month:02}-{day:02}"}


class CoverageTests(unittest.TestCase):
    def test_across_year_with_lag_history(self):
        result = summarize(row(i) for i in range(16))
        self.assertEqual(result["three_month_pairs"], 13)
        self.assertEqual(result["pairs_with_twelve_prior_months"], 1)

    def test_gaps_and_other_series_do_not_supply_labels(self):
        result = summarize([row(0), row(1), row(2), row(4), row(3, bank="2"), row(3, segment="20")])
        self.assertEqual(result["three_month_pairs"], 1)
        self.assertEqual(result["bank_codes"], 2)

    def test_balanced_panel(self):
        records = [row(i, segment=s) for i in range(141) for s in ("19", "20", "21")]
        result = summarize(records + [row(0, bank="2")])
        self.assertEqual(result["complete_codes_all_segments"], 1)
        self.assertEqual(result["unique_keys"], 424)

    def test_duplicate_key(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            summarize([row(0), row(0)])

    def test_each_segment_and_numeric_codes(self):
        # The window is the snapshot's own, January–February 2015: bank 2 reports both months
        # in corporativo, so it is complete there, but only January in empresarial.
        res = summarize([row(0, bank=2, segment=19), row(1, bank="2"),
                         row(0, bank=3, segment=20), row(0, bank=2, segment=20)])
        self.assertEqual(res["segments"], {
            "corporativo": {"bank_codes": 1, "bank_months": 2, "complete_codes": 1},
            "empresarial": {"bank_codes": 2, "bank_months": 2, "complete_codes": 0},
            "pymes": {"bank_codes": 0, "bank_months": 0, "complete_codes": 0},
        })

    def test_exclusions_and_exact_decimal_reconciliation(self):
        valid = row(0, bank=7)
        records = [valid, dict(valid, renglon=10), row(1, bank=7),
                   row(2), row(3), row(4), row(5)]
        records[2][BUCKETS[0]] = "10.09"
        records[3][GROSS] = "0"
        records[4].pop(CURRENT)
        records[5][CURRENT] = "101"
        records[6].pop(BUCKETS[1])
        res = summarize(records)
        self.assertEqual(res["reported_line_5_keys"], 6)
        self.assertEqual(res["other_reporting_lines"], 1)
        self.assertEqual(res["excluded_invalid_balances"], 3)
        self.assertEqual(res["bucket_exact_matches"], 1)
        self.assertEqual(res["bucket_mismatches"], 1)
        self.assertEqual(res["unusable_bucket_rows"], 1)
        self.assertEqual(res["bank_7_mismatches"], 1)
        self.assertEqual(res["worst_gap"]["signed_COP"], "0.01")

    @patch("scripts.coverage.read_json")
    def test_paging(self, read):
        metadata = {"rowsUpdatedAt": 100}
        read.side_effect = [metadata, [row(0), row(1)], [row(2)], [], metadata]
        self.assertEqual(list(fetch_rows()), [row(0), row(1), row(2)])
        pages = [parse_qs(urlsplit(c.args[0]).query) for c in read.call_args_list[1:-1]]
        self.assertEqual([p["$offset"][0] for p in pages], ["0", "2", "3"])
        self.assertTrue(all(p["$order"][0].endswith(",:id") for p in pages))

    @patch("scripts.coverage.read_json", side_effect=[{"rowsUpdatedAt": 1}, {"message": "bad"}])
    def test_invalid_page(self, read):
        with self.assertRaisesRegex(ValueError, "Expected a list"):
            list(fetch_rows())

    @patch("scripts.coverage.read_json", side_effect=[{"rowsUpdatedAt": 1}, [], {"rowsUpdatedAt": 2}])
    def test_revision_change(self, read):
        with self.assertRaisesRegex(ValueError, "revision changed"):
            list(fetch_rows())
