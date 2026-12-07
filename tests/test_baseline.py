import json
import math
import unittest
from datetime import date
from pathlib import Path

from scripts.baseline import evaluate, score, scored_pairs, shapley_split, split
from scripts.coverage import load_snapshot
from scripts.modeling_table import build, month_index
from tests.test_modeling_table import row

ROOT = Path(__file__).resolve().parents[1]


def series(months, **kwargs):
    return [row(m, **kwargs) for m in months]


class SplitTests(unittest.TestCase):
    def test_no_label_released_after_the_decision_date_enters_training(self):
        lag, horizon = 3, 6
        table, _ = build(series(range(40)), lag, horizon)
        decision = 2015 * 12 + 30                      # July 2017
        train, test = split(table, decision, lag)
        decision_day = date(2017, 7, 31)
        self.assertTrue(train)
        self.assertTrue(all(r["target_available_on"] <= decision_day for r in train))
        # The newest origin whose label is public: t + 6 + 3 <= July 2017, so t = October 2016.
        self.assertEqual(max(r["month_end"] for r in train), date(2016, 10, 31))
        # The next origin's label is public one month after the decision date and is excluded.
        self.assertNotIn(date(2016, 11, 30), {r["month_end"] for r in train})
        self.assertEqual({r["month_end"] for r in test}, {date(2017, 4, 30)})
        self.assertTrue(all(r["available_on"] <= decision_day < r["target_available_on"] for r in test))

    def test_a_lag_different_from_the_table_is_refused(self):
        table, _ = build(series(range(40)), 3, 6)
        for wrong in (2, 4):
            with self.assertRaisesRegex(ValueError, "different publication lag"):
                split(table, 2015 * 12 + 30, wrong)

    def test_one_month_later_the_next_label_enters(self):
        table, _ = build(series(range(40)), 3, 6)
        train, _ = split(table, 2015 * 12 + 31, 3)    # August 2017
        self.assertEqual(max(r["month_end"] for r in train), date(2016, 11, 30))


class AttributionTests(unittest.TestCase):
    def test_parts_add_up_to_the_change_in_the_ratio(self):
        for a0, g0, a1, g1 in [(8, 100, 7, 110), (0, 50, 5, 40), (3, 30, 3, 60)]:
            numerator, denominator = shapley_split(a0, g0, a1, g1)
            self.assertAlmostEqual(numerator + denominator, a1 / g1 - a0 / g0, places=15)

    def test_pure_growth_is_all_denominator(self):
        numerator, denominator = shapley_split(1, 100, 1, 110)
        self.assertEqual(numerator, 0)
        self.assertAlmostEqual(denominator, 1 / 110 - 1 / 100, places=15)


class ScoreTests(unittest.TestCase):
    def pair(self, error, weight, numerator, denominator, segment="corporativo"):
        return {"error_pp": error, "weight_gross_cop": weight, "segment": segment,
                "numerator_change_pp": numerator, "denominator_change_pp": denominator}

    def test_equal_exposure_and_portfolio_scores(self):
        # Errors +1 and -1 with weights 3:1. Carry-forward error is minus the change,
        # so the changes are -1 = -0.5 - 0.5 and +1 = 2 - 1.
        result = score({0: [self.pair(1, 300, -0.5, -0.5), self.pair(-1, 100, 2, -1)]})
        self.assertEqual(result["rmse_equal_pp"], 1)
        self.assertEqual(result["rmse_exposure_pp"], 1)
        self.assertEqual(result["portfolio_mean_error_pp"], 0.5)
        self.assertEqual(result["portfolio_rmse_pp"], 0.5)
        self.assertEqual(result["underprediction_rate"], 0.5)
        self.assertEqual(result["mean_shortfall_equal_pp"], 0.5)
        self.assertEqual(result["mean_shortfall_exposure_pp"], 0.25)
        parts = sum(result[f"exposure_mse_from_{k}_pp2"] for k in ("numerator", "denominator", "interaction"))
        self.assertAlmostEqual(parts, result["exposure_mse_pp2"], places=6)
        self.assertEqual(result["exposure_mse_from_numerator_pp2"], 0.75 * 0.25 + 0.25 * 4)

    def test_dates_with_no_pairs_are_ignored(self):
        result = score({0: [self.pair(2, 1, -1, -1)], 1: []})
        self.assertEqual(result["decision_dates"], 1)


class CarryForwardTests(unittest.TestCase):
    def test_prediction_is_the_newest_public_ratio(self):
        months = list(range(12))
        records = [row(m, current=str(100 - m)) for m in months]   # ratio rises 1 point a month
        table, _ = build(records, 3, 6)
        pairs = scored_pairs(table, 2015 * 12 + 5, 3)   # decision June 2015, newest report March
        self.assertEqual(len(pairs), 1)
        pair = pairs[0]
        self.assertEqual(pair["origin_month_end"], date(2015, 3, 31))
        self.assertEqual(pair["target_month_end"], date(2015, 9, 30))
        self.assertAlmostEqual(pair["prediction_pp"], 2)
        self.assertAlmostEqual(pair["outcome_pp"], 8)
        self.assertAlmostEqual(pair["error_pp"], -6)
        self.assertAlmostEqual(pair["numerator_change_pp"] + pair["denominator_change_pp"], 6)

    def test_missing_newest_report_or_target_gives_no_pair(self):
        table, _ = build([row(m) for m in (0, 1, 2, 4, 5, 6, 7)], 3, 3)    # April 2015 missing
        self.assertEqual(scored_pairs(table, month_index(date(2015, 7, 31)), 3), [])  # newest report April
        self.assertEqual(scored_pairs(table, month_index(date(2015, 4, 30)), 3), [])  # label April
        self.assertEqual(len(scored_pairs(table, month_index(date(2015, 8, 31)), 3)), 1)

    def test_unscored_keeps_origins_whose_target_is_missing(self):
        table, _ = build([row(m) for m in (0, 1, 2, 4, 5, 6, 7)], 3, 3)    # April 2015 missing
        pairs = scored_pairs(table, month_index(date(2015, 4, 30)), 3, unscored=True)  # origin January
        self.assertEqual(len(pairs), 1)                                  # its target, April, is missing
        self.assertIsNone(pairs[0]["outcome_pp"])
        self.assertIsNone(pairs[0]["error_pp"])
        scored = scored_pairs(table, month_index(date(2015, 8, 31)), 3)[0]
        self.assertEqual(scored_pairs(table, month_index(date(2015, 8, 31)), 3, unscored=True), [scored])


class FrozenBaselineTests(unittest.TestCase):
    def test_recorded_results_regenerate(self):
        recorded = json.loads((ROOT / "docs/baseline-carry-forward-2026-12-03.json").read_text())
        rows = load_snapshot(ROOT / "data/reference" / f"{recorded['snapshot_sha256']}.json.gz")
        regenerated = evaluate(rows)
        self.assertEqual(regenerated, {k: v for k, v in recorded.items() if k != "snapshot_sha256"})
        balanced = [r for r in regenerated["results"] if r["panel"] == "balanced" and r["segment"] == "all"]
        self.assertEqual({r["pairs"] for r in balanced}, {18 * 3 * 103})
        self.assertTrue(all(math.isclose(
            r["exposure_mse_from_numerator_pp2"] + r["exposure_mse_from_denominator_pp2"]
            + r["exposure_mse_from_interaction_pp2"], r["exposure_mse_pp2"], abs_tol=1e-5)
            for r in regenerated["results"]))


if __name__ == "__main__":
    unittest.main()
