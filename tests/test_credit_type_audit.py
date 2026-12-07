import copy
import json
import unittest
from decimal import Decimal as D
from pathlib import Path

from scripts import calibration as cal
from scripts import credit_type_audit as audit

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/credit-type-audit-2026-12-07.json"


class RecordedAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text())

    def test_findings_follow_from_the_recorded_evidence(self):
        evidence = {k: v for k, v in self.report.items() if k != "findings"}
        self.assertEqual(audit.findings(evidence), self.report["findings"])

    def test_no_public_source_splits_commercial_arrears_by_credit_type(self):
        f = self.report["findings"]
        self.assertEqual(f["formato453_first_month"], "2015-01-31")
        self.assertEqual(f["formato453_rows_before_2015"], 0)
        self.assertEqual(f["formato453_rows_naming_a_credit_type"], [])
        self.assertIn("CARTERA COMERCIAL CORPORATIVO", f["formato453_commercial_units"])
        self.assertEqual(f["archived_workbooks_checked"], 31)
        self.assertEqual(f["archived_workbooks_naming_a_credit_type"], [])
        self.assertEqual(f["archived_workbooks_naming_a_size_segment"], [])
        self.assertEqual(f["archived_commercial_labels"], ["COMERCIAL"])
        labels = [b["label"] for b in self.report["archived_workbooks"]]
        self.assertEqual(labels, [w["label"] for w in json.loads(
            (ROOT / "docs/archive-manifest-2026-12-04.json").read_text())["not_used"]])

    def test_type_by_size_regenerates_from_the_pinned_snapshots(self):
        shares = audit.type_by_size()
        self.assertEqual(shares, self.report["type_by_size"])
        self.assertEqual(shares["months"], ["2022-07", "2026-08"])
        self.assertAlmostEqual(self.report["findings"]["preferential_volume_outside_large_firms"], 0.20478, places=6)
        self.assertAlmostEqual(self.report["findings"]["large_firm_volume_at_the_ordinary_type"], 0.54329, places=6)
        for within in (shares["size_share_within_type"], shares["type_share_within_size"]):
            for row in within.values():
                self.assertAlmostEqual(sum(row.values()), 1, places=5)


class AuditLogicTests(unittest.TestCase):
    """Synthetic evidence, for the logic only: the audit must flag a source that does split by credit type."""

    def evidence(self):
        unit = {"unicap": 19, "unit": "CARTERA COMERCIAL CORPORATIVO", "renglon": 5, "row": "CORPORATIVO",
                "first": "2015-01-31", "last": "2026-09-30", "n": 10}
        book = {"label": "Diciembre 2014", "term_counts": {w: 0 for w in audit.TERMS}, "commercial_labels": ["COMERCIAL"]}
        shares = {"size_share_within_type": {"Comercial preferencial o corporativo": {"Gran empresa": 0.75}},
                  "type_share_within_size": {"Gran empresa": {"Comercial ordinario": 0.5}}}
        return {"formato453": {"units": [unit]}, "archived_workbooks": [book], "type_by_size": shares}

    def test_a_credit_type_row_or_an_earlier_month_is_flagged(self):
        e = self.evidence()
        clean = audit.findings(e)
        self.assertEqual((clean["formato453_rows_naming_a_credit_type"], clean["formato453_rows_before_2015"]), ([], 0))
        e2 = copy.deepcopy(e)
        e2["formato453"]["units"].append({**e["formato453"]["units"][0], "unicap": 40, "row": "COMERCIAL PREFERENCIAL",
                                          "first": "2010-01-31"})
        flagged = audit.findings(e2)
        self.assertEqual(len(flagged["formato453_rows_naming_a_credit_type"]), 1)
        self.assertEqual(flagged["formato453_rows_before_2015"], 1)
        self.assertEqual(flagged["formato453_first_month"], "2010-01-31")

    def test_a_workbook_naming_a_credit_type_or_size_is_flagged(self):
        e = self.evidence()
        e["archived_workbooks"][0]["term_counts"]["ordinari"] = 2
        e["archived_workbooks"][0]["term_counts"]["pyme"] = 1
        f = audit.findings(e)
        self.assertEqual(f["archived_workbooks_naming_a_credit_type"], ["Diciembre 2014"])
        self.assertEqual(f["archived_workbooks_naming_a_size_segment"], ["Diciembre 2014"])
        self.assertEqual((f["preferential_volume_outside_large_firms"], f["large_firm_volume_at_the_ordinary_type"]),
                         (0.25, 0.5))

    def test_type_by_size_refuses_an_exclusion_larger_than_its_cell(self):
        row = {"tipo_de_cr_dito": "Comercial ordinario", "tama_o_de_empresa": "Gran empresa", "amount": "10",
               "fecha_corte": "2022-07-01T00:00:00.000"}
        with self.assertRaises(ValueError):
            audit.type_by_size({"lending_rates": {"rows": [row]}}, [{**row, "amount": "11"}])


class LessonTenSectionEightTests(unittest.TestCase):
    MARGINS = {"19": D("1.706101"), "20": D("2.088581")}          # size-free, 31 October 2023 (section 5)
    CAPS = (D("4.293728"), D("4.911214"), D("5.477359"))         # 50th, 75th, 90th percentile caps

    def plan(self, forecast, cap):
        p = cal.solve(self.MARGINS, forecast, cap)
        return p and ({s: round(float(x), 6) for s, x in p["shares"].items()}, round(float(p["margin_pp"]), 6),
                      round(float(p["shadow_price_pp_per_pp"]), 6))

    def test_lesson_10_two_segment_example(self):
        carry = {"19": D("2.336118"), "20": D("4.789792")}
        self.assertEqual(self.plan(carry, self.CAPS[1]), ({"19": 0.0, "20": 1.0}, 2.088581, 0.0))
        self.assertEqual(self.plan(carry, self.CAPS[0]), ({"19": 0.202172, "20": 0.797828}, 2.011254, 0.155881))
        self.assertIsNone(self.plan({"19": carry["20"], "20": carry["20"]}, self.CAPS[0]))   # one series: infeasible
        boosting = {"19": D("2.399134"), "20": D("5.220952")}                                # the check
        self.assertEqual(self.plan(boosting, self.CAPS[0]), ({"19": 0.328591, "20": 0.671409}, 1.962902, 0.135544))
        self.assertEqual(self.plan(boosting, self.CAPS[1])[2], 0.135544)
        one = {"19": boosting["20"], "20": boosting["20"]}
        self.assertEqual([self.plan(one, c) for c in self.CAPS],
                         [None, None, ({"19": 0.0, "20": 1.0}, 2.088581, 0.0)])

    def test_one_series_never_binds_the_cap(self):
        """With equal forecasts the cap is r <= c for every x: the plan is all the higher margin, or none."""
        for r in (D("3.9"), D("4.911214"), D("6")):
            p = cal.solve(self.MARGINS, {"19": r, "20": r}, self.CAPS[1])
            if r <= self.CAPS[1]:
                self.assertEqual((p["shares"]["20"], p["cap_binds"], p["shadow_price_pp_per_pp"]), (1, False, 0))
            else:
                self.assertIsNone(p)


if __name__ == "__main__":
    unittest.main()
