"""Validate separate ridge forecasts of overdue and gross balances on dated public data."""
import argparse
import json
import math
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if __package__:
    from . import ridge
    from .baseline import shapley_split
    from .boosting import paired, window
else:
    import ridge
    from baseline import shapley_split
    from boosting import paired, window

# Ties favor fewer learned components, then overdue before gross in a single-component tie.
VARIANTS = ("carry_forward", "overdue_only", "gross_only", "both")
ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c"


def targets(origin, future):
    g0 = float(origin["gross_cop"])
    return (100 * (float(future["residual_overdue_cop"]) - float(origin["residual_overdue_cop"])) / g0,
            math.log(float(future["gross_cop"]) / g0))


def forecast(name, r, overdue, growth):
    """Return a feasible rate in percent and the predicted gross balance / origin gross."""
    delta = overdue if name in ("both", "overdue_only") else 0.0
    gross = math.exp(growth) if name in ("both", "gross_only") else 1.0
    return min(100.0, max(0.0, (r + delta) / gross)), gross


def prepare(table, panel):
    index = {(r["bank_code"], r["segment_code"], ridge.month_index(r["month_end"])): r for r in table}
    labels = defaultdict(list)
    for (bank, segment, month), r in index.items():
        if (not r["valid_balance"] or r["target_status"] != "observed"
                or (panel == "balanced" and not r["balanced_panel"])):
            continue
        future = index[bank, segment, ridge.month_index(r["target_month_end"])]
        overdue, growth = targets(r, future)
        labels[month].append(dict(x=ridge.features(index, bank, segment, month, r["available_on"]),
                                  overdue=overdue, growth=growth, weight=float(r["gross_cop"]),
                                  origin=100 * float(r["ratio_residual"]),
                                  outcome=100 * float(r["target_ratio_residual"])))
    moments = {k: {} for k in ("overdue", "growth")}
    for month, rows in labels.items():
        complete = [r for r in rows if r["x"] is not None]
        if complete:
            for k, by_month in moments.items():
                m = ridge.Moments(len(ridge.FEATURES) + 1)
                m.add_month([{**r, "y": r[k]} for r in complete])
                by_month[month] = m
    return index, labels, moments


def component_predictions(models, x):
    if x is None or not models:
        return 0.0, 0.0
    return tuple(ridge.predict(*model, x) for model in models)


def choose_variant(labels, validation, models):
    losses = dict.fromkeys(VARIANTS, 0.0)
    for month in validation:
        rows = labels[month]
        weight = sum(r["weight"] for r in rows)
        for r in rows:
            a, g = component_predictions(models, r["x"])
            for name in VARIANTS:
                pred, _ = forecast(name, r["origin"], a, g)
                losses[name] += (r["weight"] / weight * (pred - r["outcome"]) ** 2) / len(validation)
    return min(VARIANTS, key=losses.get), losses


def fit_decision(labels, moments, train_months, horizon):
    months = sorted(train_months.intersection(moments["overdue"]))
    fitting, validation = ridge.validation_split(months, horizon)
    if not fitting:
        return "carry_forward", [], {"reason": "short_history"}
    tuned = [ridge.tune_penalty(moments[k], fitting, validation) for k in ("overdue", "growth")]
    choice, losses = choose_variant(labels, validation, [(b, a) for _, b, a in tuned])
    models, penalties = [], {}
    for k, (penalty, _, _) in zip(("overdue", "growth"), tuned):
        m = ridge.total(moments[k], months)
        a = ridge.standardizer(m)
        models.append((ridge.fit(m, a, penalty), a))
        penalties[k] = "infinity" if math.isinf(penalty) else penalty
    return choice, models, {
        "last_fitting_origin": ridge.month_end(fitting[-1]).isoformat(),
        "first_validation_origin": ridge.month_end(validation[0]).isoformat(),
        "last_validation_origin": ridge.month_end(validation[-1]).isoformat(),
        "penalties": penalties, "validation_mse_pp2": {k: round(v, 8) for k, v in losses.items()}}


def scored_forecast(p, prediction, gross, future):
    # In units of origin gross, write 100*A/G0 for the numerator, G/G0 for the denominator.
    # Clipping implies a feasible overdue balance at the forecast gross balance.
    actual_g = float(future["gross_cop"]) / p["weight_gross_cop"]
    n, g = shapley_split(p["outcome_pp"] * actual_g, actual_g, prediction * gross, gross)
    return {**p, "prediction_pp": prediction,
            "error_pp": p["error_pp"] + (prediction - p["prediction_pp"]),
            "numerator_change_pp": n, "denominator_change_pp": g}


def forecasts(rows, target, lag, panel, decisions=None, unscored=False):
    """Direct ridge, carry-forward and every component rule, as pairs by decision date."""
    horizon = lag + ridge.TARGETS[target]
    table, _ = ridge.build(rows, lag, horizon)
    index, labels, moments = prepare(table, panel)
    if decisions is None:
        decisions = ridge.decision_months(rows)
    direct, carry, *_ = ridge.evaluate_config(rows, target, lag, panel, decisions=decisions, unscored=unscored)
    dated = {k: {} for k in (*VARIANTS[1:], "selected")}
    choices = []
    for d in decisions:
        training, _ = ridge.split(table, d, lag)
        months = {ridge.month_index(r["month_end"]) for r in training}
        choice, models, diag = fit_decision(labels, moments, months, horizon)
        choices.append({"date": ridge.month_end(d).isoformat(), "choice": choice, **diag})
        for by_date in dated.values():
            by_date[d] = []
        for p in carry[d]:
            key = (p["bank_code"], ridge.SEGMENT_CODES[p["segment"]])
            origin = ridge.month_index(p["origin_month_end"])
            x = ridge.features(index, *key, origin, ridge.month_end(d))
            a, g = component_predictions(models, x)
            future = index.get((*key, origin + horizon)) if p["outcome_pp"] is not None else None
            for name in dated:
                pred, gross = forecast(choice if name == "selected" else name, p["prediction_pp"], a, g)
                dated[name][d].append(scored_forecast(p, pred, gross, future) if future is not None
                                      else {**p, "prediction_pp": pred})
    return direct, carry, dated, choices


def run_config(args):
    rows, target, lag, panel = args
    direct, carry, dated, decisions = forecasts(rows, target, lag, panel)
    results = []
    for segment in ("all", *ridge.SEGMENTS.values()):
        def pick(by_date):
            return {d: [p for p in pairs if segment in ("all", p["segment"])] for d, pairs in by_date.items()}
        baseline, direct_segment = pick(carry), pick(direct)
        for name, by_date in dated.items():
            pairs = pick(by_date)
            scores = ridge.score(pairs)
            # For component forecasts Shapley terms explain signed forecast error.
            scores["mean_numerator_error_pp"] = scores.pop("mean_numerator_change_pp")
            scores["mean_denominator_error_pp"] = scores.pop("mean_denominator_change_pp")
            results.append({"segment": segment, "model": name, **scores,
                            "vs_carry": paired(pairs, baseline), "vs_direct": paired(pairs, direct_segment)})
    return {"target": target, "lag": lag, "panel": panel, "results": results,
            "window": window({"carry_forward": carry, "ridge": direct, **dated}),
            "choices": dict(Counter(d["choice"] for d in decisions)), "decisions": decisions}


def compare_boosting(configs):
    """Same-pair mean loss difference from the pinned benchmark, rounded to six decimals."""
    archive = json.loads((ROOT / "docs/boosting-2026-12-03.json").read_text())
    scores = {(r["target"], r["lag_months"], r["panel"], r["segment"], r["model"]): r
              for r in archive["results"]}
    for c in configs:
        for r in c["results"]:
            key = (c["target"], c["lag"], c["panel"], r["segment"])
            boost, carry = scores[(*key, "boosting")], scores[(*key, "carry_forward")]
            if (r["pairs"], r["decision_dates"]) != (boost["pairs"], boost["decision_dates"]):
                raise ValueError("Boosting benchmark has different coverage")
            diff = r["exposure_mse_pp2"] - carry["exposure_mse_pp2"]
            if abs(diff - r["vs_carry"]["mean_exposure_mse_difference_pp2"]) > 2e-6:
                raise ValueError("Carry-forward benchmark differs")
            r["mean_mse_minus_boosting_pp2"] = round(r["exposure_mse_pp2"] - boost["exposure_mse_pp2"], 6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    rows = ridge.load_snapshot(args.snapshot)
    digest = args.snapshot.name.split(".")[0]
    jobs = [(rows, t, lag, p) for t in ridge.TARGETS for lag in ridge.LAGS for p in ridge.PANELS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        configs = list(pool.map(run_config, jobs))
    if digest == REFERENCE:
        compare_boosting(configs)
    print(json.dumps({"snapshot_sha256": digest, "configurations": configs}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
