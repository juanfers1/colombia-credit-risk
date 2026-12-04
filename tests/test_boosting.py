import json
import os
import unittest
from datetime import date
from pathlib import Path

from scripts.boosting import (WINDOW, Data, boost, choose, evaluate, evaluate_boosting, exposure_mse,
                              paired, predict, thresholds)
from scripts.coverage import load_snapshot
from scripts.modeling_table import build, month_index
from scripts.ridge import features, system_changes, training_pairs
from tests.test_modeling_table import row

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/boosting-2026-12-03.json"


def month(points):
    """One origin month of (x, y, weight) points, in training_pairs form."""
    return [{"x": x, "y": y, "weight": w} for x, y, w in points]


class SystemFeatureTests(unittest.TestCase):
    def setUp(self):
        # Bank 1 ratio rises 1 point a month; bank 2, four times larger, stays flat.
        records = [row(m, current=str(100 - m)) for m in range(20)]
        records += [row(m, bank="2", gross="400", current="360") for m in range(20)]
        self.table, _ = build(records, 3, 6)
        self.system = system_changes(self.table)
        self.index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r
                      for r in self.table}

    def test_change_is_exposure_weighted_over_matched_rows(self):
        values, released = self.system[2015 * 12 + 15]
        # (100 * 1 + 400 * 0) / 500 over one month, three times that over three.
        self.assertEqual([round(v, 9) for v in values], [0.2, 0.6])
        self.assertEqual(released, date(2016, 7, 31))

    def test_system_features_use_only_published_months(self):
        m = 2015 * 12 + 15
        x = features(self.index, "1", "19", m, date(2016, 7, 31), self.system)
        self.assertEqual([round(v, 9) for v in x[-2:]], [0.2, 0.6])
        with self.assertRaisesRegex(ValueError, "not public"):
            features(self.index, "1", "19", m, date(2016, 7, 30), self.system)


class TreeTests(unittest.TestCase):
    # The lesson's example: x = 1..4, changes y = (-1, -1, 1, 3), weight 1/4 each in one month.
    X = [[1.0], [2.0], [3.0], [4.0]]
    Y = [-1.0, -1.0, 1.0, 3.0]
    W = [0.25] * 4

    def test_thresholds(self):
        self.assertEqual(thresholds([4.0, 1.0, 3.0, 2.0]), [1.0, 2.0, 3.0])
        self.assertEqual(thresholds([0.0, 1.0, 1.0, 0.0]), [0.0])
        self.assertEqual(thresholds([5.0] * 10), [])
        self.assertEqual(len(thresholds([float(v) for v in range(1000)])), 31)

    def test_lesson_example_one_split_and_one_step(self):
        model, gains = boost(Data(self.X, self.Y, self.W), depth=1, rate=0.5, trees=1, min_leaf=0.25)
        self.assertEqual(model, [("split", 0, 2.0, ("leaf", -0.5), ("leaf", 1.0))])
        self.assertAlmostEqual(gains[0], 2.25)
        fitted = [predict(model, x) for x in self.X]
        self.assertEqual(fitted, [-0.5, -0.5, 1.0, 1.0])
        mse = sum(w * (y - f) ** 2 for w, y, f in zip(self.W, self.Y, fitted))
        self.assertAlmostEqual(mse, 1.125)               # from 3; falls by rate (2 - rate) * 2.5

    def test_second_step_fits_the_remaining_errors(self):
        model, _ = boost(Data(self.X, self.Y, self.W), depth=1, rate=0.5, trees=2, min_leaf=0.25)
        self.assertEqual(model[1], ("split", 0, 3.0, ("leaf", -1 / 6), ("leaf", 1.0)))

    def test_min_leaf_weight_blocks_small_leaves(self):
        model, _ = boost(Data(self.X, self.Y, self.W), depth=1, rate=1.0, trees=1, min_leaf=0.5)
        self.assertEqual(model[0][2], 2.0)                # only the middle split leaves 0.5 per side
        model, _ = boost(Data(self.X, self.Y, self.W), depth=1, rate=1.0, trees=1, min_leaf=0.6)
        self.assertEqual(model, [("leaf", 0.5)])          # no split allowed: the weighted mean change

    def test_zero_trees_is_carry_forward(self):
        model, _ = boost(Data(self.X, self.Y, self.W), depth=2, rate=0.2, trees=0)
        self.assertEqual(model, [])
        self.assertEqual(predict(model, [3.0]), 0)


class SelectionTests(unittest.TestCase):
    def test_no_signal_keeps_carry_forward(self):
        months = {m: month([([1.0, float(m)], 0.0, 1.0), ([2.0, -float(m)], 0.0, 1.0)]) for m in range(40)}
        self.assertEqual(choose(months, range(40), 6)[2], 0)

    def test_signal_is_learned(self):
        # Rows with x <= 1 fall by 1 point, the others rise by 1, in every month.
        months = {m: month([([1.0, 0.0], -1.0, 1.0), ([3.0, 0.0], 1.0, 1.0)]) for m in range(40)}
        depth, rate, trees = choose(months, range(40), 6)
        self.assertGreater(trees, 0)

    def test_too_little_history(self):
        months = {m: month([([1.0], -1.0, 1.0), ([3.0], 1.0, 1.0)]) for m in range(30)}
        self.assertIsNone(choose(months, range(23), 6))
        self.assertIsNone(choose(months, range(24), 6))   # only 7 fitting origins before the gap


class PairedTests(unittest.TestCase):
    def test_paired_difference_and_empty_dates(self):
        a = {1: [{"weight_gross_cop": 1.0, "error_pp": 1.0}], 2: []}
        b = {1: [{"weight_gross_cop": 1.0, "error_pp": 2.0}], 2: []}
        self.assertEqual(paired(a, b)["mean_exposure_mse_difference_pp2"], -3.0)
        self.assertIsNone(paired({1: []}, {1: []}))


class FrozenBoostingTests(unittest.TestCase):
    def setUp(self):
        self.recorded = json.loads(RESULTS.read_text())

    def test_baseline_and_ridge_rows_match_their_own_results(self):
        ridge = json.loads((ROOT / "docs/ridge-2026-12-03.json").read_text())["results"]
        for r in self.recorded["results"]:
            if r["model"] in ("carry_forward", "ridge"):
                twin = next(x for x in ridge if all(x[k] == r[k] for k in
                                                    ("model", "target", "lag_months", "panel", "segment")))
                self.assertEqual(r, twin)
            twin = next(x for x in self.recorded["results"] if x["model"] == "carry_forward" and all(
                x[k] == r[k] for k in ("target", "lag_months", "panel", "segment")))
            self.assertEqual((r["pairs"], r["decision_dates"]), (twin["pairs"], twin["decision_dates"]))

    def test_primary_ablation_uses_identical_training_rows(self):
        rows = load_snapshot(ROOT / "data/reference" / f"{self.recorded['snapshot_sha256']}.json.gz")
        table, _ = build(rows, 3, 6)
        _, plain = training_pairs(table, 6, "full")
        _, augmented = training_pairs(table, 6, "full", system_changes(table))
        self.assertEqual(plain.keys(), augmented.keys())
        for m in plain:
            self.assertEqual([(r["x"], r["weight"], r["y"]) for r in plain[m]],
                             [(r["x"][:-2], r["weight"], r["y"]) for r in augmented[m]])

    def test_window_dates_regenerate(self):
        """Refit boosting at two window dates of the primary configuration (a few seconds)."""
        rows = load_snapshot(ROOT / "data/reference" / f"{self.recorded['snapshot_sha256']}.json.gz")
        dates = (WINDOW[0], WINDOW[0] + 3)
        by_date = evaluate_boosting(rows, "forecast_3m", 3, "full", decisions=dates)[0]
        plain = evaluate_boosting(rows, "forecast_3m", 3, "full", decisions=dates, use_system=False)[0]
        ablation = json.loads((ROOT / "docs/boosting-system-ablation.json").read_text())
        self.assertEqual(ablation["snapshot_sha256"], self.recorded["snapshot_sha256"])
        reference = next(r for r in self.recorded["results"] if
                         (r["target"], r["lag_months"], r["panel"], r["model"], r["segment"])
                         == ("forecast_3m", 3, "full", "boosting", "all"))
        self.assertEqual(ablation["with_system"], {k: reference[k] for k in ablation["with_system"]})
        for d in dates:
            expected = ablation["window_exposure_mse_difference_pp2"][d - WINDOW[0]]
            self.assertEqual(round(exposure_mse(by_date[d]) - exposure_mse(plain[d]), 6),
                             expected["difference"])
        window = next(w for w in self.recorded["window_2021_2022"]
                      if (w["target"], w["lag_months"], w["panel"]) == ("forecast_3m", 3, "full"))
        for d in dates:
            entry = window["dates"][d - WINDOW[0]]
            self.assertEqual(round(exposure_mse(by_date[d]), 6), entry["boosting"]["exposure_mse_pp2"])

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1; takes minutes")
    def test_recorded_results_regenerate(self):
        rows = load_snapshot(ROOT / "data/reference" / f"{self.recorded['snapshot_sha256']}.json.gz")
        self.assertEqual(evaluate(rows), {k: v for k, v in self.recorded.items() if k != "snapshot_sha256"})


if __name__ == "__main__":
    unittest.main()
