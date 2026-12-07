"""Pin the public descriptions of the datasets the assistant cites.

Every explanation the assistant gives cites the public sources behind its
numbers. A citation is a passage quoted from a dataset's published title or
description, which this script fetches from the datos.gov.co metadata API and
pins with its retrieval time. The attribution check (scripts/assistant_eval.py)
then verifies offline that each quoted passage occurs in the pinned text.
See docs/learning/11-spanish-assistant.md.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

VIEWS = "https://www.datos.gov.co/api/views/{}.json"
PAGE = "https://www.datos.gov.co/d/{}"
# What each dataset supplies to the pipeline, and the pinned snapshot that holds its rows.
DATASETS = {
    "rvii-eis8": ("Formato 453: segment balances and arrears (forecasts, outcomes, caps)",
                  "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"),
    "w9zh-vetq": ("Lending rates by credit type, company size and product (margins)",
                  "data/reference/calibration-17e9e8d16307.json.gz"),
    "mxk5-ce6w": ("CUIF financial statements (average funding cost, expected loss)",
                  "data/reference/calibration-17e9e8d16307.json.gz"),
    "axk9-g2nh": ("CDT issuance rates (marginal funding cost)",
                  "data/reference/calibration-17e9e8d16307.json.gz"),
    "yvb2-ppaa": ("Formato 88 lending rates, 2002-2022 (lesson 10)",
                  "data/reference/bridge-5f17716a9bbb.json.gz"),
}


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")


def fetch():
    out = {}
    for dataset, (role, snapshot) in DATASETS.items():
        with urlopen(VIEWS.format(dataset), timeout=60) as response:
            meta = json.load(response)
        out[dataset] = {
            "url": PAGE.format(dataset), "publisher": meta.get("attribution"), "title": meta.get("name"),
            "description": meta.get("description") or "", "rows_updated_at": iso(meta["rowsUpdatedAt"]),
            "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "role": role, "snapshot": snapshot}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path, help="for example docs/sources-2026-12-07.json")
    args = parser.parse_args()
    args.output.write_text(json.dumps(fetch(), indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
