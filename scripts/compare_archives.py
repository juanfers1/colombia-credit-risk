"""Compare the frozen bank panel with the SFC's two dated Excel publications."""

import argparse
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

if __package__:
    from .coverage import CURRENT, GROSS, SEGMENTS, load_snapshot
else:
    from coverage import CURRENT, GROSS, SEGMENTS, load_snapshot

# These two workbooks share the same documented worksheet layout.
ARCHIVES = {
    "2023-07": ("1068330", "d4d8575df5bb46359e1896404bcd441081f86685f12b5e9f6c1a592b9a38e6d6"),
    "2023-08": ("1068637", "c1b3f9eb58ed0bd62c634c69722ec3df9c881e71919db8fd7174cf42940145ee"),
}


def cells(workbook, sheet, strings):
    result = {}
    for cell in ElementTree.fromstring(workbook.read(sheet)).iterfind(".//{*}c"):
        value = cell.findtext("{*}v")
        if value is not None:
            result[cell.attrib["r"]] = strings[int(value)] if cell.get("t") == "s" else value
    return result


def compare(rows, archive, month):
    with ZipFile(archive) as workbook:
        strings = ["".join(item.itertext()) for item in
                   ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))]
        banks = cells(workbook, "xl/worksheets/sheet1.xml", strings)
        system = cells(workbook, "xl/worksheets/sheet5.xml", strings)
    if not system["E9"].startswith("01-999") or month not in banks["B4"]:
        raise ValueError("Unexpected reporting scope or date")
    columns = {str(int(label[3:6])): cell[:-1] for cell, label in banks.items()
               if re.fullmatch(r"[A-Z]+9", cell) and re.match(r"01-\d{3} ", label)}
    for segment, first in zip(("19", "20", "21"), (294, 304, 314)):
        selected = {str(r["codigo_entidad"]): r for r in rows if
                    r["fecha_corte"].startswith(month) and str(r["unicap"]) == segment
                    and str(r["renglon"]) == "5"}
        if set(selected) - columns.keys():
            raise ValueError("Missing workbook bank column")
        gross = sum(Decimal(r[GROSS]) for r in selected.values())
        current = sum(Decimal(r[CURRENT]) for r in selected.values())
        observed = (gross - current) / gross
        published = Decimal(system[f"E{first + 8}"])
        workbook_gross = Decimal(0)
        workbook_current = Decimal(0)
        delta_gross_23 = Decimal(0)
        delta_current_23 = Decimal(0)
        changed = []
        for bank, col in columns.items():
            row = selected.get(bank, {})
            old_gross = Decimal(banks.get(f"{col}{first + 5}", "0"))
            old_current = Decimal(banks.get(f"{col}{first}", "0"))
            workbook_gross += old_gross
            workbook_current += old_current
            delta_gross = Decimal(row.get(GROSS, "0")) - old_gross
            delta_current = Decimal(row.get(CURRENT, "0")) - old_current
            if bank == "23":
                delta_gross_23, delta_current_23 = delta_gross, delta_current
            if abs(delta_gross) > 1 or abs(delta_current) > 1:
                changed.append(bank)
        archive_ratio = 1 - workbook_current / workbook_gross
        substituted = 1 - (workbook_current + delta_current_23) / (workbook_gross + delta_gross_23)
        yield {"month": month, "segment": SEGMENTS[segment], "published_pct": str(100 * published),
               "workbook_gross_cop": str(workbook_gross), "workbook_current_cop": str(workbook_current),
               "workbook_pct": str(100 * archive_ratio),
               "workbook_minus_published_bp": str(10000 * (archive_ratio - published)),
               "bank_23_substitution_bp": str(10000 * (substituted - archive_ratio)),
               "remaining_vintage_gap_bp": str(10000 * (observed - substituted)),
               "snapshot_pct": str(100 * observed), "gap_bp": str(10000 * (observed - published)),
               "bank_codes_with_balance_difference_over_one_peso": changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--cache", type=Path, default=Path(__file__).resolve().parents[1] / "data/reference/workbooks")
    args = parser.parse_args()
    rows = load_snapshot(args.snapshot)
    args.cache.mkdir(parents=True, exist_ok=True)
    results = []
    for month, (identifier, digest) in ARCHIVES.items():
        path = args.cache / f"{identifier}.xlsx"
        if not path.exists():
            url = ("https://www.superfinanciera.gov.co/loader.php?"
                   f"idFile={identifier}&lFuncion=descargar&lServicio=Tools2&lTipo=descargas")
            with urlopen(url, timeout=60) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Source workbook changed for {month}")
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Cached workbook checksum failed for {month}")
        results.extend(compare(rows, path, month))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
