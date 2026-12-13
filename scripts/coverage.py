"""Reproduce SFC commercial lending coverage using exact calendar-month joins."""

import argparse
import gzip
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile
from collections import defaultdict
from datetime import date, datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

ENDPOINT = "https://www.datos.gov.co/resource/rvii-eis8.json"
SEGMENTS = {"19": "corporativo", "20": "empresarial", "21": "pymes"}
# Reporting window as month indices (year * 12 + month - 1), inclusive. FIRST_MONTH starts
# every analysis. LAST_MONTH is only the default end of a new extraction: the analyses read
# their window's end from the snapshot they are given (`last_month`), so a newer snapshot
# extends the window and the committed one keeps ending in September 2026.
FIRST_MONTH = 2015 * 12      # January 2015
LAST_MONTH = 2026 * 12 + 8   # September 2026, the end of the 2026-12-03 snapshot


def _month_start(index):
    year, month = divmod(index, 12)
    return f"{year}-{month + 1:02}-01T00:00:00"


def where(last_month=LAST_MONTH):
    """The extraction filter for the window January 2015 to `last_month`, inclusive."""
    return (f"fecha_corte >= '{_month_start(FIRST_MONTH)}' and fecha_corte < '{_month_start(last_month + 1)}' "
            "and tipo_entidad=1 and unicap in(19,20,21)")


WHERE = where()                # the 2026-12-03 snapshot's filter, as recorded in its manifest


# A newest month that keeps less of the previous month's gross than history allows is refused
# until someone explains it here, as "YYYY-MM": "reason with its source".
EXPLAINED_DROPS = {}


class IncompleteRelease(ValueError):
    """The newest month looks partially published."""


def release_check(rows):
    """The newest month, and for each segment the share of the previous month's gross whose
    bank still reports in it, beside the lowest share any earlier month of the snapshot kept.

    A partially loaded release drops banks, so it keeps far less than any complete month has.
    Exits are real (Multibank stopped in January 2020), so the bar is the snapshot's own worst
    month, not 100%.
    """
    gross = defaultdict(dict)
    for r in rows:
        if str(r["renglon"]) != "5":
            continue
        day = date.fromisoformat(r["fecha_corte"][:10])
        g = amount(r, GROSS)
        gross[day.year * 12 + day.month - 1][str(r["codigo_entidad"]), str(r["unicap"])] = (
            g if g is not None and g > 0 else Decimal(0))
    if not gross:
        raise ValueError("The snapshot has no reporting rows")
    newest = max(gross)

    def kept(month, segment):
        if month - 1 not in gross:
            return None
        before = {k: v for k, v in gross[month - 1].items() if k[1] == segment}
        total = sum(before.values())
        # A bank counts as reporting only with a usable (positive) gross balance this month.
        return sum(v for k, v in before.items() if gross[month].get(k, 0) > 0) / total if total else None

    report = {}
    for code, name in SEGMENTS.items():
        history = [k for k in (kept(m, code) for m in gross if m != newest) if k is not None]
        report[name] = {"kept": kept(newest, code), "historical_min": min(history) if history else None}
    return newest, report


def shortfalls(report):
    """The segments whose newest month keeps less than the snapshot's worst earlier month."""
    return {name: r for name, r in report.items()
            if r["kept"] is not None and r["historical_min"] is not None and r["kept"] < r["historical_min"]}


def month_label(index):
    year, month = divmod(index, 12)
    return f"{year}-{month + 1:02}"


def last_month(rows):
    """The newest month-end among a snapshot's reporting rows (line 5), as a month index.

    This is the end of the window every scored analysis uses: the last decision date follows it.
    It raises IncompleteRelease if, in any segment, the newest month keeps less of the previous
    month's gross than the snapshot's worst earlier month, unless EXPLAINED_DROPS records why.
    """
    newest, report = release_check(rows)
    short = shortfalls(report)
    label = month_label(newest)
    if short and label not in EXPLAINED_DROPS:
        detail = "; ".join(f"{name} keeps {float(r['kept']):.4%} of the previous month's gross, "
                           f"history's lowest is {float(r['historical_min']):.4%}" for name, r in short.items())
        raise IncompleteRelease(f"{label} looks partially published: {detail}. Wait for the full release, "
                                f"or record the reason in coverage.EXPLAINED_DROPS.")
    return newest


def parse_month(text):
    """'2026-10' as a month index."""
    year, month = (int(x) for x in text.split("-"))
    if not 1 <= month <= 12:
        raise ValueError(f"Not a month: {text}")
    return year * 12 + month - 1
GROSS = "_1_saldo_de_la_cartera_a"
CURRENT = "_2_vigente"
BUCKETS = ("_5_vencida_1_3_meses", "_8_vencida_3_6_meses",
           "_12_vencida_6_12_meses", "_14_vencida_12_meses")
ORDER = "fecha_corte,codigo_entidad,unicap,renglon,:id"
METADATA = "https://www.datos.gov.co/api/views/rvii-eis8"


def read_json(url):
    with urlopen(url, timeout=60) as response:
        return json.load(response, parse_float=str)


def revision():
    return read_json(METADATA)["rowsUpdatedAt"]


def fetch_rows(last=LAST_MONTH):
    initial_revision = revision()
    offset = 0
    while True:
        query = urlencode({"$where": where(last), "$order": ORDER, "$limit": 1000, "$offset": offset})
        page = read_json(f"{ENDPOINT}?{query}")
        if not isinstance(page, list):
            raise ValueError("Unexpected SFC response. Expected a list of reporting rows.")
        if not page:
            break
        yield from page
        offset += len(page)
    if revision() != initial_revision:
        raise ValueError("SFC revision changed during paging. Retry the extraction.")


def amount(row, field):
    try:
        value = Decimal(str(row.get(field)))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def summarize(rows):
    histories = defaultdict(set)
    seen = set()
    excluded, other_lines, missing_buckets = 0, 0, 0
    newest = None
    differences = []
    for row in rows:
        if str(row["renglon"]) != "5":
            other_lines += 1
            continue
        period = date.fromisoformat(row["fecha_corte"][:10])
        month = period.year * 12 + period.month - 1
        bank, segment = str(row["codigo_entidad"]), str(row["unicap"])
        if segment not in SEGMENTS:
            raise ValueError(f"Unknown segment {segment}")
        key = (bank, segment, month)
        if key in seen:
            raise ValueError(f"Duplicate bank–segment–month: {key}")
        seen.add(key)
        newest = month if newest is None else max(newest, month)      # last_month(rows), in one pass
        gross, current = amount(row, GROSS), amount(row, CURRENT)
        if gross is None or current is None or gross <= 0 or not 0 <= current <= gross:
            excluded += 1
            continue
        histories[bank, segment].add(month)
        buckets = [amount(row, field) for field in BUCKETS]
        if any(b is None or b < 0 for b in buckets):
            missing_buckets += 1
            continue
        gap = gross - current - sum(buckets)
        if gap:
            differences.append((abs(gap) / gross * 10000, bank, segment, period.isoformat(), gap))

    expected_months = set(range(FIRST_MONTH, newest + 1)) if newest is not None else set()
    segments = {}
    complete_codes = []
    for code, name in SEGMENTS.items():
        selected = {bank: months for (bank, segment), months in histories.items() if segment == code}
        complete = {bank for bank, months in selected.items() if expected_months <= months}
        complete_codes.append(complete)
        segments[name] = {
            "bank_months": sum(map(len, selected.values())),
            "bank_codes": len(selected),
            "complete_codes": len(complete),
        }

    pairs = 0
    lagged = 0
    for months in histories.values():
        for month in months:
            if month + 3 in months:
                pairs += 1
                if all(month - lag in months for lag in range(1, 13)):
                    lagged += 1
    worst = max(differences) if differences else None
    return {
        "reported_line_5_keys": len(seen),
        "other_reporting_lines": other_lines,
        "excluded_invalid_balances": excluded,
        "unusable_bucket_rows": missing_buckets,
        "bucket_exact_matches": len(seen) - excluded - missing_buckets - len(differences),
        "bucket_mismatches": len(differences),
        "mismatches_at_most_one_peso": sum(abs(d[-1]) <= 1 for d in differences),
        "bank_7_mismatches": sum(d[1] == "7" for d in differences),
        "worst_gap": dict(zip(("absolute_bp_of_gross", "bank", "segment", "date", "signed_COP"),
                              map(str, worst))) if worst else None,
        "segments": segments,
        "unique_keys": sum(map(len, histories.values())),
        "bank_codes": len({bank for bank, segment in histories}),
        "complete_codes_all_segments": len(set.intersection(*complete_codes)),
        "three_month_pairs": pairs,
        "pairs_with_twelve_prior_months": lagged,
    }


def save_snapshot(rows, directory, last=LAST_MONTH):
    data = (json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    digest = hashlib.sha256(data).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"{digest}.json"
    with NamedTemporaryFile(dir=directory, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(dest)
    return {"sha256": digest, "file": dest.name, "rows": len(rows), "endpoint": ENDPOINT,
            "where": where(last), "order": ORDER, "retrieved_at": datetime.now(timezone.utc).isoformat()}


def load_snapshot(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as stream:
            data = stream.read()
        filename = path.with_suffix("")
    else:
        data = path.read_bytes()
        filename = path
    if hashlib.sha256(data).hexdigest() != filename.stem:
        raise ValueError("Snapshot checksum differs from its content-addressed filename")
    return json.loads(data, parse_float=str)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--save", type=Path, metavar="DIRECTORY", help="Save the exact audited data and print its manifest")
    modes.add_argument("--replay", type=Path, metavar="FILE", help="Audit a saved snapshot offline")
    parser.add_argument("--through", type=parse_month, default=LAST_MONTH, metavar="YYYY-MM",
                        help="Last month to extract (default 2026-09, the committed snapshot's window)")
    args = parser.parse_args()
    if args.replay:
        rows = load_snapshot(args.replay)
    else:
        rows = list(fetch_rows(args.through))
    report = summarize(rows)
    newest, kept = release_check(rows)
    # Saving is allowed, so a partial release can be kept as evidence; scoring it is not.
    report["newest_month"] = {"month": month_label(newest),
                              "complete": not shortfalls(kept) or month_label(newest) in EXPLAINED_DROPS, **{
        name: {k: None if v is None else round(float(v), 6) for k, v in r.items()} for name, r in kept.items()}}
    if args.save:
        report["snapshot"] = save_snapshot(rows, args.save, args.through)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
