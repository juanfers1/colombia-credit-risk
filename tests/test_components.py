import json
import math
import unittest
from datetime import date
from pathlib import Path

from scripts import components as c
from scripts import ridge
from tests.test_modeling_table import row


class ComponentTests(unittest.TestCase):
    def test_realized_targets_recover_rate_even_from_zero_arrears(self):
        start = {"gross_cop": 100, "residual_overdue_cop": 0}
        end = {"gross_cop": 125, "residual_overdue_cop": 10}
        a, g = c.targets(start, end)
        self.assertEqual(a, 10.0)
        self.assertAlmostEqual(g, math.log(1.25))
        self.assertAlmostEqual(c.forecast("both", 0.0, a, g)[0], 8.0)
        for name in c.VARIANTS:
            self.assertEqual(c.forecast(name, 6.4558, 0, 0), (6.4558, 1))

    def test_feasible_forecast_shapley_terms_sum_to_clipped_error(self):
        p = {"outcome_pp": 8, "prediction_pp": 10, "weight_gross_cop": 100, "error_pp": 2}
        for a, expected in [(200, 100), (-20, 0), (5, 12)]:
            pred, gross = c.forecast("both", 10, a, math.log(1.25))
            self.assertAlmostEqual(pred, expected)
            scored = c.scored_forecast(p, pred, gross, {"gross_cop": 110})
            self.assertAlmostEqual(scored["numerator_change_pp"] + scored["denominator_change_pp"],
                                   scored["error_pp"])

    def test_selection_uses_month_normalized_exposure_and_zero_for_missing_features(self):
        # Gross-only predicts 5, overdue-only 20, both 10, carry 10.
        models = [([10.0], [[1.0]]), ([math.log(2)], [[1.0]])]
        def label(w, outcome, x):
            return {"weight": w, "origin": 10, "outcome": outcome, "x": x}
        labels = {0: [label(9, 5, []), label(1, 20, [])], 1: [label(1000, 5, []), label(1000, 5, None)]}
        winner, losses = c.choose_variant(labels, [0, 1], models)
        self.assertEqual(winner, "gross_only")
        self.assertAlmostEqual(losses[winner], (0.1 * 225 + 0.5 * 25) / 2)
        self.assertEqual(c.choose_variant(labels, [0, 1], [([0], [[1]]), ([0], [[1]])])[0],
                         "carry_forward")

    def test_validation_forecasts_use_prevalidation_coefficients(self):
        # Growth changes regime at validation. Refitting before scoring would change
        # the validation losses even at a fixed penalty.
        labels, moments = {}, {"overdue": {}, "growth": {}}
        start = 2015 * 12
        for j in range(36):
            m = start + j
            g = 0.02 if j < 24 else 0.08
            r = {"x": [0.0], "weight": 1, "origin": 10, "outcome": 10 * math.exp(-g),
                 "overdue": 0.0, "growth": g}
            labels[m] = [r]
            for k, by_month in moments.items():
                sums = ridge.Moments(2)
                sums.add_month([{**r, "y": r[k]}])
                by_month[m] = sums
        choice, final_models, diag = c.fit_decision(labels, moments, set(labels), 6)
        self.assertEqual(choice, "gross_only")
        penalty = diag["penalties"]["growth"]
        # Constant features and a penalized intercept give beta_0 = mean(g)/(1+lambda).
        prevalidation_growth = 0.02 / (1 + penalty)
        expected = (10 * math.exp(-prevalidation_growth) - 10 * math.exp(-0.08)) ** 2
        self.assertAlmostEqual(diag["validation_mse_pp2"]["gross_only"], expected, places=7)
        final_growth = c.component_predictions(final_models, [0.0])[1]
        self.assertAlmostEqual(final_growth, 0.04 / (1 + penalty))

    def test_changes_to_unreleased_balances_cannot_change_selection_or_refit(self):
        decision = 2015 * 12 + 60
        def fit(changed):
            records = [row(i, current=str(80 + (i % 10))) for i in range(70)]
            if changed:
                for i in range(58, 70):   # origin 57 is the latest public report at d=60 and L=3
                    records[i] = row(i, gross="900", current="1")
            table, _ = ridge.build(records, 3, 6)
            _, labels, moments = c.prepare(table, "full")
            training, _ = ridge.split(table, decision, 3)
            return c.fit_decision(labels, moments, {ridge.month_index(r["month_end"]) for r in training}, 6)
        choice, models, diag = fit(False)
        self.assertTrue(models)
        self.assertEqual((choice, models, diag), fit(True))
        first, last = (ridge.month_index(date.fromisoformat(diag[k]))
                       for k in ("first_validation_origin", "last_fitting_origin"))
        self.assertEqual(first - last, 6)
        self.assertEqual(diag["last_validation_origin"], ridge.month_end(decision - 3 - 6).isoformat())

    def test_regenerate_primary_configuration_from_public_data(self):
        path = Path(c.ROOT, "data/reference", c.REFERENCE + ".json.gz")
        output = c.run_config((ridge.load_snapshot(path), "forecast_3m", 3, "full"))
        c.compare_boosting([output])
        report = json.loads((c.ROOT / "docs/components-2026-12-03.json").read_text())
        expected = next(r for r in report["configurations"]
                        if (r["target"], r["lag"], r["panel"]) == ("forecast_3m", 3, "full"))
        self.assertEqual(output, expected)
        for cfg in report["configurations"]:
            for r in cfg["results"]:
                terms = sum(r[f"exposure_mse_from_{k}_pp2"] for k in ("numerator", "denominator", "interaction"))
                self.assertAlmostEqual(terms, r["exposure_mse_pp2"], delta=2.1e-6)
