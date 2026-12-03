import json
import math
import unittest
from datetime import date
from pathlib import Path

from scripts.coverage import load_snapshot
from scripts.modeling_table import build, month_index
from scripts.ridge import (MIN_FIT_MONTHS, VALIDATION_MONTHS, Moments, choose_and_fit, evaluate,
                           features, fit, loss, paired, predict, solve, standardizer, total)
from tests.test_modeling_table import row

ROOT = Path(__file__).resolve().parents[1]


def moments(points):
    """One origin month of (x, y, weight) points."""
    m = Moments(len(points[0][0]) + 1)
    m.add_month([{"x": x, "y": y, "weight": w} for x, y, w in points])
    return m


IDENTITY_1D = [[1.0, 0.0], [0.0, 1.0]]


class FeatureTests(unittest.TestCase):
    def setUp(self):
        records = [row(m, current=str(100 - m)) for m in range(20)]
        self.table, _ = build(records, 3, 6)
        self.index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r for r in self.table}

    def test_features_use_only_published_months(self):
        month = 2015 * 12 + 15                       # April 2016, public at the end of July 2016
        x = features(self.index, "1", "19", month, date(2016, 7, 31))
        self.assertEqual(x[0], 15)                   # ratio 15%
        self.assertEqual([round(v, 9) for v in x[1:4]], [1, 3, 6])   # changes over 1, 3, 6 months
        with self.assertRaisesRegex(ValueError, "not public"):
            features(self.index, "1", "19", month, date(2016, 7, 30))

    def test_incomplete_history_returns_none(self):
        self.assertIsNone(features(self.index, "1", "19", 2015 * 12 + 11, date(2030, 1, 1)))  # needs Dec 2014


class SolverTests(unittest.TestCase):
    def test_solve(self):
        self.assertEqual([round(v, 12) for v in solve([[2.0, 1.0], [1.0, 3.0]], [3.0, 5.0])], [0.8, 1.4])

    def test_lesson_example_shrinks_toward_carry_forward(self):
        # Standardized feature x = -1, 1 with weights 1/2; changes y = -1, 3.
        m = moments([([-1.0], -1.0, 1.0), ([1.0], 3.0, 1.0)])
        self.assertEqual(fit(m, IDENTITY_1D, 0.0), [1.0, 2.0])
        self.assertEqual(fit(m, IDENTITY_1D, 1.0), [0.5, 1.0])
        self.assertEqual(fit(m, IDENTITY_1D, math.inf), [0.0, 0.0])
        self.assertEqual(predict([0.5, 1.0], IDENTITY_1D, [1.0]), 1.5)
        self.assertAlmostEqual(loss(m, IDENTITY_1D, [0.5, 1.0]), 1.25)   # errors 0.5 and -1.5

    def test_standardizing_does_not_change_unpenalized_predictions(self):
        points = [([10.0], 1.0, 2.0), ([20.0], 3.0, 1.0), ([40.0], 2.0, 1.0)]
        m = moments(points)
        a = standardizer(m)
        beta = fit(m, a, 0.0)
        raw = solve(m.s, m.b)                        # weighted least squares on [1, x]
        for x, _, _ in points:
            self.assertAlmostEqual(predict(beta, a, x), raw[0] + raw[1] * x[0])

    def test_moments_add_and_loss_matches_direct_sum(self):
        one = moments([([1.0], 2.0, 1.0), ([3.0], 1.0, 3.0)])
        two = moments([([2.0], 0.0, 1.0)])
        both = total({1: one, 2: two}, [1, 2])
        self.assertEqual(both.months, 2)
        beta = [0.3, -0.2]
        direct = (0.25 * (2 - 0.1) ** 2 + 0.75 * (1 - (-0.3)) ** 2 + (0 - (-0.1)) ** 2) / 2
        self.assertAlmostEqual(loss(both, IDENTITY_1D, beta), direct)


class SelectionTests(unittest.TestCase):
    def test_too_little_history_falls_back_to_carry_forward(self):
        months = {m: moments([([float(m)], 1.0, 1.0), ([float(-m)], -1.0, 1.0)]) for m in range(30)}
        penalty, beta, _ = choose_and_fit(months, range(MIN_FIT_MONTHS + VALIDATION_MONTHS - 1), 6)
        self.assertTrue(math.isinf(penalty))
        self.assertIsNone(beta)

    def test_validation_gap_requires_fitting_labels_before_validation(self):
        # 24 training months: the last 12 validate, and fitting needs origins <= 12 - 6 = 6.
        months = {m: moments([([1.0], 1.0, 1.0), ([-1.0], -1.0, 1.0)]) for m in range(24)}
        penalty, beta, _ = choose_and_fit(months, range(24), 6)
        self.assertIsNone(beta)                      # only 7 fitting months, fewer than 12
        months.update({m: moments([([1.0], 1.0, 1.0), ([-1.0], -1.0, 1.0)]) for m in range(24, 30)})
        penalty, beta, _ = choose_and_fit(months, range(30), 6)
        self.assertIsNotNone(beta)                   # 13 fitting months


class PairedTests(unittest.TestCase):
    def test_no_scored_dates_returns_none(self):
        self.assertIsNone(paired({0: [], 1: []}, {0: [], 1: []}))


class FrozenRidgeTests(unittest.TestCase):
    def test_recorded_results_regenerate_on_carry_forward_pairs(self):
        recorded = json.loads((ROOT / "docs/ridge-2026-12-03.json").read_text())
        rows = load_snapshot(ROOT / "data/reference" / f"{recorded['snapshot_sha256']}.json.gz")
        regenerated = evaluate(rows)
        self.assertEqual(regenerated, {k: v for k, v in recorded.items() if k != "snapshot_sha256"})
        results = regenerated["results"]
        for r in results:
            if r["model"] == "ridge":
                twin = next(c for c in results if c["model"] == "carry_forward" and all(
                    c[k] == r[k] for k in ("target", "lag_months", "panel", "segment")))
                self.assertEqual((r["pairs"], r["decision_dates"]), (twin["pairs"], twin["decision_dates"]))
        baseline = json.loads((ROOT / "docs/baseline-carry-forward-2026-12-03.json").read_text())
        for c in (r for r in results if r["model"] == "carry_forward"):
            b = next(x for x in baseline["results"] if x["target"] == c["target"]
                     and x["lag_months"] == c["lag_months"] and x["panel"] == c["panel"]
                     and x["segment"] == c["segment"])
            self.assertEqual((c["pairs"], c["rmse_exposure_pp"]), (b["pairs"], b["rmse_exposure_pp"]))


if __name__ == "__main__":
    unittest.main()
