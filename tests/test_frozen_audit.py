import gzip
import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.compare_archives import ARCHIVES, compare
from scripts.coverage import load_snapshot, summarize

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data/reference"


class FrozenAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((ROOT / "docs/coverage-2026-12-03.json").read_text())
        cls.rows = load_snapshot(REFERENCE / (cls.audit["snapshot"]["file"] + ".gz"))

    def test_snapshot_replays_entire_manifest(self):
        expected = {k: v for k, v in self.audit.items() if k != "snapshot"}
        self.assertEqual(summarize(self.rows), expected)

    def test_modified_compressed_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / (self.audit["snapshot"]["file"] + ".gz")
            path.write_bytes(gzip.compress(b"[]"))
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_snapshot(path)

    def test_six_published_rates_and_bank_substitutions(self):
        expected = {
            "2023-07": {"corporativo": "1.1522", "empresarial": "3.0431", "pymes": "-2.3922"},
            "2023-08": {"corporativo": "1.0638", "empresarial": "4.3245", "pymes": "-2.4036"},
        }
        for month, (identifier, digest) in ARCHIVES.items():
            book = REFERENCE / "workbooks" / f"{identifier}.xlsx"
            self.assertEqual(hashlib.sha256(book.read_bytes()).hexdigest(), digest)
            results = list(compare(self.rows, book, month))
            self.assertCountEqual([r["segment"] for r in results], expected[month].keys())
            for r in results:
                with self.subTest(month=month, segment=r["segment"]):
                    within = Decimal(r["workbook_minus_published_bp"])
                    substitution = Decimal(r["bank_23_substitution_bp"])
                    remainder = Decimal(r["remaining_vintage_gap_bp"])
                    self.assertLess(abs(within), Decimal("0.000000002"))
                    self.assertLess(abs(remainder), Decimal("0.000000000001"))
                    self.assertEqual(substitution.quantize(Decimal("0.0001")),
                                     Decimal(expected[month][r["segment"]]))
                    self.assertLess(abs(within + substitution + remainder - Decimal(r["gap_bp"])),
                                    Decimal("1e-20"))
