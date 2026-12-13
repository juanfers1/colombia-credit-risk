"""Build the dated bank–segment–month modeling table from a frozen SFC snapshot.

Each row is one reported observation of one bank and one commercial segment at a
month-end. It keeps the source balances, both overdue numerators, validity flags
and the three-calendar-month label, with the dates on which the row and its
label are assumed to have become public. See docs/data.md for the definitions
and the publication-lag evidence.
"""

import argparse
import csv
import hashlib
import io
import json
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

if __package__:
    from .coverage import (BUCKETS, CURRENT, FIRST_MONTH, GROSS, SEGMENTS,
                           amount, load_snapshot)
else:
    from coverage import (BUCKETS, CURRENT, FIRST_MONTH, GROSS, SEGMENTS,
                          amount, load_snapshot)

CLIENTS = "_16_n_mero_de_clientes_mora"
THREE_MONTHS_PLUS = BUCKETS[1:]  # 3–6, 6–12 and over 12 months
HORIZON = 3
DEFAULT_LAG = 3
RATIO = Decimal("1e-12")
BASIS_POINTS = Decimal("1e-6")

COLUMNS = (
    "bank_code", "bank_name", "segment_code", "segment", "month_end",
    "months_since_previous_report", "balanced_panel",
    "gross_cop", "current_cop", "clients_over_30_days", "valid_balance",
    "residual_overdue_cop", "bucket_overdue_cop", "overdue_3m_plus_cop",
    "bucket_gap_cop", "bucket_gap_bp", "bucket_gap_over_1_cop",
    "ratio_residual", "ratio_buckets", "ratio_3m_plus", "available_on",
    "target_month_end", "target_status", "target_ratio_residual",
    "target_ratio_3m_plus", "target_bucket_gap_over_1_cop", "target_available_on",
)


def month_index(day):
    return day.year * 12 + day.month - 1


def month_end(index):
    year, month = divmod(index, 12)
    return date(year, month + 1, monthrange(year, month + 1)[1])


def available_on(index, lag):
    """Assumed public date of month `index`: the last day of month index + lag."""
    return month_end(index + lag)


def _ratio(numerator, denominator):
    return None if numerator is None else (numerator / denominator).quantize(RATIO)


def _measure(row):
    gross, current = amount(row, GROSS), amount(row, CURRENT)
    valid = gross is not None and current is not None and gross > 0 and 0 <= current <= gross
    result = {"gross": gross, "current": current, "valid": valid, "residual": None,
              "buckets": None, "plus3": None, "gap": None, "gap_bp": None, "gap_flag": None}
    if not valid:
        return result
    buckets = [amount(row, field) for field in BUCKETS]
    result["residual"] = gross - current
    if all(b is not None and b >= 0 for b in buckets):
        result["buckets"] = sum(buckets)
        result["plus3"] = sum(buckets[1:])
        result["gap"] = result["residual"] - result["buckets"]
        gap_bp = (result["gap"] / gross * 10000).quantize(BASIS_POINTS)
        # A tiny negative gap rounds to -0.000000; print it as 0.000000.
        result["gap_bp"] = gap_bp.copy_abs() if gap_bp.is_zero() else gap_bp
        result["gap_flag"] = abs(result["gap"]) > 1
    return result


def build(rows, lag=DEFAULT_LAG, horizon=HORIZON):
    """Return the sorted table rows and a summary. Rows outside line 5 are counted and skipped.

    `horizon` is the label distance in report months: the target of month t is month t + horizon.
    """
    observations = {}
    other_lines = 0
    for row in rows:
        if str(row["renglon"]) != "5":
            other_lines += 1
            continue
        day = date.fromisoformat(row["fecha_corte"][:10])
        if day != month_end(month_index(day)):
            raise ValueError(f"Reporting date is not a month-end: {row['fecha_corte']}")
        bank, segment = str(row["codigo_entidad"]), str(row["unicap"])
        if segment not in SEGMENTS:
            raise ValueError(f"Unknown segment {segment}")
        key = (bank, segment, month_index(day))
        if key in observations:
            raise ValueError(f"Duplicate bank–segment–month: {key}")
        observations[key] = (row, _measure(row))

    valid_months = defaultdict(set)
    for (bank, segment, month), (_, m) in observations.items():
        if m["valid"]:
            valid_months[bank, segment].add(month)
    last = max(month for _, _, month in observations) if observations else FIRST_MONTH - 1
    expected = set(range(FIRST_MONTH, last + 1))         # the snapshot's own window
    balanced = {bank for bank, _ in valid_months
                if all(expected <= valid_months.get((bank, s), set()) for s in SEGMENTS)}

    table = []
    previous = {}
    for key in sorted(observations, key=lambda k: (int(k[0]), k[1], k[2])):
        bank, segment, month = key
        row, m = observations[key]
        target_key = (bank, segment, month + horizon)
        if target_key in observations:
            target = observations[target_key][1]
            status = "observed" if target["valid"] else "invalid_balance"
        else:
            target = None
            status = "beyond_snapshot" if month + horizon > last else "not_reported"
        observed = status == "observed"
        gap = previous.get((bank, segment))
        previous[bank, segment] = month
        table.append({
            "bank_code": bank,
            "bank_name": row["nombreentidad"],
            "segment_code": segment,
            "segment": SEGMENTS[segment],
            "month_end": month_end(month),
            "months_since_previous_report": None if gap is None else month - gap,
            "balanced_panel": bank in balanced,
            "gross_cop": m["gross"],
            "current_cop": m["current"],
            "clients_over_30_days": amount(row, CLIENTS),
            "valid_balance": m["valid"],
            "residual_overdue_cop": m["residual"],
            "bucket_overdue_cop": m["buckets"],
            "overdue_3m_plus_cop": m["plus3"],
            "bucket_gap_cop": m["gap"],
            "bucket_gap_bp": m["gap_bp"],
            "bucket_gap_over_1_cop": m["gap_flag"],
            "ratio_residual": _ratio(m["residual"], m["gross"]) if m["valid"] else None,
            "ratio_buckets": _ratio(m["buckets"], m["gross"]) if m["valid"] else None,
            "ratio_3m_plus": _ratio(m["plus3"], m["gross"]) if m["valid"] else None,
            "available_on": available_on(month, lag),
            "target_month_end": month_end(month + horizon),
            "target_status": status,
            "target_ratio_residual": _ratio(target["residual"], target["gross"]) if observed else None,
            "target_ratio_3m_plus": _ratio(target["plus3"], target["gross"]) if observed else None,
            "target_bucket_gap_over_1_cop": target["gap_flag"] if observed else None,
            "target_available_on": available_on(month + horizon, lag),
        })
    return table, summarize(table, other_lines, lag, horizon)


def usable_for_training(record, as_of):
    """A labelled pair may train a model at `as_of` only once its label was public."""
    return (record["valid_balance"] and record["target_status"] == "observed"
            and record["target_available_on"] <= as_of)


def summarize(table, other_lines, lag, horizon=HORIZON):
    def panel(records):
        return {
            "rows": len(records),
            "bank_codes": len({r["bank_code"] for r in records}),
            "valid_rows": sum(r["valid_balance"] for r in records),
            "target_status": dict(sorted(Counter(r["target_status"] for r in records).items())),
            "labelled_pairs": sum(r["valid_balance"] and r["target_status"] == "observed" for r in records),
            "rows_after_reporting_gap": sum((r["months_since_previous_report"] or 1) > 1 for r in records),
            "bucket_gaps_over_1_cop": sum(bool(r["bucket_gap_over_1_cop"]) for r in records),
        }

    origins = [date(2019, 12, 31), date(2022, 12, 31), date(2025, 12, 31)]
    sensitivity = {}
    for months in (2, 3, 4):
        counts = {}
        for origin in origins:
            counts[origin.isoformat()] = sum(
                r["valid_balance"] and r["target_status"] == "observed"
                and available_on(month_index(r["target_month_end"]), months) <= origin
                for r in table)
        sensitivity[f"lag_{months}_months"] = counts
    return {
        "publication_lag_months": lag,
        "horizon_months": horizon,
        "other_reporting_lines": other_lines,
        "full_panel": panel(table),
        "balanced_panel": panel([r for r in table if r["balanced_panel"]]),
        "labelled_pairs_usable_at_origin": sensitivity,
    }


def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def to_csv(table):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for record in table:
        writer.writerow([_text(record[c]) for c in COLUMNS])
    return buffer.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--lag-months", type=int, default=DEFAULT_LAG,
                        help="Assumed months after a month-end until its data are public")
    parser.add_argument("--horizon-months", type=int, default=HORIZON,
                        help="Label distance in report months (3 or 6 in this project)")
    parser.add_argument("--out", type=Path, default=Path("data/processed"))
    args = parser.parse_args()
    table, summary = build(load_snapshot(args.snapshot), args.lag_months, args.horizon_months)
    data = to_csv(table)
    digest = hashlib.sha256(data).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    name = f"lag{args.lag_months}" if args.horizon_months == HORIZON else f"lag{args.lag_months}-h{args.horizon_months}"
    path = args.out / f"modeling-table-{name}-{digest[:12]}.csv"
    path.write_bytes(data)
    summary["table"] = {"file": path.name, "sha256": digest, "columns": list(COLUMNS),
                        "snapshot_sha256": Path(args.snapshot.name.removesuffix(".gz")).stem}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
