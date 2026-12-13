"""Score the carry-forward baseline on dated calendar splits.

At each month-end decision date d, with an assumed publication lag of L months,
the newest public report is month d - L. Carry-forward predicts that every
bank-segment ratio stays at its value in that report. Two targets are scored:

* forecast_3m: the ratio at d + 3, three months after the decision (primary);
* nowcast: the ratio at d itself, published L months later.

In report months the label distance is L + 3 and L. See
docs/learning/02-forecast-evaluation.md for the design and the formulas.
"""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

if __package__:
    from .coverage import SEGMENTS, last_month, load_snapshot
    from .modeling_table import build, month_end, month_index, usable_for_training
else:
    from coverage import SEGMENTS, last_month, load_snapshot
    from modeling_table import build, month_end, month_index, usable_for_training

TARGETS = {"forecast_3m": 3, "nowcast": 0}   # months after the decision date
PRIMARY = "forecast_3m"
LAGS = (2, 3, 4)
FIRST_DECISION = 2017 * 12 + 11              # December 2017
PANELS = ("full", "balanced")
DIGITS = 6


def decision_months(rows):
    """Decision dates from December 2017 to the last one whose every target is in the snapshot."""
    return range(FIRST_DECISION, last_month(rows) - max(TARGETS.values()) + 1)


def split(table, decision_month, lag):
    """Labelled pairs a model may train on at the decision date, and the rows it must predict.

    Training pairs need a label public by the decision date. Prediction rows are
    the valid reports of month decision - lag, the newest month public at that date.
    """
    decision = month_end(decision_month)
    newest = decision_month - lag
    # The table's release dates were computed with some lag. If the caller passes a
    # different one, the prediction rows would be dated wrongly, so refuse.
    if table and table[0]["available_on"] != month_end(month_index(table[0]["month_end"]) + lag):
        raise ValueError(f"Table was built with a different publication lag than {lag} months")
    train = [r for r in table if usable_for_training(r, decision)]
    test = [r for r in table if r["valid_balance"] and month_index(r["month_end"]) == newest]
    if any(r["available_on"] != decision for r in test):
        raise ValueError("Prediction rows are not dated at the decision date; check the table's lag")
    return train, test


def shapley_split(a0, g0, a1, g1):
    """Split a1/g1 - a0/g0 into a numerator part and a denominator part.

    Each part is the average of its effect over both orders of change, so the
    parts add up exactly to the change in the ratio.
    """
    numerator = (a1 - a0) * (1 / g0 + 1 / g1) / 2
    denominator = (a0 + a1) * (1 / g1 - 1 / g0) / 2
    return numerator, denominator


def scored_pairs(table, decision_month, lag, unscored=False):
    """Carry-forward errors for the rows predicted at one decision date, once targets are known.

    Errors are prediction minus outcome in percentage points. A negative error
    is underprediction: arrears ended higher than carried forward. With `unscored`,
    every valid origin report is kept, so the set of forecasts depends only on what
    was public at the decision; pairs without an observed target carry None outcomes.
    """
    index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r for r in table}
    _, test = split(table, decision_month, lag)
    pairs = []
    for origin in test:
        if origin["target_status"] != "observed":
            if unscored:
                pairs.append({
                    "bank_code": origin["bank_code"], "segment": origin["segment"],
                    "balanced_panel": origin["balanced_panel"],
                    "origin_month_end": origin["month_end"], "target_month_end": origin["target_month_end"],
                    "weight_gross_cop": float(origin["gross_cop"]),
                    "prediction_pp": 100 * float(origin["ratio_residual"]),
                    "outcome_pp": None, "error_pp": None,
                    "numerator_change_pp": None, "denominator_change_pp": None,
                })
            continue
        key = (origin["bank_code"], origin["segment_code"], month_index(origin["target_month_end"]))
        target = index[key]
        a0, g0 = float(origin["residual_overdue_cop"]), float(origin["gross_cop"])
        a1, g1 = float(target["residual_overdue_cop"]), float(target["gross_cop"])
        numerator, denominator = shapley_split(a0, g0, a1, g1)
        pairs.append({
            "bank_code": origin["bank_code"], "segment": origin["segment"],
            "balanced_panel": origin["balanced_panel"],
            "origin_month_end": origin["month_end"], "target_month_end": target["month_end"],
            "weight_gross_cop": g0,
            "prediction_pp": 100 * float(origin["ratio_residual"]),
            "outcome_pp": 100 * float(origin["target_ratio_residual"]),
            "error_pp": 100 * (float(origin["ratio_residual"]) - float(origin["target_ratio_residual"])),
            "numerator_change_pp": 100 * numerator,
            "denominator_change_pp": 100 * denominator,
        })
    return pairs


def score(dated_pairs, attribution=True):
    """Aggregate pairs grouped by decision date into the baseline metrics.

    The numerator/denominator split describes the change in the ratio, which is
    minus the error only for carry-forward. Pass attribution=False for other models.
    """
    dated_pairs = {d: p for d, p in dated_pairs.items() if p}
    pooled = [p for pairs in dated_pairs.values() for p in pairs]
    if not pooled:
        return None
    exposure, shortfall_w, portfolio, parts = [], [], [], defaultdict(list)
    for pairs in dated_pairs.values():
        total = sum(p["weight_gross_cop"] for p in pairs)
        w = [p["weight_gross_cop"] / total for p in pairs]
        exposure.append(sum(wi * p["error_pp"] ** 2 for wi, p in zip(w, pairs)))
        shortfall_w.append(sum(wi * max(-p["error_pp"], 0) for wi, p in zip(w, pairs)))
        portfolio.append(sum(wi * p["error_pp"] for wi, p in zip(w, pairs)))
        n = [p["numerator_change_pp"] for p in pairs]
        g = [p["denominator_change_pp"] for p in pairs]
        parts["numerator"].append(sum(wi * x * x for wi, x in zip(w, n)))
        parts["denominator"].append(sum(wi * y * y for wi, y in zip(w, g)))
        parts["interaction"].append(sum(wi * 2 * x * y for wi, x, y in zip(w, n, g)))
        parts["mean_numerator"].append(sum(wi * x for wi, x in zip(w, n)))
        parts["mean_denominator"].append(sum(wi * y for wi, y in zip(w, g)))

    def mean(values):
        return sum(values) / len(values)

    def r(value):
        return round(value, DIGITS)

    errors = [p["error_pp"] for p in pooled]
    result = {
        "decision_dates": len(dated_pairs),
        "pairs": len(pooled),
        "rmse_equal_pp": r(math.sqrt(mean([e * e for e in errors]))),
        "rmse_exposure_pp": r(math.sqrt(mean(exposure))),
        "portfolio_rmse_pp": r(math.sqrt(mean([e * e for e in portfolio]))),
        "portfolio_mean_error_pp": r(mean(portfolio)),
        "underprediction_rate": r(mean([e < 0 for e in errors])),
        "mean_shortfall_equal_pp": r(mean([max(-e, 0) for e in errors])),
        "mean_shortfall_exposure_pp": r(mean(shortfall_w)),
        "exposure_mse_pp2": r(mean(exposure)),
        "exposure_mse_from_numerator_pp2": r(mean(parts["numerator"])),
        "exposure_mse_from_denominator_pp2": r(mean(parts["denominator"])),
        "exposure_mse_from_interaction_pp2": r(mean(parts["interaction"])),
        "mean_numerator_change_pp": r(mean(parts["mean_numerator"])),
        "mean_denominator_change_pp": r(mean(parts["mean_denominator"])),
    }
    if not attribution:
        result = {k: v for k, v in result.items() if "numerator" not in k
                  and "denominator" not in k and "interaction" not in k}
    return result


def evaluate(rows):
    results = []
    for target, months_after in TARGETS.items():
        for lag in LAGS:
            horizon = lag + months_after
            table, _ = build(rows, lag, horizon)
            by_date = {d: scored_pairs(table, d, lag) for d in decision_months(rows)}
            for panel in PANELS:
                for segment in ("all", *SEGMENTS.values()):
                    selected = {
                        d: [p for p in pairs if (panel == "full" or p["balanced_panel"])
                            and segment in ("all", p["segment"])]
                        for d, pairs in by_date.items()}
                    results.append({"target": target, "months_after_decision": months_after,
                                    "lag_months": lag, "label_report_months": horizon,
                                    "panel": panel, "segment": segment, **score(selected)})
    return {
        "model": "carry_forward",
        "primary_target": PRIMARY,
        "decision_dates": [month_end(decision_months(rows)[0]).isoformat(),
                           month_end(decision_months(rows)[-1]).isoformat()],
        "error_sign": "prediction minus outcome, percentage points",
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    report = evaluate(load_snapshot(args.snapshot))
    report["snapshot_sha256"] = Path(args.snapshot.name.removesuffix(".gz")).stem
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
