"""Audit the public sources for commercial arrears by credit type before 2015.

Formato 88 prices commercial lending in three credit types: *ordinario*, *preferencial o
corporativo* and *de tesorería*. A two-segment backtest would also need gross and overdue
balances for the same categories. This script records the part of that audit a program can
check and repeat:

- every capture unit and row of the SFC's Formato 453 dataset (`rvii-eis8`), with its first
  and last month, its row count and whether its label names a credit type;
- the labels in the 31 archived *saldos de cartera* workbooks dated before 2015, which the
  archive page lists and lesson 6 did not use;
- from the pinned calibration snapshot, how the current lending-rate data (`w9zh-vetq`, July 2022
  to August 2026) split disbursed volume between credit type and company size. This shows whether
  *preferencial o corporativo* and large firms are the same loans. It needs no network.

`findings` derives the conclusions from that evidence, so a test can recheck them without the
network. The definitions and the Banco de la República publications are recorded by hand in
docs/data.md. See docs/learning/10-bridging-sources.md, section 8.

Usage: python3 scripts/credit_type_audit.py docs/credit-type-audit-2026-12-07.json
"""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if __package__:
    from . import archives
    from . import calibration as cal
else:
    import archives
    import calibration as cal

RESOURCE = "https://www.datos.gov.co/resource/rvii-eis8.json"
METADATA = "https://www.datos.gov.co/api/views/rvii-eis8.json"
UNITS_QUERY = {"$select": "unicap,descrip_uc,renglon,desc_renglon,min(fecha_corte) as first,"
                          "max(fecha_corte) as last,count(*) as n",
               "$group": "unicap,descrip_uc,renglon,desc_renglon", "$order": "unicap,renglon", "$limit": 1000}
CREDIT_TYPE = ("preferencial", "ordinari", "tesorer")      # Formato 88's commercial credit types
SIZE = ("corporativ", "empresarial", "pyme")               # Formato 453's size segments
TERMS = ("comercial", *SIZE, *CREDIT_TYPE)


def get_json(url):
    request = Request(url, headers={"User-Agent": "research-audit"})
    with urlopen(request, timeout=180) as response:
        return json.loads(response.read())


def formato453_units():
    """Every (unit, row) of rvii-eis8 with its label, first and last month and row count."""
    rows = get_json(f"{RESOURCE}?{urlencode(UNITS_QUERY)}")
    return [{"unicap": int(r["unicap"]), "unit": r["descrip_uc"].strip(), "renglon": int(r["renglon"]),
             "row": r["desc_renglon"].strip(), "first": r["first"][:10], "last": r["last"][:10], "n": int(r["n"])}
            for r in rows]


def workbook_evidence(identifier, label, data):
    """Sheets, digest and the commercial labels of one archived workbook, with counts of TERMS."""
    sheets = archives.read_workbook(data)
    texts = [str(v).strip() for cells in sheets.values() for v in cells.values() if isinstance(v, str)]
    low = [t.lower() for t in texts]
    dates = sorted({t for t in texts if re.search(r"(?i)fecha de corte", t)})
    return {"id": identifier, "label": label, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "sheets": list(sheets), "cut_off_lines": dates[:4],
            "term_counts": {w: sum(t.count(w) for t in low) for w in TERMS},
            "commercial_labels": sorted({t for t in texts if "comercial" in t.lower()})}


def type_by_size(snapshot=None, excluded=None):
    """Disbursed volume by credit type and company size, without overdrafts and business cards (the
    primary product scope), as shares: of each credit type by size and of each size by credit type."""
    snapshot = snapshot or cal.load(cal.BRIDGE_SNAPSHOT.parent / "calibration-17e9e8d16307.json.gz")
    if excluded is None:
        excluded = cal.excluded_rows(snapshot, cal.load_bridge(cal.BRIDGE_SNAPSHOT)["outside_f88_products"],
                                     cal.PRIMARY_SCOPE)
    volume = defaultdict(Decimal)
    for r in snapshot["lending_rates"]["rows"]:
        volume[r["tipo_de_cr_dito"], r["tama_o_de_empresa"]] += Decimal(r["amount"])
    for r in excluded:
        volume[r["tipo_de_cr_dito"], r["tama_o_de_empresa"]] -= Decimal(r["amount"])
    if any(v < 0 for v in volume.values()):
        raise ValueError("excluded products exceed a credit type and size cell")
    types, sizes = sorted({t for t, _ in volume}), sorted({z for _, z in volume})
    total = sum(volume.values())
    by_type = {t: sum(volume[t, z] for z in sizes) for t in types}
    by_size = {z: sum(volume[t, z] for t in types) for z in sizes}
    months = sorted({r["fecha_corte"][:7] for r in snapshot["lending_rates"]["rows"]})
    return cal.rounded({
        "dataset": "w9zh-vetq", "months": [months[0], months[-1]], "product_scope": cal.PRIMARY_SCOPE,
        "volume_cop_trillions": total / Decimal(10) ** 12,
        "type_share": {t: by_type[t] / total for t in types},
        "size_share_within_type": {t: {z: volume[t, z] / by_type[t] for z in sizes} for t in types},
        "type_share_within_size": {z: {t: volume[t, z] / by_size[z] for t in types} for z in sizes},
    })


def findings(evidence):
    """The conclusions the audit draws, computed only from the recorded evidence."""
    units = evidence["formato453"]["units"]
    commercial = [u for u in units if u["unit"].upper().startswith("CARTERA COMERCIAL")]
    books = evidence["archived_workbooks"]
    return {
        "formato453_first_month": min(u["first"] for u in units),
        "formato453_rows_before_2015": sum(1 for u in units if u["first"] < "2015-01-01"),
        "formato453_commercial_units": sorted({u["unit"] for u in commercial}),
        "formato453_rows_naming_a_credit_type": [u for u in units
                                                 if any(w in (u["unit"] + " " + u["row"]).lower() for w in CREDIT_TYPE)],
        "archived_workbooks_checked": len(books),
        "archived_workbooks_naming_a_credit_type": [b["label"] for b in books
                                                    if any(b["term_counts"][w] for w in CREDIT_TYPE)],
        "archived_workbooks_naming_a_size_segment": [b["label"] for b in books if any(b["term_counts"][w] for w in SIZE)],
        "archived_commercial_labels": sorted({lab for b in books for lab in b["commercial_labels"]}),
        "preferential_volume_outside_large_firms": round(1 - evidence["type_by_size"]["size_share_within_type"][
            "Comercial preferencial o corporativo"]["Gran empresa"], 6),
        "large_firm_volume_at_the_ordinary_type": evidence["type_by_size"]["type_share_within_size"][
            "Gran empresa"]["Comercial ordinario"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("output")
    args = parser.parse_args()
    manifest = json.loads(archives.MANIFEST.read_text())
    meta = get_json(METADATA)
    books = [workbook_evidence(w["id"], w["label"], archives.fetch(w["id"])) for w in manifest["not_used"]]
    evidence = {
        "retrieved_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "formato453": {"dataset": "rvii-eis8", "url": "https://www.datos.gov.co/d/rvii-eis8", "name": meta["name"],
                       "rows_updated_at": datetime.fromtimestamp(meta["rowsUpdatedAt"], timezone.utc).isoformat(),
                       "query": UNITS_QUERY, "units": formato453_units()},
        "archived_workbooks": books,
        "archive_page": manifest["page"],
        "type_by_size": type_by_size(),
    }
    evidence["findings"] = findings(evidence)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(evidence, f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
