"""The plans awaiting their outcomes are frozen: they must be scored as recorded, never re-planned."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs" / "prospective-plans-2026-12-13.json"
FROZEN_SHA256 = "94a3eeba29b6e641bb554efcf96806d57e14d56894051eebb40e3520b36495d1"


class FrozenPlansTests(unittest.TestCase):
    def test_the_record_is_unchanged(self):
        # A failure here means the frozen record was edited. Add a new record instead.
        self.assertEqual(hashlib.sha256(RECORD.read_bytes()).hexdigest(), FROZEN_SHA256)

    def test_the_record_covers_the_three_pending_decisions(self):
        record = json.loads(RECORD.read_text())
        for source in record["sources"].values():
            self.assertEqual(sorted({p["decision"] for p in source["pending_plans"]}), sorted(record["outcome_months_needed"]))

    def test_committed_files_still_agree_while_the_decisions_are_pending(self):
        """Once a newer snapshot turns these decisions into scored plans, this check has nothing left to compare."""
        record = json.loads(RECORD.read_text())
        for name, source in record["sources"].items():
            frozen = {(p["scope"], p["decision"], p["model"], p["cap_quantile"]): p for p in source["pending_plans"]}
            for p in json.loads((ROOT / name).read_text()).get("pending_plans", []):
                key = (p["scope"], p["decision"], p["model"], p["cap_quantile"])
                if key in frozen:
                    self.assertEqual(p, frozen[key], key)


if __name__ == "__main__":
    unittest.main()
