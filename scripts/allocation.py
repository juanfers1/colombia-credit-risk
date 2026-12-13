"""Do forecast-driven allocations earn more or breach the arrears cap less than carry-forward?

At each calibrated decision (docs/calibration-matched-2026-12-07.json; the
all-products report docs/calibration-2026-12-05.json is a sensitivity) the allocation of
lesson 7 is solved with segment arrears forecast by each model, using the same
margins and caps. The plan uses only what was public at the decision: every bank-
segment pair reporting at d - 3 is forecast, whether or not it reports later.
Plans are scored once the arrears three months after the decision are published,
on the pairs that report, and on a frozen-denominator sensitivity. Buffered
carry-forward adds a dated quantile of carry-forward's own past errors to every
segment forecast. See docs/learning/08-allocations.md and 09-buffered-benchmark.md.
"""

import argparse
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

if __package__:
    from . import calibration as cal
    from .baseline import TARGETS, scored_pairs
    from .coverage import CURRENT, FIRST_MONTH, GROSS, last_month, load_snapshot
    from .modeling_table import build, month_end, month_index
    from .realtime import MODELS, forecasts
    from .ridge import SEGMENT_CODES
else:
    import calibration as cal
    from baseline import TARGETS, scored_pairs
    from coverage import CURRENT, FIRST_MONTH, GROSS, last_month, load_snapshot
    from modeling_table import build, month_end, month_index
    from realtime import MODELS, forecasts
    from ridge import SEGMENT_CODES

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "docs/calibration-matched-2026-12-07.json"      # primary: without overdrafts and cards
ALL_PRODUCTS = ROOT / "docs/calibration-2026-12-05.json"             # lessons 7-9 as first published
TARGET, LAG, AHEAD = "forecast_3m", 3, 3           # arrears at d + 3, three-month release lag
HORIZON = LAG + TARGETS[TARGET]                     # origin d - 3 to target d + 3
PLAN = "by_size/average_cuif/performing"           # primary calibrated margins
NEWEY_WEST_LAG = LAG + AHEAD - 1                    # consecutive decisions share 5 of 6 months
BANK = "7"                                          # Bancolombia, the per-bank example
DIGITS = 6
TOLERANCE = Decimal("1e-9")                         # pp; a plan exactly at its cap is not a breach
BUFFER_QUANTILES = ("0.5", "0.75", "0.9")           # fixed in HANDOFF.md before the buffered run
RECENT_DECISIONS = 24                               # the sensitivity's window of usable past errors
BUFFERS = tuple(f"buffer_{window}_q{q}" for window in ("expanding", "recent") for q in BUFFER_QUANTILES)


def balances(rows):
    """{(month, bank, segment code): (gross, overdue)} from the Formato 453 snapshot, renglon 5."""
    out = {}
    for r in rows:
        if str(r["renglon"]) == "5":
            g, c = Decimal(str(r[GROSS])), Decimal(str(r[CURRENT]))
            out[cal.index(r["fecha_corte"]), str(r["codigo_entidad"]), str(r["unicap"])] = (g, g - c)
    return out


def segment_forecasts(predictions, origins, bank=None):
    """{segment code: {model: forecast}}: the origin-gross-weighted mean of the bank forecasts,
    over every pair reporting at the origin. Uses nothing published after the decision."""
    sums = defaultdict(lambda: defaultdict(Decimal))
    for (code, segment), p in origins.items():
        if bank is not None and code != bank:
            continue
        cell = sums[SEGMENT_CODES[segment]]
        g0 = Decimal(str(p["weight_gross_cop"]))
        cell["g0"] += g0
        for model, by_key in predictions.items():
            cell[model] += g0 * Decimal(str(by_key[code, segment]))
    return {s: {m: c[m] / c["g0"] for m in predictions} for s, c in sums.items()}


def segment_outcomes(origins, book, target, bank=None):
    """{segment code: {"realized", "frozen"}} in %, over the origin pairs whose target is observed:
    overdue over gross at the target (realized growth) and over gross at the origin (frozen)."""
    sums = defaultdict(lambda: defaultdict(Decimal))
    for (code, segment), p in origins.items():
        if (bank is not None and code != bank) or p["outcome_pp"] is None:
            continue
        s = SEGMENT_CODES[segment]
        g1, a1 = book[target, code, s]
        cell = sums[s]
        cell["g0"] += Decimal(str(p["weight_gross_cop"]))
        cell["g1"] += g1
        cell["a1"] += a1
    return {s: {"realized": 100 * c["a1"] / c["g1"], "frozen": 100 * c["a1"] / c["g0"]} for s, c in sums.items()}


def carry_errors(rows, book, bank=None):
    """{decision d': {segment: realized - carry-forward forecast at d' + 3}} in pp, for every past
    decision whose origin d' - 3 is in the panel and whose target is observed."""
    table, _ = build(rows, LAG, HORIZON)
    months = {month_index(r["month_end"]) for r in table}
    out = {}
    for d in range(FIRST_MONTH + LAG, max(months) - AHEAD + 1):
        pairs = {(p["bank_code"], p["segment"]): p for p in scored_pairs(table, d, LAG)}
        forecast = segment_forecasts({"carry_forward": {k: p["prediction_pp"] for k, p in pairs.items()}},
                                     pairs, bank)
        outcome = segment_outcomes(pairs, book, d + AHEAD, bank)
        if forecast:
            out[d] = {s: outcome[s]["realized"] - forecast[s]["carry_forward"] for s in sorted(forecast)}
    return out


def buffers(errors, d):
    """The buffer of every rule at decision d, from errors whose outcome was public by d:
    the outcome at d' + 3 is released LAG months later, so d' + AHEAD + LAG <= d."""
    usable = sorted(k for k in errors if k + AHEAD + LAG <= d)
    out = {}
    for window, months in (("expanding", usable), ("recent", usable[-RECENT_DECISIONS:])):
        values = [e for k in months for e in errors[k].values()]
        for q in BUFFER_QUANTILES:
            out[f"buffer_{window}_q{q}"] = cal.quantile(values, q) if values else None
    return out


def bank_margins(banks, snapshot, d, bank, config=PLAN, minus=()):
    """Lesson 7's margins for one bank: its own lending rates, funding cost and expected loss.
    `minus` holds disbursements the product scope leaves out (any bank; filtered here)."""
    mapping, funding, loss = config.split("/")
    if funding != "average_cuif" or loss != "performing":
        raise ValueError("Per-bank margins use average funding and the performing loss")
    rows = [r for r in snapshot["lending_rates"]["rows"] if str(r["codigo_entidad"]) == bank]
    rates = cal.lending_rates(rows, mapping, [r for r in minus if str(r["codigo_entidad"]) == bank])
    t = d - cal.LAGS["cuif"]
    f = cal.funding_rate(banks, t, bank=bank)
    el = cal.expected_loss_rate(banks, t, bank=bank)
    window = cal.window(d, cal.LAGS["lending_rates"])
    lending = {s: cal.window_rate({k[0]: v for k, v in rates.items() if k[1] == s}, window) for s in cal.SEGMENTS}
    if f is None or el is None or any(v is None for v in lending.values()):
        return None
    return {s: cal.quarterly(lending[s]) - cal.quarterly(f) - el / 4 for s in cal.SEGMENTS}


def plan_inputs(rows, calibration, dates, snapshot=None, bank=BANK, excluded=None):
    """Everything each plan uses, by decision and scope: segment forecasts for every model (buffered
    rules included), margins, caps and buffers. Depends only on rows published by each decision."""
    decisions = {cal.index(x["decision"]): x for x in calibration["decisions"]}
    predicted, origins = forecasts(rows, TARGET, LAG, dates, unscored=True)
    book = balances(rows)
    scopes = {"system": None}
    banks, minus = None, ()
    if snapshot is not None:
        scopes["bank_" + bank] = bank
        banks = cal.cuif_series(cal.cuif_values(snapshot["cuif"]["rows"], cal.ACCOUNTS))
        minus = cal.excluded_rows(snapshot, excluded, calibration.get("product_scope", "all_products"))
    errors = {scope: carry_errors(rows, book, code) for scope, code in scopes.items()}
    out = {}
    for d in dates:
        x = decisions[d]
        caps = {q: Decimal(str(v)) for q, v in x["cap_candidates_pct"].items()}
        system_margins = {s: Decimal(str(v)) for s, v in x["plans"][PLAN]["margin_pp"].items()}
        out[d] = {}
        for scope, code in scopes.items():
            margins = system_margins if code is None else bank_margins(banks, snapshot, d, code, minus=minus)
            if margins is None:
                continue
            by_segment = segment_forecasts({m: predicted[m][d] for m in MODELS}, origins[d], code)
            forecast = {m: {s: v[m] for s, v in by_segment.items()} for m in MODELS}
            b = buffers(errors[scope], d)
            for rule, value in b.items():
                if value is not None:
                    forecast[rule] = {s: r + value for s, r in forecast["carry_forward"].items()}
            out[d][scope] = {"margins": margins, "caps": caps, "forecast": forecast, "buffers": b}
    return out, origins


def score_plan(plan, outcome, margins, cap):
    if plan is None:
        return {"feasible": False}
    x = plan["shares"]
    row = {"feasible": True, "shares": x, "margin_pp": sum(x[s] * margins[s] for s in x),
           "cap_binds": plan["cap_binds"]}
    if outcome is None:
        return row
    realized = sum(x[s] * outcome[s]["realized"] for s in x)
    frozen = sum(x[s] * outcome[s]["frozen"] for s in x)
    return {**row, "realized_arrears_pct": realized,
            "breach": realized > cap + TOLERANCE,
            "breach_pp": realized - cap if realized > cap + TOLERANCE else Decimal(0),
            "frozen_arrears_pct": frozen,
            "breach_only_if_frozen": realized <= cap + TOLERANCE < frozen}


def newey_west(diffs, lag=NEWEY_WEST_LAG):
    """Mean of a series and its Newey-West (Bartlett) standard error with `lag` autocovariances."""
    n = len(diffs)
    mean = sum(diffs) / n
    e = [d - mean for d in diffs]
    var = sum(v * v for v in e) / n
    for k in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - k / (lag + 1)) * sum(e[t] * e[t - k] for t in range(k, n)) / n
    return mean, math.sqrt(max(var, 0) / n)


def evaluate(rows, calibration, snapshot=None, bank=BANK, excluded=None):
    """`excluded` is the bridge snapshot's outside_f88_products part, needed for per-bank margins
    when the calibration report leaves products out."""
    book = balances(rows)
    last = max(m for m, _, _ in book)
    if last != last_month(rows):                    # also refuses a partially published newest month
        raise ValueError("The balance book and the snapshot disagree on the newest month")
    dates = sorted(cal.index(x["decision"]) for x in calibration["decisions"])
    inputs, origins = plan_inputs(rows, calibration, dates, snapshot, bank, excluded)
    results, banks, pending, buffer_log = [], [], [], []
    for d in dates:
        scored = d + AHEAD <= last
        for scope, inp in inputs[d].items():
            code = None if scope == "system" else bank
            outcome = segment_outcomes(origins[d], book, d + AHEAD, code) if scored else None
            buffer_log.append({"scope": scope, "decision": month_end(d).isoformat(), **inp["buffers"]})
            plans = dict(inp["forecast"])
            if outcome is not None:                      # the bound: plan with the outcome itself
                plans["perfect_foresight"] = {s: v["realized"] for s, v in outcome.items()}
            for model, forecast in plans.items():
                for q, cap in inp["caps"].items():
                    row = {"scope": scope, "decision": month_end(d).isoformat(), "model": model,
                           "cap_quantile": q, "cap_pct": cap, "forecast_pct": forecast,
                           **score_plan(cal.solve(inp["margins"], forecast, cap), outcome, inp["margins"], cap)}
                    if not scored:
                        pending.append(row)
                    else:
                        (results if scope == "system" else banks).append(row)
    scored_dates = sorted({r["decision"] for r in results})
    scoped = {"product_scope": calibration["product_scope"]} if "product_scope" in calibration else {}
    return {**scoped, "target": TARGET, "lag_months": LAG, "plan": PLAN, "newey_west_lag": NEWEY_WEST_LAG,
            "bank": bank, "buffer_quantiles": list(BUFFER_QUANTILES), "recent_decisions": RECENT_DECISIONS,
            "decisions_planned": len(dates), "decisions": len(scored_dates),
            "first_decision": scored_dates[0], "last_decision": scored_dates[-1],
            "summary": summarize(results), "paired": paired(results),
            "paired_vs_boosting": paired(results, "boosting", BUFFERS),
            "bank_summary": summarize(banks), "bank_paired": paired(banks),
            "bank_paired_vs_boosting": paired(banks, "boosting", BUFFERS),
            "buffers": cal.rounded(buffer_log),
            "plans": cal.rounded(results), "bank_plans": cal.rounded(banks),
            "pending_plans": cal.rounded(pending)}


def summarize(results):
    groups = defaultdict(list)
    for r in results:
        groups[r["model"], r["cap_quantile"]].append(r)
    out = []
    for (model, q), rs in sorted(groups.items()):
        ok = [r for r in rs if r["feasible"]]
        out.append(cal.rounded({
            "model": model, "cap_quantile": q, "dates": len(rs), "infeasible": len(rs) - len(ok),
            "cap_binds": sum(r["cap_binds"] for r in ok), "breaches": sum(r["breach"] for r in ok),
            "breach_rate": Decimal(sum(r["breach"] for r in ok)) / len(ok) if ok else None,
            "mean_breach_pp": sum(r["breach_pp"] for r in ok) / len(ok) if ok else None,
            "mean_margin_pp": sum(r["margin_pp"] for r in ok) / len(ok) if ok else None,
            "breach_only_if_frozen": sum(r["breach_only_if_frozen"] for r in ok),
            "frozen_breaches": sum(r["frozen_arrears_pct"] > r["cap_pct"] + TOLERANCE for r in ok)}))
    return out


def paired(results, base="carry_forward", models=None):
    """Model minus `base`, date by date, on dates where both plans are feasible."""
    index = {(r["model"], r["cap_quantile"], r["decision"]): r for r in results}
    present = {r["model"] for r in results}
    out = []
    for model in sorted((present if models is None else present & set(models)) - {base}):
        for q in sorted({r["cap_quantile"] for r in results}):
            pairs = [(index[model, q, d], index[base, q, d]) for d in sorted({r["decision"] for r in results})
                     if (model, q, d) in index and index[model, q, d]["feasible"]
                     and index[base, q, d]["feasible"]]
            if not pairs:
                continue
            row = {"model": model, "base": base, "cap_quantile": q, "dates": len(pairs)}
            for name, f in (("margin_pp", lambda r: float(r["margin_pp"])),
                            ("breach", lambda r: float(r["breach"])),
                            ("excess_arrears_pp", lambda r: float(r["realized_arrears_pct"] - r["cap_pct"]))):
                mean, se = newey_west([f(a) - f(b) for a, b in pairs])
                row[name] = {"mean_difference": mean, "newey_west_se": se}
            out.append(cal.rounded(row))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path, help="pinned Formato 453 snapshot")
    parser.add_argument("--calibration-snapshot", type=Path,
                        default=ROOT / "data/reference/calibration-17e9e8d16307.json.gz")
    parser.add_argument("--calibration", type=Path, default=CALIBRATION,
                        help=f"calibration report (default the primary; {ALL_PRODUCTS.relative_to(ROOT)} for all products)")
    parser.add_argument("--bridge-snapshot", type=Path, default=cal.BRIDGE_SNAPSHOT,
                        help="pinned bridge snapshot holding the excluded products")
    args = parser.parse_args()
    calibration = json.loads(args.calibration.read_text())
    excluded = None
    if "product_scope" in calibration:
        excluded = cal.load_bridge(args.bridge_snapshot)["outside_f88_products"]
    report = evaluate(load_snapshot(args.snapshot), calibration, cal.load(args.calibration_snapshot), excluded=excluded)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
