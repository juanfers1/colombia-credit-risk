"""Score ridge with the two macroeconomic features against ridge with system features.

Both models are refit at every decision date by the same code on the same pairs: those
of the carry-forward baseline, primary target, lags 2-4, full and balanced panels. The
design was fixed in HANDOFF.md before the first fit. See docs/learning/12-macro-predictors.md.

Usage:
    snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
    python3 scripts/macro_eval.py "$snapshot" > docs/macro-predictors-2026-12-07.json
    python3 scripts/macro_eval.py "$snapshot" --allocation > docs/macro-allocation-2026-12-07.json

With --allocation, lesson 8's system allocation at the 75th-percentile cap is solved with the
new forecast and compared with the recorded boosting and median-buffer plans. The design
runs it only because the forecast met the improvement rule.
"""

import argparse
import json
import math
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

if __package__:
    from . import allocation as alloc
    from . import calibration as cal
    from . import macro, ridge
    from .baseline import LAGS, PANELS, PRIMARY, score
    from .boosting import WINDOW, exposure_mse, paired
    from .components import scored_forecast
    from .coverage import load_snapshot
else:
    import allocation as alloc
    import calibration as cal
    import macro
    import ridge
    from baseline import LAGS, PANELS, PRIMARY, score
    from boosting import WINDOW, exposure_mse, paired
    from components import scored_forecast
    from coverage import load_snapshot

DIGITS = 6
ROOT = Path(__file__).resolve().parents[1]
RECORDED = ROOT / "docs/allocations-matched-2026-12-07.json"
CAP = "0.75"
COMPARATORS = ("boosting", "buffer_expanding_q0.5")      # the median buffer of lesson 9
REPRODUCED = 2e-6                                       # recorded shares are rounded to six decimals
NAMES = (*ridge.FEATURES, *ridge.SYSTEM_FEATURES, *macro.FEATURES)


def overdue_error(model, carry, rows, lag):
    """Lesson 5's split of each error into overdue (numerator) and gross (denominator) parts.

    Direct ridge forecasts the ratio and leaves gross unchanged (factor 1).
    """
    horizon = lag + ridge.TARGETS[PRIMARY]
    table, _ = ridge.build(rows, lag, horizon)
    index = {(r["bank_code"], r["segment_code"], ridge.month_index(r["month_end"])): r for r in table}
    out = {}
    for d, pairs in model.items():
        scored = []
        for p, c in zip(pairs, carry[d]):
            key = (p["bank_code"], ridge.SEGMENT_CODES[p["segment"]])
            future = index[(*key, ridge.month_index(p["origin_month_end"]) + horizon)]
            scored.append(scored_forecast(c, p["prediction_pp"], 1.0, future))
        out[d] = scored
    s = score(out)
    return {k: s[k] for k in ("exposure_mse_from_numerator_pp2", "exposure_mse_from_denominator_pp2",
                              "exposure_mse_from_interaction_pp2")}


def run_config(args):
    rows, lag, panel = args
    extract = macro.load()
    fits = []
    with_macro, carry, penalties, fallbacks, short, _ = ridge.evaluate_config(
        rows, PRIMARY, lag, panel, use_system=True, macro=macro.feature_function(extract), fits=fits)
    system_fits = []
    system, carry_again, system_penalties, *_ = ridge.evaluate_config(rows, PRIMARY, lag, panel, use_system=True,
                                                                      fits=system_fits)
    for d in carry:
        keys = [(p["bank_code"], p["segment"], p["origin_month_end"]) for p in carry[d]]
        if keys != [(p["bank_code"], p["segment"], p["origin_month_end"]) for p in carry_again[d]]:
            raise ValueError(f"Different pairs on {ridge.month_end(d)}")
    # Diagnostic: refit ridge_system on the window dates with the penalties ridge_macro chose there.
    window_dates = list(range(WINDOW[0], WINDOW[1] + 1))
    chosen = {d: p for d, p, _ in fits if d in window_dates}
    forced, *_ = ridge.evaluate_config(rows, PRIMARY, lag, panel, use_system=True, decisions=window_dates,
                                       forced_penalties=chosen)
    return {"ridge_macro": with_macro, "ridge_system": system, "carry_forward": carry}, {
        "fallback_pairs": fallbacks, "dates_with_too_little_history": short,
        "penalties": {"ridge_macro": penalty_counts(penalties), "ridge_system": penalty_counts(system_penalties)},
        "fits": fits, "system_fits": system_fits, "forced": forced}


def penalty_counts(penalties):
    return dict(sorted(Counter("carry_forward" if math.isinf(p) else repr(p) for p in penalties).items()))


def signs(fits):
    """For each macro feature, how many fitted dates gave a coefficient of the expected sign."""
    out = {}
    for name in macro.FEATURES:
        k = 1 + NAMES.index(name)                       # coefficient 0 is the intercept
        used = [beta[k] for _, penalty, beta in fits if not math.isinf(penalty)]
        out[name] = {"expected_sign": macro.EXPECTED_SIGN[name], "fitted_dates": len(used),
                     "dates_with_expected_sign": sum(b * macro.EXPECTED_SIGN[name] > 0 for b in used)}
    return out


def window(models):
    dates = []
    for d in range(WINDOW[0], WINDOW[1] + 1):
        entry = {"decision_date": ridge.month_end(d).isoformat()}
        for name, by_date in models.items():
            pairs = by_date[d]
            total = sum(p["weight_gross_cop"] for p in pairs)
            entry[name] = {"exposure_mse_pp2": round(exposure_mse(pairs), DIGITS),
                           "portfolio_error_pp": round(sum(p["weight_gross_cop"] / total * p["error_pp"]
                                                           for p in pairs), DIGITS) + 0.0}
        entry["macro_minus_system_pp2"] = round(entry["ridge_macro"]["exposure_mse_pp2"]
                                                - entry["ridge_system"]["exposure_mse_pp2"], DIGITS) + 0.0
        dates.append(entry)
    return {"dates": dates, "summed_macro_minus_system_pp2":
            round(sum(e["macro_minus_system_pp2"] for e in dates), DIGITS) + 0.0}


def penalty_diagnostic(models, fits, system_fits, forced):
    """How much of ridge_macro's gain over ridge_system on the window dates ridge_system recovers
    when refit, with its own features, at the penalties ridge_macro chose on those dates."""
    def name(p):
        return "carry_forward" if math.isinf(p) else p
    macro_p = {d: p for d, p, _ in fits}
    system_p = {d: p for d, p, _ in system_fits}
    dates, gain, recovered = [], 0.0, 0.0
    for d in range(WINDOW[0], WINDOW[1] + 1):
        system, macro_mse = exposure_mse(models["ridge_system"][d]), exposure_mse(models["ridge_macro"][d])
        refit = exposure_mse(forced[d])
        gain += system - macro_mse
        recovered += system - refit
        dates.append({"decision_date": ridge.month_end(d).isoformat(),
                      "ridge_system_penalty": name(system_p[d]), "ridge_macro_penalty": name(macro_p[d]),
                      "ridge_system_at_macro_penalty_mse_pp2": round(refit, DIGITS)})
    return {"note": "diagnostic: ridge_system refit with ridge_macro's selected penalties, which no "
                    "forecaster tuning ridge_system alone would have chosen",
            "dates": dates, "macro_gain_over_system_pp2": round(gain, DIGITS),
            "recovered_by_penalty_alone_pp2": round(recovered, DIGITS),
            "share_recovered": round(recovered / gain, DIGITS) if gain else None}


def outside(by_date):
    return {d: pairs for d, pairs in by_date.items() if not WINDOW[0] <= d <= WINDOW[1]}


def evaluate(rows, workers=None):
    configs = [(lag, panel) for lag in LAGS for panel in PANELS]
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        outputs = list(pool.map(run_config, [(rows, *c) for c in configs]))
    results, comparisons, windows, diagnostics = [], [], [], []
    for (lag, panel), (models, diagnostic) in zip(configs, outputs):
        common = {"target": PRIMARY, "lag_months": lag, "panel": panel}
        for name, by_date in models.items():
            results.append({**common, "model": name, **score(by_date, attribution=False),
                            "overdue_component": overdue_error(by_date, models["carry_forward"], rows, lag)})
        for first, second in (("ridge_macro", "ridge_system"), ("ridge_macro", "carry_forward"),
                              ("ridge_system", "carry_forward")):
            comparisons.append({**common, "model": first, "against": second,
                                "all_dates": paired(models[first], models[second]),
                                "outside_window": paired(outside(models[first]), outside(models[second]))})
        fits, system_fits, forced = (diagnostic.pop(k) for k in ("fits", "system_fits", "forced"))
        windows.append({**common, **window(models),
                        "penalty_diagnostic": penalty_diagnostic(models, fits, system_fits, forced)})
        last = fits[-1] if fits else None
        diagnostics.append({**common, **diagnostic, "coefficient_signs": signs(fits),
                            "last_fit": None if last is None else {
                                "decision_date": ridge.month_end(last[0]).isoformat(),
                                "penalty": "carry_forward" if math.isinf(last[1]) else last[1],
                                "standardized_coefficients": dict(zip(("intercept", *NAMES),
                                                                      (round(b, DIGITS) + 0.0 for b in last[2])))}})
    primary = next(c for c in comparisons if c["lag_months"] == 3 and c["panel"] == "full"
                   and c["model"] == "ridge_macro" and c["against"] == "ridge_system")
    other = [c for c in comparisons if c["lag_months"] != 3 and c["panel"] == "full"
             and c["model"] == "ridge_macro" and c["against"] == "ridge_system"]
    improves = (primary["all_dates"]["mean_exposure_mse_difference_pp2"] < 0
                and any(c["all_dates"]["mean_exposure_mse_difference_pp2"] < 0 for c in other))
    return {"models": ["carry_forward", "ridge_system", "ridge_macro"], "primary_target": PRIMARY,
            "features": list(NAMES), "macro_features": list(macro.FEATURES),
            "window": [ridge.month_end(WINDOW[0]).isoformat(), ridge.month_end(WINDOW[1]).isoformat()],
            "error_sign": "prediction minus outcome, percentage points",
            "improvement_rule": "mean per-date exposure MSE difference against ridge_system below zero "
                                "at lag 3 on the full panel and at one other lag on the full panel",
            "improves": improves,
            "results": results, "paired": comparisons, "window_2021_2022": windows,
            "diagnostics": diagnostics}


def allocation_check(rows):
    """Lesson 8's system plans at the 75th-percentile cap with ridge_macro and ridge_system forecasts.

    Carry-forward's plans are recomputed by the same steps and must reproduce the recorded ones;
    boosting and the median buffer are read from the recorded report.
    """
    calibration = json.loads(alloc.CALIBRATION.read_text())
    recorded = json.loads(RECORDED.read_text())
    decisions = {cal.index(x["decision"]): x for x in calibration["decisions"]}
    dates = sorted(decisions)
    feature = macro.feature_function(macro.load())
    models = {}
    models["ridge_macro"], carry, *_ = ridge.evaluate_config(rows, PRIMARY, alloc.LAG, "full", use_system=True,
                                                            decisions=dates, unscored=True, macro=feature)
    models["ridge_system"], *_ = ridge.evaluate_config(rows, PRIMARY, alloc.LAG, "full", use_system=True,
                                                      decisions=dates, unscored=True)
    models["carry_forward"] = carry
    book = alloc.balances(rows)
    last = max(m for m, _, _ in book)
    plans = {(r["model"], r["decision"]): r for r in recorded["plans"]
             if r["scope"] == "system" and r["cap_quantile"] == CAP}
    rows_out, worst = [], 0.0
    for d in dates:
        if d + alloc.AHEAD > last:
            continue
        origins = {(p["bank_code"], p["segment"]): p for p in carry[d]}
        outcome = alloc.segment_outcomes(origins, book, d + alloc.AHEAD)
        x = decisions[d]
        margins = {k: Decimal(str(v)) for k, v in x["plans"][alloc.PLAN]["margin_pp"].items()}
        cap = Decimal(str(x["cap_candidates_pct"][CAP]))
        predictions = {name: {(p["bank_code"], p["segment"]): p["prediction_pp"] for p in by_date[d]}
                       for name, by_date in models.items()}
        segment = alloc.segment_forecasts(predictions, origins)
        date = ridge.month_end(d).isoformat()
        for name in models:
            forecast = {k: v[name] for k, v in segment.items()}
            plan = cal.rounded(alloc.score_plan(cal.solve(margins, forecast, cap), outcome, margins, cap))
            rows_out.append({"decision": date, "model": name, "cap_pct": cal.rounded(cap),
                             "forecast_pct": cal.rounded(forecast), **plan})
            if name == "carry_forward":
                ref = plans[name, date]
                worst = max(worst, *(abs(plan["shares"][k] - ref["shares"][k]) for k in ref["shares"]))
                if plan["breach"] != ref["breach"]:
                    raise ValueError(f"Carry-forward plan on {date} does not reproduce the recorded breach")
        for name in COMPARATORS:
            ref = plans[name, date]
            rows_out.append({k: ref[k] for k in ("decision", "model", "cap_pct", "forecast_pct", "feasible", "shares",
                                                 "margin_pp", "cap_binds", "realized_arrears_pct", "breach",
                                                 "breach_pp", "frozen_arrears_pct", "breach_only_if_frozen")})
    if worst > REPRODUCED:
        raise ValueError(f"Carry-forward shares differ from the recorded plans by {worst}")
    summary = []
    for name in ("carry_forward", "ridge_system", "ridge_macro", *COMPARATORS):
        mine = [r for r in rows_out if r["model"] == name and r["feasible"]]
        summary.append({"model": name, "dates": len(mine),
                        "breaches": sum(r["breach"] for r in mine),
                        "mean_breach_pp": round(sum(r["breach_pp"] for r in mine) / len(mine), DIGITS),
                        "mean_margin_pp": round(sum(r["margin_pp"] for r in mine) / len(mine), DIGITS)})
    comparisons = []
    for base in ("carry_forward", "ridge_system", *COMPARATORS):
        pairs = [(a, b) for a in rows_out for b in rows_out if a["model"] == "ridge_macro"
                 and b["model"] == base and a["decision"] == b["decision"] and a["feasible"] and b["feasible"]]
        row = {"model": "ridge_macro", "base": base, "dates": len(pairs)}
        for field, f in (("margin_pp", lambda r: r["margin_pp"]), ("breach", lambda r: float(r["breach"])),
                         ("excess_arrears_pp", lambda r: r["realized_arrears_pct"] - r["cap_pct"])):
            mean, se = alloc.newey_west([f(a) - f(b) for a, b in pairs])
            row[field] = {"mean_difference": round(mean, DIGITS) + 0.0, "newey_west_se": round(se, DIGITS)}
        comparisons.append(row)
    return {"scope": "system", "cap_quantile": CAP, "plan": alloc.PLAN, "target": PRIMARY, "lag_months": alloc.LAG,
            "calibration": alloc.CALIBRATION.name, "recorded_plans": RECORDED.name,
            "carry_forward_max_share_difference": worst, "newey_west_lag": alloc.NEWEY_WEST_LAG,
            "summary": summary, "paired": comparisons, "plans": rows_out}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--allocation", action="store_true", help="run the allocation check instead")
    args = parser.parse_args()
    rows = load_snapshot(args.snapshot)
    report = allocation_check(rows) if args.allocation else evaluate(rows, args.workers)
    report["snapshot_sha256"] = Path(args.snapshot.name.removesuffix(".gz")).stem
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
