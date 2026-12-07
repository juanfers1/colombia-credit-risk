import json
import unittest
from decimal import Decimal
from pathlib import Path

from scripts import calibration as cal
from scripts.calibration_fetch import ACCOUNTS, load
from scripts.coverage import load_snapshot

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "data/reference/calibration-17e9e8d16307.json.gz"
SNAPSHOT = ROOT / "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"
RESULTS = ROOT / "docs/calibration-2026-12-05.json"                     # all products, as first published
MATCHED = ROOT / "docs/calibration-matched-2026-12-07.json"              # primary: without overdrafts and cards
BRIDGE = ROOT / "data/reference/bridge-5f17716a9bbb.json.gz"


def rate_row(size, credit_type, amount, rate, day="2026-08-07T00:00:00.000", product=None):
    row = {"fecha_corte": day, "tama_o_de_empresa": size, "tipo_de_cr_dito": credit_type,
           "amount": str(amount), "rate_x_amount": str(Decimal(str(rate)) * amount)}
    return row if product is None else dict(row, producto_de_cr_dito=product)


class LogicTests(unittest.TestCase):
    def test_rates_are_weighted_by_amount(self):
        rows = [rate_row("Pequeña empresa", "Comercial ordinario", 100, "20"),
                rate_row("Microempresa", "Comercial ordinario", 300, "28"),
                rate_row("No aplica", "Comercial ordinario", 999, "99")]           # not a firm: ignored
        rate, amount = cal.lending_rates(rows, "by_size")[2026 * 12 + 7, "21"]
        self.assertEqual((rate, amount), (Decimal(26), Decimal(400)))           # (20*100 + 28*300) / 400

    def test_excluded_products_are_subtracted_from_their_cells(self):
        total = rate_row("Gran empresa", "Comercial ordinario", 400, "20")               # 100 at 30 and 300 at 50/3
        overdraft = rate_row("Gran empresa", "Comercial ordinario", 100, "30", product=cal.OUTSIDE_F88[0])
        rate, amount = cal.lending_rates([total], "by_size", [overdraft])[2026 * 12 + 7, "19"]
        self.assertEqual((rate, amount), ((Decimal(8000) - 3000) / 300, Decimal(300)))  # (20*400 - 30*100) / 300
        self.assertEqual(cal.lending_rates([total], "by_size", ()), cal.lending_rates([total], "by_size"))
        too_much = rate_row("Gran empresa", "Comercial ordinario", 500, "30", product=cal.OUTSIDE_F88[0])
        with self.assertRaises(ValueError):
            cal.lending_rates([total], "by_size", [too_much])

    def test_a_scope_needs_rows_from_the_same_release(self):
        snapshot = {"lending_rates": {"rows_updated_at": "2026-12-04T23:23:06+00:00"}}
        rows = [{"producto_de_cr_dito": p} for p in cal.OUTSIDE_F88]
        self.assertEqual(cal.excluded_rows(snapshot, None, "all_products"), ())
        with self.assertRaises(ValueError):
            cal.excluded_rows(snapshot, None, "matched")
        with self.assertRaises(ValueError):
            cal.excluded_rows(snapshot, {"rows_updated_at": "2026-12-05T00:00:00+00:00", "rows": rows}, "matched")
        with self.assertRaises(ValueError):                                               # cards missing
            cal.excluded_rows(snapshot, {"rows_updated_at": "2026-12-04T23:23:06+00:00", "rows": rows[:1]}, "matched")
        same = {"rows_updated_at": "2026-12-04T23:23:06+00:00", "rows": rows}
        self.assertEqual(cal.excluded_rows(snapshot, same, "matched"), rows)

    def test_mappings_cover_every_size(self):
        corporate = "Comercial preferencial o corporativo"
        self.assertEqual([cal.MAPPINGS["by_size"](corporate, s) for s in cal.SIZE], ["19", "20", "21", "21"])
        self.assertEqual([cal.MAPPINGS["by_credit_type"](corporate, s) for s in cal.SIZE], ["19"] * 4)
        self.assertEqual([cal.MAPPINGS["by_credit_type"]("Comercial ordinario", s) for s in cal.SIZE],
                         ["20", "20", "21", "21"])

    def test_year_to_date_accounts_become_monthly_flows(self):
        jan, feb = 2026 * 12, 2026 * 12 + 1
        values = {(jan, "7"): {"x": Decimal(10)}, (feb, "7"): {"x": Decimal(25)}}
        self.assertEqual(cal.monthly_flow(values, "x", jan, "7"), 10)          # January is its own flow
        self.assertEqual(cal.monthly_flow(values, "x", feb, "7"), 15)
        self.assertIsNone(cal.monthly_flow(values, "x", feb + 1, "7"))

    def test_an_omitted_account_in_a_reported_month_is_zero(self):
        feb = 2026 * 12 + 1
        values = {(feb - 1, "67"): {"x": Decimal(4)}, (feb, "67"): {"y": Decimal(1)}}
        self.assertEqual(cal.monthly_flow(values, "x", feb, "67"), -4)        # x omitted in February: zero
        self.assertEqual(cal.monthly_flow(values, "y", feb, "67"), 1)         # y omitted in January: zero
        self.assertIsNone(cal.monthly_flow(values, "y", feb, "51"))           # bank not reported at all

    def test_cdt_window_is_weighted_by_amount(self):
        rows = [{"month": "2026-06-01T00:00:00.000", "amount": "100", "rate_x_amount": "1000"},
                {"month": "2026-07-01T00:00:00.000", "amount": "300", "rate_x_amount": "3600"}]
        cdt = cal.cdt_rates(rows)
        self.assertEqual(cal.window_rate(cdt, cal.window(2026 * 12 + 7, 1, 2)), Decimal(11.5))  # not 11

    def test_duplicate_cuif_rows_collapse_and_conflicts_raise(self):
        row = {"fecha_corte": "2026-02-28T00:00:00.000", "codigo_entidad": "7", "cuenta": "141000", "valor": "5"}
        self.assertEqual(len(cal.cuif_values([row, dict(row)], ACCOUNTS)), 1)
        with self.assertRaises(ValueError):
            cal.cuif_values([row, dict(row, valor="6")], ACCOUNTS)

    def test_quarterly_rate_compounds(self):
        self.assertAlmostEqual(float(cal.quarterly(Decimal("21.550625"))), 5.0, places=12)   # 1.05 ** 4

    def test_lesson_one_allocation(self):
        m, r = {"A": Decimal(1), "B": Decimal(2)}, {"A": Decimal(2), "B": Decimal(8)}
        plan = cal.solve(m, r, Decimal(5))
        self.assertEqual((plan["shares"]["B"], plan["margin_pp"]), (Decimal("0.5"), Decimal("1.5")))
        self.assertEqual(plan["shadow_price_pp_per_pp"], Decimal(1) / 6)
        self.assertIsNone(cal.solve(m, r, Decimal(1)))                         # even all-A breaches
        self.assertFalse(cal.solve(m, r, Decimal(9))["cap_binds"])              # all-B is feasible

    def test_nearest_rank_quantile(self):
        self.assertEqual([cal.quantile([4, 1, 3, 2], q) for q in ("0.5", "0.75", "0.9")], [2, 3, 4])


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = load(CALIBRATION)
        cls.rows = load_snapshot(SNAPSHOT)
        cls.recorded = json.loads(RESULTS.read_text())

    def test_documented_duplicate_count_matches_the_snapshot(self):
        from collections import Counter
        keys = Counter((r["fecha_corte"], r["codigo_entidad"], r["cuenta"]) for r in self.snapshot["cuif"]["rows"])
        repeated = Counter(n for n in keys.values() if n > 1)
        self.assertEqual((sum(repeated.values()), repeated[2], repeated[3], sum((n - 1) * k for n, k in repeated.items())),
                         (3383, 3066, 317, 3700))
        manifest = json.loads((ROOT / "docs/calibration-manifest-2026-12-05.json").read_text())
        self.assertTrue(manifest["cuif_duplicates"].startswith("3,383 "))

    def test_recorded_results_regenerate(self):
        self.assertEqual(cal.evaluate(self.snapshot, self.rows), self.recorded)
        self.assertEqual(cal.evaluate(self.snapshot, self.rows, "all_products"), self.recorded)

    def test_matched_results_regenerate_and_equal_the_bridge_margins(self):
        from scripts.bridge_fetch import load as load_bridge
        matched = json.loads(MATCHED.read_text())
        excluded = load_bridge(BRIDGE)["outside_f88_products"]
        self.assertEqual(json.loads(json.dumps(cal.evaluate(self.snapshot, self.rows, "matched", excluded),
                                               ensure_ascii=False)), matched)
        self.assertEqual(matched["excluded_products"], list(cal.OUTSIDE_F88))
        bridge = json.loads((ROOT / "docs/bridge-2026-12-07.json").read_text())
        primary = {d["decision"]: d["plans"][matched["primary"]]["margin_pp"] for d in matched["decisions"]}
        system = [m for m in bridge["margins"] if m["scope"] == "system"]
        self.assertEqual(len(system), 45)
        for m in system:                                                    # lesson 10's matched margins
            self.assertEqual(primary[m["decision"]], m["matched"])

    def test_lesson_7_worked_decision(self):
        matched = json.loads(MATCHED.read_text())
        for report, line, shares, margin, shadow in (
                (matched, ("19", "21"), (0.596719, 0.403281), 1.696681, 0.082421),
                (self.recorded, ("19", "20"), (0.295178, 0.704822), 2.139523, 0.060173)):
            d = next(x for x in report["decisions"] if x["decision"] == "2026-09-30")
            plan = d["plans"][report["primary"]]["cap_q0.75"]
            self.assertEqual(tuple(plan["shares"][s] for s in line), shares)
            self.assertEqual((plan["margin_pp"], plan["shadow_price_pp_per_pp"]), (margin, shadow))
        check = next(x for x in matched["decisions"] if x["decision"] == "2026-09-30")
        alternative = check["plans"]["by_credit_type/average_cuif/performing"]["cap_q0.75"]
        self.assertEqual((alternative["shares"]["21"], alternative["margin_pp"], alternative["shadow_price_pp_per_pp"]),
                         (0.403281, 1.729869, 0.107041))

    def test_inputs_ignore_months_not_yet_public(self):
        decision = 2026 * 12 + 8                                                # 30 September 2026
        later = "2026-07-31T00:00:00.000"                                       # CUIF month d - 2
        altered = dict(self.snapshot, cuif=dict(self.snapshot["cuif"], rows=[
            dict(r, valor=str(Decimal(r["valor"]) * 3)) if r["fecha_corte"] == later else r
            for r in self.snapshot["cuif"]["rows"]]))
        late_rates = dict(self.snapshot, lending_rates=dict(self.snapshot["lending_rates"], rows=[
            dict(r, rate_x_amount="0") if r["fecha_corte"] >= "2026-09-01" else r
            for r in self.snapshot["lending_rates"]["rows"]]))
        results = [cal.evaluate(s, self.rows)["decisions"] for s in (self.snapshot, altered, late_rates)]
        pick = [next(d for d in r if d["decision"] == "2026-09-30") for r in results]
        self.assertEqual(pick[0], pick[1])
        self.assertEqual(pick[0], pick[2])
        self.assertEqual(pick[0]["newest_month"]["cuif"], "2026-06-30")

    def test_arrears_scaling_keeps_the_exposure_weighted_loss(self):
        for d in self.recorded["decisions"]:
            scaled = sum(d["mix"][s] * d["expected_loss_12m_pct"]["performing_arrears_scaled"][s] for s in d["mix"])
            self.assertAlmostEqual(scaled, d["expected_loss_12m_pct"]["performing"]["19"], places=5)

    def test_every_plan_respects_its_cap(self):
        for d in self.recorded["decisions"]:
            for plan in d["plans"].values():
                for q, cap in d["cap_candidates_pct"].items():
                    p = plan[f"cap_q{q}"]
                    self.assertAlmostEqual(sum(p["shares"].values()), 1, places=5)
                    risk = sum(p["shares"][s] * d["arrears_pct"][s] for s in p["shares"])
                    self.assertLessEqual(risk, cap + 1e-5)


if __name__ == "__main__":
    unittest.main()
