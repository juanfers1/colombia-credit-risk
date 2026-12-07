import json
import os
import unittest
from decimal import Decimal
from pathlib import Path

from scripts import bridge as br
from scripts import calibration as cal

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/bridge-2026-12-07.json"
BRIDGE = ROOT / "data/reference"
D = Decimal


def row(credit_type, size, product, rate, amount, bank="1", day="2024-01-05T00:00:00.000"):
    return {"fecha_corte": day, "codigo_entidad": bank, "tipo_de_cr_dito": credit_type, "tama_o_de_empresa": size,
            "producto_de_cr_dito": product, "rate_x_amount": str(D(rate) * D(amount)), "amount": str(amount)}


class LogicTests(unittest.TestCase):
    def test_size_free_rates_give_empresarial_and_pymes_the_ordinary_rate(self):
        rows = [row(br.PREFERENTIAL, "Gran empresa", "Corporativo", 12, 300),
                row(br.ORDINARY, "Gran empresa", "Empresarial en pesos", 14, 100),
                row(br.ORDINARY, "Pequeña empresa", "Empresarial en pesos", 18, 100),
                row(br.ORDINARY, "Pequeña empresa", br.OVERDRAFT, 30, 200)]
        outside = rows[-1:]
        month = cal.index("2024-01-05")
        free = br.rates(rows, "by_modality", outside)
        self.assertEqual(free[month, "19"][0], D(12))
        self.assertEqual(free[month, "20"], free[month, "21"])
        self.assertEqual(free[month, "20"][0], D(16))                    # (14*100 + 18*100) / 200
        sized = br.rates(rows, "by_size")
        self.assertEqual(sized[month, "21"][0], D(26))                   # (18*100 + 30*200) / 300, overdraft kept
        self.assertEqual(br.rates(rows, "by_size", outside)[month, "21"][0], D(18))
        with self.assertRaises(ValueError):                              # removing more than was lent
            br.rates(rows[:1], "by_size", outside)

    def test_equal_margins_never_buy_more_arrears(self):
        # With size-free margins pymes earns what empresarial earns at more arrears, so it is never held.
        margins = {"19": D("2.0"), "20": D("2.5"), "21": D("2.5")}
        plan = cal.solve(margins, {"19": D(2), "20": D(5), "21": D(9)}, D(4))
        self.assertEqual(plan["shares"]["21"], 0)
        self.assertEqual(plan["shares"]["20"], D(2) / D(3))

    def test_criterion_compares_signs_of_breach_differences(self):
        def r(scope, q, model, new, base):
            return {"scope": scope, "cap_quantile": q, "model": model,
                    "size_free": {"breach": new}, "matched": {"breach": base}}
        rows = [r("system", "0.75", "carry_forward", True, True), r("system", "0.75", "boosting", False, True),
                r("system", "0.75", "buffer_expanding_q0.5", False, False)]
        result = br.criterion(rows, ("size_free", "matched"))
        self.assertEqual(result["breach_changes_primary"], 1)
        self.assertTrue(result["a_holds"])
        # Base: carry 1, boosting 1, buffer 0. New: carry 1, boosting 0, buffer 0. carry-boosting flips 0 -> +.
        self.assertFalse(result["b_holds"])


class RecordedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recorded = json.loads(RESULTS.read_text())

    def test_recorded_plans_are_reproduced_with_current_margins(self):
        self.assertTrue(self.recorded["recorded_plans_reproduced"])
        dates = self.recorded["rows_updated_at"]
        self.assertEqual(dates["calibration"], dates["outside_f88_products"])  # same release of w9zh-vetq

    def test_size_free_plans_never_hold_pymes(self):
        # Pymes forecasts always exceed empresarial's here, and the two segments earn the same margin.
        self.assertFalse(any(p["size_free"]["holds_pymes"] for p in self.recorded["plans"]))

    def test_lesson_worked_decision_and_check(self):
        # Lesson 10, section 5: system, 31 October 2023, 75th-percentile cap.
        plan = {p["model"]: p for p in self.recorded["plans"] if p["scope"] == "system"
                and p["decision"] == "2023-10-31" and p["cap_quantile"] == "0.75"}
        carry, boost = plan["carry_forward"], plan["boosting"]
        self.assertEqual(carry["matched"]["shares"]["21"], 0.031965)
        self.assertEqual((carry["matched"]["margin_pp"], carry["matched"]["realized_arrears_pct"]), (2.05772, 5.371445))
        self.assertEqual(carry["size_free"]["shares"], {"19": 0.0, "20": 1.0, "21": 0.0})
        self.assertEqual((carry["size_free"]["margin_pp"], carry["size_free"]["realized_arrears_pct"]), (2.088581, 5.24017))
        self.assertEqual(boost["size_free"]["shares"]["20"], 0.890235)
        self.assertEqual((boost["size_free"]["margin_pp"], boost["size_free"]["realized_arrears_pct"]), (2.046598, 4.847534))
        self.assertFalse(boost["size_free"]["breach"])
        for version in br.VARIANTS:  # the binding line does not depend on how rates are assigned
            self.assertEqual(boost[version]["shares"], boost["size_free"]["shares"])

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION"), "set FULL_REGENERATION=1")
    def test_recorded_results_regenerate(self):
        from scripts.bridge_fetch import load
        path = next(BRIDGE.glob("bridge-*.json.gz"))
        report = br.evaluate(load(path), cal.load(ROOT / "data/reference/calibration-17e9e8d16307.json.gz"),
                             json.loads(br.CALIBRATION.read_text()), json.loads(br.ALLOCATIONS.read_text()))
        self.assertEqual(json.loads(json.dumps(report, ensure_ascii=False)), self.recorded)


if __name__ == "__main__":
    unittest.main()
