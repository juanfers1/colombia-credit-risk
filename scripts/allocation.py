"""Do forecast-driven allocations earn more or breach the arrears cap less than carry-forward?

At each calibrated decision (docs/calibration-2026-12-05.json) the allocation of
lesson 7 is solved with segment arrears forecast by each model, using the same
margins and caps. Each plan is scored on the arrears realized three months after
the decision, and on a frozen-denominator sensitivity. See docs/learning/08-allocations.md.
"""

import argparse
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

if __package__:
    from . import calibration as cal
    from .coverage import CURRENT, GROSS, load_snapshot
    from .modeling_table import month_end
    from .realtime import MODELS, forecasts
    from .ridge import SEGMENT_CODES
else:
    import calibration as cal
    from coverage import CURRENT, GROSS, load_snapshot
    from modeling_table import month_end
    from realtime import MODELS, forecasts
    from ridge import SEGMENT_CODES

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "docs/calibration-2026-12-05.json"
TARGET, LAG, AHEAD = "forecast_3m", 3, 3           # arrears at d + 3, three-month release lag
PLAN = "by_size/average_cuif/performing"           # primary calibrated margins
NEWEY_WEST_LAG = LAG + AHEAD - 1                    # consecutive decisions share 5 of 6 months
BANK = "7"                                          # Bancolombia, the per-bank example
DIGITS = 6
TOLERANCE = Decimal("1e-9")                         # pp; a plan exactly at its cap is not a breach


def balances(rows):
    """{(month, bank, segment code): (gross, overdue)} from the Formato 453 snapshot, renglon 5."""
    out = {}
    for r in rows:
        if str(r["renglon"]) == "5":
            g, c = Decimal(str(r[GROSS])), Decimal(str(r[CURRENT]))
            out[cal.index(r["fecha_corte"]), str(r["codigo_entidad"]), str(r["unicap"])] = (g, g - c)
    return out


def segment_view(predictions, origins, book, target, bank=None):
    """Per segment: forecast (origin-weighted mean of bank forecasts), realized ratio with realized
    growth, and realized overdue over origin gross (frozen denominator), on the scored pairs."""
    sums = defaultdict(lambda: defaultdict(Decimal))
    for (code, segment), p in origins.items():
        if bank is not None and code != bank:
            continue
        s = SEGMENT_CODES[segment]
        g0 = Decimal(str(p["weight_gross_cop"]))
        g1, a1 = book[target, code, s]
        cell = sums[s]
        cell["g0"] += g0
        cell["g1"] += g1
        cell["a1"] += a1
        for model, by_key in predictions.items():
            cell[model] += g0 * Decimal(str(by_key[code, segment]))
    out = {}
    for s, c in sums.items():
        out[s] = {"forecast": {m: c[m] / c["g0"] for m in predictions},
                  "realized": 100 * c["a1"] / c["g1"], "frozen": 100 * c["a1"] / c["g0"]}
    return out


def score_plan(plan, view, margins, cap):
    if plan is None:
        return {"feasible": False}
    x = plan["shares"]
    realized = sum(x[s] * view[s]["realized"] for s in x)
    frozen = sum(x[s] * view[s]["frozen"] for s in x)
    return {"feasible": True, "shares": x, "margin_pp": sum(x[s] * margins[s] for s in x),
            "cap_binds": plan["cap_binds"], "realized_arrears_pct": realized,
            "breach": realized > cap + TOLERANCE,
            "breach_pp": max(realized - cap, Decimal(0)) if realized > cap + TOLERANCE else Decimal(0),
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


def bank_margins(snapshot, d, bank, config=PLAN):
    """Lesson 7's margins for one bank: its own lending rates, funding cost and expected loss."""
    mapping, funding, loss = config.split("/")
    rows = [r for r in snapshot["lending_rates"]["rows"] if str(r["codigo_entidad"]) == bank]
    rates = cal.lending_rates(rows, mapping)
    banks = cal.cuif_series(cal.cuif_values(snapshot["cuif"]["rows"], cal.ACCOUNTS))
    t = d - cal.LAGS["cuif"]
    if funding != "average_cuif" or loss != "performing":
        raise ValueError("Per-bank margins use average funding and the performing loss")
    f = cal.funding_rate(banks, t, bank=bank)
    el = cal.expected_loss_rate(banks, t, bank=bank)
    window = cal.window(d, cal.LAGS["lending_rates"])
    lending = {s: cal.window_rate({k[0]: v for k, v in rates.items() if k[1] == s}, window) for s in cal.SEGMENTS}
    if f is None or el is None or any(v is None for v in lending.values()):
        return None
    return {s: cal.quarterly(lending[s]) - cal.quarterly(f) - el / 4 for s in cal.SEGMENTS}


def evaluate(rows, calibration, snapshot=None, bank=BANK):
    book = balances(rows)
    last = max(m for m, _, _ in book)
    decisions = {cal.index(x["decision"]): x for x in calibration["decisions"]
                 if cal.index(x["decision"]) + AHEAD <= last}
    dates = sorted(decisions)
    predicted, origins = forecasts(rows, TARGET, LAG, dates)
    models = (*MODELS, "perfect_foresight")
    results, banks = [], []
    for d in dates:
        x = decisions[d]
        plan = x["plans"][PLAN]
        margins = {s: Decimal(str(v)) for s, v in plan["margin_pp"].items()}
        caps = {q: Decimal(str(v)) for q, v in x["cap_candidates_pct"].items()}
        views = {"system": (segment_view({m: predicted[m][d] for m in MODELS}, origins[d], book, d + AHEAD),
                            margins)}
        if snapshot is not None:
            own = bank_margins(snapshot, d, bank)
            if own is not None:
                views["bank_" + bank] = (segment_view({m: predicted[m][d] for m in MODELS}, origins[d], book,
                                                      d + AHEAD, bank), own)
        for scope, (view, m) in views.items():
            for model in models:
                forecast = {s: (v["realized"] if model == "perfect_foresight" else v["forecast"][model])
                            for s, v in view.items()}
                for q, cap in caps.items():
                    row = {"scope": scope, "decision": month_end(d).isoformat(), "model": model, "cap_quantile": q,
                           "cap_pct": cap, "forecast_pct": forecast,
                           **score_plan(cal.solve(m, forecast, cap), view, m, cap)}
                    (results if scope == "system" else banks).append(row)
    return {"target": TARGET, "lag_months": LAG, "plan": PLAN, "newey_west_lag": NEWEY_WEST_LAG,
            "bank": bank, "decisions": len(dates),
            "first_decision": month_end(dates[0]).isoformat(), "last_decision": month_end(dates[-1]).isoformat(),
            "summary": summarize(results), "paired": paired(results),
            "bank_summary": summarize(banks), "bank_paired": paired(banks),
            "plans": cal.rounded(results), "bank_plans": cal.rounded(banks)}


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


def paired(results):
    """Model minus carry-forward, date by date, on dates where both plans are feasible."""
    index = {(r["model"], r["cap_quantile"], r["decision"]): r for r in results}
    out = []
    for model in sorted({r["model"] for r in results} - {"carry_forward"}):
        for q in sorted({r["cap_quantile"] for r in results}):
            pairs = [(index[model, q, d], index["carry_forward", q, d]) for d in sorted({r["decision"] for r in results})
                     if (model, q, d) in index and index[model, q, d]["feasible"]
                     and index["carry_forward", q, d]["feasible"]]
            if not pairs:
                continue
            row = {"model": model, "cap_quantile": q, "dates": len(pairs)}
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
    args = parser.parse_args()
    report = evaluate(load_snapshot(args.snapshot), json.loads(CALIBRATION.read_text()),
                      cal.load(args.calibration_snapshot))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
