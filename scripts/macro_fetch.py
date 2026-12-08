"""Fetch and pin two public macroeconomic series, each dated by its release.

* Banco de la República's monetary policy rate, as compiled daily by the Bank for
  International Settlements (dataset WS_CBPOL, series D.CO). A rate is decided at a
  board meeting, announced the same day and in force from the next business day, so
  the rate in force on a date was public on that date. It is never revised.
* DANE's *Indicador de Seguimiento a la Economía* (ISE), a monthly index of economic
  activity. DANE revises it with every release and keeps each past release online.
  For every release this module reads the seasonally and calendar adjusted total
  index as then published, and the publication date printed on the release's
  technical bulletin.

Usage:
    python3 scripts/macro_fetch.py docs/macro-manifest-2026-12-07.json \
        data/reference/macro-2026-12-07.json.gz

Downloads are cached in data/raw/ise-archive. With an existing manifest, every file
is checked against its pinned SHA-256 and the extract is rebuilt from the cache. The BIS
policy-rate CSV is committed (gzip) under data/reference and replayed from there.
See docs/learning/12-macro-predictors.md.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import ssl
import subprocess
import time
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

if __package__:
    from .archives import read_xlsx
    from .xls import read_xls
else:
    from archives import read_xlsx
    from xls import read_xls

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/raw/ise-archive"
POLICY_FILE = "data/reference/bis-ws-cbpol-d-co-{day}.csv.gz"   # committed: the BIS query has no end date
DANE = "https://www.dane.gov.co"
ISE_PAGES = {
    "current": DANE + "/index.php/estadisticas-por-tema/cuentas-nacionales/indicador-de-seguimiento-a-la-economia-ise",
    "archive": DANE + "/index.php/estadisticas-por-tema/cuentas-nacionales/"
                      "indicador-de-seguimiento-a-la-economia-ise/historicos-ise-comunicados-y-boletines",
}
BIS = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.CO?format=csv&startPeriod={start}"
POLICY_START = "2014-01-01"
FIRST_REFERENCE = "2014-01"            # releases older than this are not needed by any feature
USER_AGENT = "Mozilla/5.0 (compatible; public-data research replay)"
MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
          "sep": 9, "oct": 10, "nov": 11, "dic": 12}
MONTH_WORD = (r"(ene(?:ro)?|feb(?:rero)?|mar(?:zo)?|abr(?:il)?|may(?:o)?|jun(?:io)?|jul(?:io)?|"
              r"ago(?:sto)?|sep(?:t(?:iembre)?)?|oct(?:ubre)?|nov(?:iembre)?|dic(?:iembre)?)")
FULL_MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
               "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
               "diciembre": 12}


# ---------------------------------------------------------------- network

def download(url, timeout=120):
    """GET a URL. DANE accepts only TLS 1.3, which a Python built on LibreSSL 2.8 (the macOS
    Command Line Tools) cannot negotiate; then the system curl makes the same request."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except URLError as error:
        if not isinstance(error.reason, ssl.SSLError):
            raise
    result = subprocess.run(["curl", "--silent", "--show-error", "--fail", "--location",
                             "--max-time", str(timeout), "--user-agent", USER_AGENT, url],
                            capture_output=True, check=True)
    return result.stdout


def cached(url, cache=CACHE, pause=0.5):
    """File bytes from the local cache, downloading them once."""
    path = cache / url.rsplit("/", 1)[1]
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(download(url))
        time.sleep(pause)
    return path.read_bytes()


# ---------------------------------------------------------------- ISE inventory

def reference_month(filename):
    """The month a release reports, from its file name (YYYY-MM), or None."""
    stem = filename.rsplit(".", 1)[0].lower()
    found = re.findall(MONTH_WORD + r"[_\- ]?(\d{4}|\d{2})(?!\d)", stem)
    if not found:
        return None
    word, year = found[-1]
    year = int(year) + (2000 if len(year) == 2 else 0)
    return f"{year}-{MONTHS[word[:3]]:02d}"


def kind(filename):
    name = filename.lower()
    if name.endswith((".xls", ".xlsx")) and re.match(r"an(e)?x", name):
        return "anexo"
    if name.endswith(".pdf") and name.startswith("bol"):
        return "boletin"
    if name.endswith(".pdf") and name.startswith("cp"):
        return "comunicado"
    return None


def inventory(pages):
    """Releases by reference month: the URLs of their workbooks, bulletin and press release."""
    releases = {}
    for html in pages:
        for href in re.findall(r'href="(/files/[^"]+\.(?:xlsx?|pdf))"', html, re.I):
            filename = href.rsplit("/", 1)[1]
            k, month = kind(filename), reference_month(filename)
            if k is None or month is None or month < FIRST_REFERENCE:
                continue
            entry = releases.setdefault(month, {"anexo": [], "boletin": [], "comunicado": []})
            if DANE + href not in entry[k]:
                entry[k].append(DANE + href)
    for entry in releases.values():
        for urls in entry.values():
            urls.sort(key=anexo_preference)
    return dict(sorted(releases.items()))


def anexo_preference(url):
    """Prefer the workbook that reports the total index, then the 9-activity tables."""
    name = url.rsplit("/", 1)[1].lower()
    for rank, cue in enumerate(("total", "9actividades", "09actividades", "12")):
        if cue in name:
            return rank, name
    return 9, name


# ---------------------------------------------------------------- ISE workbooks

def read_workbook(data):
    return read_xls(data) if data[:4] == b"\xd0\xcf\x11\xe0" else read_xlsx(data)


def _text(value):
    return re.sub(r"\s+", " ", str(value)).strip().lower() if isinstance(value, str) else ""


def _year_of(value):
    """A year cell: a number, or text such as '2013Pr' or '2012p' for provisional years."""
    if isinstance(value, float) and 1990 < value < 2100 and value == int(value):
        return int(value)
    m = re.match(r"\s*((?:19|20)\d\d)\s*(?:p|pr|pr\.|p\.)?\s*$", value, re.I) if isinstance(value, str) else None
    return int(m.group(1)) if m else None


def _month_of(value):
    text = _text(value)
    return FULL_MONTHS.get(text) or (MONTHS.get(text[:3]) if len(text) >= 3 and text[:3] in MONTHS
                                     and text.rstrip(".").isalpha() and len(text) <= 10 else None)


ADJUSTED = ("desestacionalizad", "corregida de efecto estacional", "ajustados por efecto estacional",
            "ajustada por efecto estacional", "efecto estacional y calendario", "efectos estacionales")
TOTAL_ROW = ("indicador de seguimiento a la econom", "ise total", "total ise", "ise")


class Sequence:
    """Assign a year to each month cell from the order of the months.

    The first labelled year starts the count, and the year advances whenever the
    month does not increase. A year label that disagrees with the count (one
    workbook labels its 2020 rows 2019) is recorded, and the count is kept.
    """

    def __init__(self):
        self.year, self.month, self.mismatches = None, None, []

    def next(self, label, month):
        labelled = _year_of(label)
        if self.year is None:
            self.year = labelled
        elif month is not None and self.month is not None and month <= self.month:
            self.year += 1
        if labelled is not None and self.year is not None and labelled != self.year:
            self.mismatches.append(f"year label {labelled} read as {self.year}")
        if month is not None:
            self.month = month
        return self.year


def vertical_series(sheet):
    """Year and month in columns A-B, one index column per series: read the adjusted index.

    The adjusted index is the leftmost column from C on whose header names the
    adjusted series; the growth-rate columns come after the index columns.
    Returns (series, year-label mismatches), or None.
    """
    rows = {}
    for (r, c), v in sheet.items():
        rows.setdefault(r, {})[c] = v
    column = None
    for r in sorted(rows)[:40]:
        cues = [c for c, v in rows[r].items() if c >= 2 and any(cue in _text(v) for cue in ADJUSTED)]
        if cues:
            column = min(cues)
            break
    if column is None:
        return None
    series, sequence = {}, Sequence()
    for r in sorted(rows):
        row = rows[r]
        month = _month_of(row.get(1))
        if month is None:
            continue
        year = sequence.next(row.get(0), month)
        value = row.get(column)
        if year and isinstance(value, float):
            series[f"{year}-{month:02d}"] = value
    return (series, sequence.mismatches) if series else None


def horizontal_series(sheet):
    """Years and months across two header rows, activities down the rows: read the total row.

    Returns (series, year-label mismatches), or None.
    """
    rows = {}
    for (r, c), v in sheet.items():
        rows.setdefault(r, {})[c] = v
    year_row = next((r for r in sorted(rows) if sum(_year_of(v) is not None
                                                     for c, v in rows[r].items() if c > 0) >= 3), None)
    if year_row is None:
        return None
    month_row = year_row + 1
    total = None
    for r in sorted(rows):
        if r <= month_row:
            continue
        labels = [_text(rows[r].get(c)) for c in (0, 1, 2)]
        if any(any(label.startswith(cue) for cue in TOTAL_ROW) for label in labels if label):
            total = r
            break
    if total is None:
        return None
    series, sequence = {}, Sequence()
    for c in sorted(set(rows.get(month_row, {}))):
        month = _month_of(rows[month_row][c])
        if month is None:
            continue
        year = sequence.next(rows[year_row].get(c), month)
        value = rows[total].get(c)
        if year and isinstance(value, float):
            series[f"{year}-{month:02d}"] = value
    return (series, sequence.mismatches) if series else None


def adjusted_total(workbook):
    """The seasonally and calendar adjusted total ISE index, {YYYY-MM: index}, the sheet it was
    read from, and any year labels that disagreed with the month sequence."""
    for name, sheet in workbook.items():
        heading = " ".join(_text(v) for (r, c), v in sheet.items() if r < 12 and isinstance(v, str))
        if not any(cue in heading for cue in ADJUSTED):
            continue
        if "concepto" not in heading and "actividades" in heading:
            continue                       # a vertical sheet for one activity group, not the total
        found = horizontal_series(sheet) if "concepto" in heading else vertical_series(sheet)
        if found:
            return found[0], name, found[1]
    raise ValueError("No seasonally adjusted total ISE index found")


def annual_growth(series, month):
    """Year-over-year growth of the index in percent, from the same release's values."""
    year, m = map(int, month.split("-"))
    before = f"{year - 1}-{m:02d}"
    if before not in series or month not in series:
        return None
    return 100 * (series[month] / series[before] - 1)


# ---------------------------------------------------------------- bulletin dates

def pdf_text(data):
    """Literal strings drawn by the page content streams of a PDF, in order (enough for a cover)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            stream = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        for block in re.findall(rb"\[(.*?)\]\s*TJ|\(((?:\\.|[^\\)])*)\)\s*Tj", stream, re.S):
            raw = block[0] or block[1]
            parts = re.findall(rb"\(((?:\\.|[^\\)])*)\)", raw) if block[0] else [raw]
            text = b"".join(re.sub(rb"\\(.)", rb"\1", p) for p in parts)
            out.append(text.decode("latin-1"))
        if len(out) > 400:
            break
    return "".join(out)


SPELLED_DATE = re.compile(r"(?:(\d{1,2})\s*de\s*([a-z]+)|([a-z]+)\s*(\d{1,2}))\s*(?:de|del|,)?\s*(\d{4})", re.I)


def spelled_dates(text):
    """Every date written as '17 de noviembre de 2026' or 'noviembre 17 de 2026', in order."""
    out = []
    for m in SPELLED_DATE.finditer(text):
        day, month = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        if month.lower() in FULL_MONTHS and 1 <= int(day) <= 31:
            try:
                out.append((m.start(), date(int(m.group(5)), FULL_MONTHS[month.lower()], int(day))))
            except ValueError:
                continue
    return out


def release_date(pdf):
    """The publication date printed on a DANE bulletin or press release cover, or None.

    Covers write it after the city ('Bogotá D.C. 17 de noviembre de 2026', 'Bogotá, octubre 2
    de 2014'); a few older ones print it alone under the title. The first spelled-out date
    after 'Bogotá' is taken, else the first one on the cover.
    """
    text = re.sub(r"\s+", " ", pdf_text(pdf))[:1500]
    found = spelled_dates(text)
    city = text.lower().find("bogot")
    after = [day for pos, day in found if city >= 0 and pos > city]
    return after[0] if after else (found[0][1] if found else None)


def workbook_date(workbook):
    """The date some workbooks print in a 'Fecha: noviembre 4 de 2014' footnote, or None."""
    for sheet in workbook.values():
        for value in sheet.values():
            if isinstance(value, str) and re.match(r"\s*fecha(?: de publicaci[oó]n)?\s*:", value, re.I):
                found = spelled_dates(value)
                if found:
                    return found[0][1]
    return None


MAX_DELAY_DAYS = 183


def plausible(day, month):
    """A publication date after the reference month ends and at most six months later.

    Rules out a cover's typo, such as a year one too low.
    """
    year, m = map(int, month.split("-"))
    end = date(year + (m == 12), m % 12 + 1, 1)                 # first day after the month
    return end <= day <= date.fromordinal(end.toordinal() + MAX_DELAY_DAYS)


PRINTED_GROWTH = re.compile(
    r"desestacionalizad\w*[^%]{0,160}?(crecimiento|aumento|incremento|ca[ií]da|disminuci[oó]n|decrecimiento)"
    r"\s*de\s*(\d+(?:,\d+)?)\s*%", re.I)


def printed_growth(pdf):
    """The seasonally adjusted annual growth a bulletin or press release states in words, in percent.

    Used only for a release with no workbook. The value keeps the printed precision
    (one decimal), and a fall ('caída', 'disminución') is negative. Returns None if not found.
    """
    return growth_in_text(pdf_text(pdf))


def growth_in_text(text):
    """The first 'desestacionalizada ... crecimiento de X,X %' in `text`, signed; None if absent."""
    m = PRINTED_GROWTH.search(re.sub(r"\s+", " ", text))
    if not m:
        return None
    value = float(m.group(2).replace(",", "."))
    return -value if m.group(1).lower().startswith(("ca", "dis", "decre")) else value


# ---------------------------------------------------------------- policy rate

def write_policy_file(data, path):
    """Commit the BIS CSV compressed, with no name and a fixed timestamp so the bytes are reproducible."""
    with open(path, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as out:
        out.write(data)


def policy_file(manifest, root=ROOT):
    """The pinned BIS CSV from the committed copy, refused if its digest differs from the manifest.

    The query URL has no end date, so a new download would add days and change the digest;
    replay therefore reads the copy committed beside the extract, never the download cache.
    """
    with gzip.open(root / manifest["policy_rate"]["file"], "rb") as f:
        data = f.read()
    if sha(data) != manifest["policy_rate"]["sha256"]:
        raise ValueError("The committed BIS policy-rate file differs from the manifest")
    return data


def policy_rates(text):
    """Daily policy rate in force, percent per year, from the BIS CSV: {YYYY-MM-DD: rate}."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row["OBS_VALUE"] not in ("", "NaN"):
            out[row["TIME_PERIOD"]] = float(row["OBS_VALUE"])
    return dict(sorted(out.items()))


def rate_changes(daily):
    """The days on which the rate in force changed, with the new rate."""
    changes, last = [], None
    for day, rate in daily.items():
        if rate != last:
            changes.append([day, rate])
            last = rate
    return changes


# ---------------------------------------------------------------- build

def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(manifest=None, cache=CACHE):
    """Return (manifest, extract). With a manifest, verify every pinned file instead of listing anew."""
    retrieved = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if manifest is None:
        pages = [download(url).decode("utf-8", "replace") for url in ISE_PAGES.values()]
        releases = inventory(pages)
        bis_url = BIS.format(start=POLICY_START)
        bis = download(bis_url)
        policy_path = POLICY_FILE.format(day=retrieved[:10])
        write_policy_file(bis, ROOT / policy_path)
        manifest = {"retrieved_utc": retrieved, "pages": ISE_PAGES,
                    "policy_rate": {"url": bis_url, "sha256": sha(bis), "file": policy_path}, "releases": {}}
        pinned = False
    else:
        releases = {m: {k: [f["url"] for f in e.get(k, [])] for k in ("anexo", "boletin", "comunicado")}
                    for m, e in manifest["releases"].items()}
        bis = policy_file(manifest)
        pinned = True
    daily = policy_rates(bis.decode("utf-8"))
    extract = {"policy_rate": {"source": "BIS WS_CBPOL D.CO (Banco de la República)",
                               "unit": "percent per year", "first_day": next(iter(daily)),
                               "last_day": next(reversed(daily)), "changes": rate_changes(daily)},
               "ise": []}
    problems, latest_series = [], None
    for month, entry in releases.items():
        record = {"reference_month": month}
        files = {}
        for k in ("anexo", "boletin", "comunicado"):
            files[k] = []
            for url in entry[k]:
                data = cached(url, cache)
                digest = sha(data)
                if pinned:
                    expected = next(f["sha256"] for f in manifest["releases"][month][k] if f["url"] == url)
                    if digest != expected:
                        raise ValueError(f"{url} changed: {digest}")
                files[k].append({"url": url, "sha256": digest, "bytes": len(data)})
        if not pinned:
            manifest["releases"][month] = files
        series = None
        for f in files["anexo"]:
            try:
                workbook = read_workbook(cached(f["url"], cache))
                series, sheet, mismatches = adjusted_total(workbook)
            except ValueError:
                continue
            record["workbook"], record["sheet"] = f["url"].rsplit("/", 1)[1], sheet
            for note in sorted(set(mismatches)):
                problems.append({"reference_month": month, "problem": f"{record['workbook']}: {note}"})
            footnote = workbook_date(workbook)
            if footnote:
                record["workbook_date"] = footnote.isoformat()
            break
        if series is None:
            # No workbook: take the growth the bulletin or press release prints, at its one decimal.
            printed = next(((value, f["url"].rsplit("/", 1)[1])
                            for k in ("boletin", "comunicado") for f in files[k]
                            for value in [printed_growth(cached(f["url"], cache))] if value is not None), None)
            if printed is None:
                problems.append({"reference_month": month, "problem": "no adjusted total index in any workbook"})
                continue
            record["annual_growth_pct"], record["growth_from"] = printed
            record["growth_precision"] = "one decimal, as printed"
            problems.append({"reference_month": month,
                             "problem": f"no workbook; growth as printed in {record['growth_from']}"})
        else:
            latest = max(series)
            record["latest_month_in_workbook"] = latest
            if latest != month:
                problems.append({"reference_month": month, "problem": f"workbook ends at {latest}"})
            record["annual_growth_pct"] = annual_growth(series, month)
            latest_series = series
            record["index_last_13_months"] = {m: series[m] for m in sorted(series)[-13:]}
        candidates = []
        for k in ("boletin", "comunicado"):
            for f in files[k]:
                day = release_date(cached(f["url"], cache))
                if day:
                    candidates.append((day, f["url"].rsplit("/", 1)[1]))
        if record.get("workbook_date"):
            candidates.append((date.fromisoformat(record["workbook_date"]), record["workbook"]))
        record["date_sources"] = {name: day.isoformat() for day, name in candidates}
        valid = [(day, name) for day, name in candidates if plausible(day, month)]
        if valid:
            record["release_date"], record["release_date_from"] = valid[0][0].isoformat(), valid[0][1]
        else:
            problems.append({"reference_month": month, "problem": "no plausible publication date"})
        if len({day for day, _ in valid}) > 1:
            problems.append({"reference_month": month, "problem": "sources give different dates"})
        for day, name in candidates:
            if not plausible(day, month):
                problems.append({"reference_month": month, "problem": f"{name} prints {day}, ignored"})
        extract["ise"].append(record)
    # The newest release's growth for every month: how far revisions moved each first print.
    extract["ise_latest_vintage"] = {
        "reference_month": extract["ise"][-1]["reference_month"],
        "annual_growth_pct": {m: annual_growth(latest_series, m) for m in sorted(latest_series)
                              if m >= FIRST_REFERENCE and annual_growth(latest_series, m) is not None}}
    if problems:
        extract["problems"] = problems
    return manifest, extract


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("extract", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text()) if args.manifest.exists() else None
    manifest, extract = build(manifest)
    args.manifest.write_text(json.dumps(manifest, indent=1) + "\n")
    with gzip.open(args.extract, "wt", encoding="utf-8") as out:
        json.dump(extract, out, indent=1)
    print(json.dumps({"releases": len(extract["ise"]), "problems": extract.get("problems", [])}, indent=1))


if __name__ == "__main__":
    main()
