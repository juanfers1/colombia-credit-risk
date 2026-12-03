import unittest
from calendar import monthrange

from scripts.coverage import summarize


def row(index, bank="1", segment="19"):
    year, month = divmod(2015 * 12 + index, 12)
    month += 1
    day = monthrange(year, month)[1]
    return {"codigo_entidad": bank, "unicap": segment, "fecha_corte": f"{year}-{month:02}-{day:02}"}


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
