"""Reconstruct as-published bank-segment balances from the SFC's archived monthly workbooks.

Each monthly workbook of *Saldos de cartera por producto* reports one month-end for
every bank. Its cell B5 states when the report was generated, which bounds the
earliest date the values could have been public. This module inventories the
archive, verifies each file against a pinned SHA-256, extracts the commercial
segments and checks every extraction against the indicator the workbook itself
publishes. See docs/learning/06-archived-releases.md.
"""

import argparse
import gzip
import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

if __package__:
    from .xls import read_xls
else:
    from xls import read_xls

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/archive-manifest-2026-12-04.json"
PANEL = ROOT / "data/reference/archive-panel-2026-12-04.json.gz"
CACHE = ROOT / "data/raw/sfc-archive"
PAGE = "https://www.superfinanciera.gov.co/publicaciones/61036/"
DOWNLOAD = ("https://www.superfinanciera.gov.co/loader.php?lServicio=Tools2&lTipo=descargas"
            "&lFuncion=descargar&idFile={}")
SEGMENTS = {"Corporativo": "19", "Empresarial": "20", "Pymes": "21"}
CONCEPTS = {"Vigente": "current", "Vencida 1 a 3 meses": "overdue_1_3",
            "Vencida 3 a 6 meses": "overdue_3_6", "Vencida 6 a 12 meses": "overdue_6_12",
            "Vencida Mayor a 12 meses": "overdue_12_plus", "Saldo Cartera": "gross",
            "Indicador por Mora": "published_ratio"}
MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
          "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


# ---------------------------------------------------------------- reading

def _column_index(letters):
    n = 0
    for ch in letters:
        n = 26 * n + ord(ch) - 64
    return n - 1


def read_xlsx(data):
    """Return {sheet name: {(row, column): value}} with zero-based rows and columns."""
    from io import BytesIO
    with ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = ["".join(si.itertext()) for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))]
        workbook = ElementTree.fromstring(z.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels}
        out = {}
        for sheet in workbook.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet"):
            rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            target = targets[rid].lstrip("/")
            path = target if target.startswith("xl/") else f"xl/{target}"
            values = {}
            for c in ElementTree.fromstring(z.read(path)).iterfind(".//{*}c"):
                v = c.findtext("{*}v")
                if v is None:
                    inline = c.find("{*}is")
                    if inline is None:
                        continue
                    value = "".join(inline.itertext())
                elif c.get("t") == "s":
                    value = strings[int(v)]
                elif c.get("t") in ("str", "inlineStr"):
                    value = v
                elif c.get("t") == "b":
                    value = v == "1"
                else:
                    value = float(v)
                m = re.fullmatch(r"([A-Z]+)(\d+)", c.attrib["r"])
                values[int(m.group(2)) - 1, _column_index(m.group(1))] = value
            out[sheet.get("name")] = values
    return out


def read_workbook(data):
    return read_xls(data) if data[:4] == b"\xd0\xcf\x11\xe0" else read_xlsx(data)


def exact(value):
    """Decimal from a cell. Floats go through repr, the shortest string that round-trips."""
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(str(value))


# ---------------------------------------------------------------- extraction

def _blocks(sheet):
    """{segment: {concept: row}} for the commercial block, found by its labels."""
    rows = {}
    current, in_commercial = None, False
    for row in sorted({r for r, _ in sheet}):
        modality, product, concept = (str(sheet.get((row, c), "")).strip() for c in (1, 2, 3))
        if modality:
            in_commercial = modality.upper() == "COMERCIAL"
        if product:
            current = product if in_commercial and product in SEGMENTS else None
        if current and concept in CONCEPTS:
            rows.setdefault(current, {})[CONCEPTS[concept]] = row
    return rows


def extract(data, month):
    """Bank-segment balances, release evidence and checks for one archived workbook."""
    sheets = read_workbook(data)
    banks, system = sheets["Bancos"], sheets["Total Sistema"]
    balance = str(banks.get((3, 1), ""))
    generated = str(banks.get((4, 1), ""))
    if f"Fecha de Balance: {month}" not in balance:
        raise ValueError(f"Workbook reports {balance!r}, not {month}")
    stamp = re.search(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})", generated)
    columns = {}
    for (row, col), label in banks.items():
        m = re.fullmatch(r"01-(\d{3}) (.+)", str(label).strip()) if row == 8 else None
        if m and m.group(1) != "999":                      # 999 is an aggregate, not a bank
            columns[col] = (str(int(m.group(1))), m.group(2).strip())
    if str(system.get((8, 4), "")).split(" ")[0] != "01-999":
        raise ValueError("Total Sistema column E is not the bank aggregate")
    bank_rows, system_rows = _blocks(banks), _blocks(system)
    if set(bank_rows) != set(SEGMENTS) or set(system_rows) != set(SEGMENTS):
        raise ValueError(f"Commercial segments not found in {month}")
    records, checks = [], []
    for segment, code in SEGMENTS.items():
        rows = bank_rows[segment]
        if set(rows) != set(CONCEPTS.values()):
            raise ValueError(f"Missing concept rows for {segment} in {month}")
        total_g = total_c = Decimal(0)
        for col, (bank, name) in sorted(columns.items()):
            values = {k: banks.get((r, col)) for k, r in rows.items() if k != "published_ratio"}
            if all(v in (None, "", 0, 0.0) for v in values.values()):
                continue
            amounts = {k: exact(v) if v not in (None, "") else Decimal(0) for k, v in values.items()}
            total_g += amounts["gross"]
            total_c += amounts["current"]
            records.append({"month": month, "bank_code": bank, "bank_name": name, "segment_code": code,
                            **{k: str(v) for k, v in amounts.items()}})
        published = exact(system[system_rows[segment]["published_ratio"], 4])
        rebuilt = (total_g - total_c) / total_g
        checks.append({"segment": segment.lower(), "published_ratio": str(published),
                       "rebuilt_minus_published_bp": float(10000 * (rebuilt - published))})
    return {"month": month, "balance_label": balance, "generated": stamp.group(0) if stamp else None,
            "banks": len(columns), "checks": checks}, records


# ---------------------------------------------------------------- inventory and cache

def inventory(html):
    """Every dated workbook link on the archive page: idFile, label and month (YYYY-MM)."""
    import html as markup
    out = []
    for identifier, label in re.findall(r'<a href="[^"]*idFile=(\d+)"[^>]*>([^<]*)</a>', html):
        label = markup.unescape(label).strip()
        m = re.fullmatch(r"(\w+)\s+(\d{4})", label)
        month = None
        if m and m.group(1).lower() in MONTHS:
            month = f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}"
        out.append({"id": identifier, "label": label, "month": month})
    return out


PINNED = ROOT / "data/reference/workbooks"


def fetch(identifier, cache=CACHE):
    """Workbook bytes from the committed pins, the local cache or the SFC site, in that order."""
    pinned = PINNED / f"{identifier}.xlsx"
    if pinned.exists():
        return pinned.read_bytes()
    path = cache / f"{identifier}.bin"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        request = Request(DOWNLOAD.format(identifier), headers={"User-Agent": "research-replay"})
        with urlopen(request, timeout=120) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def build(manifest, cache=CACHE):
    """Verify every pinned workbook and extract it. Returns (releases, records)."""
    releases, records = [], []
    for entry in manifest["workbooks"]:
        data = fetch(entry["id"], cache)
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Workbook {entry['id']} ({entry['month']}) changed: {digest}")
        release, rows = extract(data, entry["month"])
        releases.append(release)
        records.extend(rows)
    return releases, records


def load_panel(path=PANEL):
    """Load the committed extraction and verify its digest against the manifest."""
    manifest = json.loads(MANIFEST.read_text())
    raw = gzip.decompress(path.read_bytes())
    if hashlib.sha256(raw).hexdigest() != manifest["panel_sha256"]:
        raise ValueError("Archive panel digest does not match the manifest")
    return json.loads(raw)


def panel_bytes(releases, records):
    return json.dumps({"releases": releases, "records": records}, indent=1, sort_keys=True).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    replay = sub.add_parser("replay", help="re-extract the pinned workbooks and compare with the panel")
    replay.add_argument("--cache", type=Path, default=CACHE)
    sub.add_parser("inventory", help="list the archive page's workbooks (network)")
    args = parser.parse_args()
    if args.command == "inventory":
        request = Request(PAGE, headers={"User-Agent": "research-replay"})
        with urlopen(request, timeout=60) as response:
            print(json.dumps(inventory(response.read().decode("utf-8", "replace")), indent=1))
        return
    manifest = json.loads(MANIFEST.read_text())
    releases, records = build(manifest, args.cache)
    raw = panel_bytes(releases, records)
    digest = hashlib.sha256(raw).hexdigest()
    print(json.dumps({"workbooks": len(releases), "records": len(records), "panel_sha256": digest,
                      "matches_manifest": digest == manifest["panel_sha256"]}, indent=1))


if __name__ == "__main__":
    main()
