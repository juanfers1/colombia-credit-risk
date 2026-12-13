"""Fit gradient-boosted regression trees on dated splits and compare them with carry-forward and ridge.

Like ridge, the model predicts the change in the arrears ratio from the newest
public report, in percentage points, with exposure weights. Boosting starts from
zero, which is carry-forward, and adds shrunken regression trees fitted to the
remaining errors. The number of trees, their depth and the learning rate are
chosen on the same inner calendar split as ridge's penalty. The system-wide
changes in the arrears ratio are candidate features for boosting and for a
second ridge fit. See docs/learning/04-gradient-boosting.md.
"""

import argparse
import json
import os
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if __package__:
    from .baseline import LAGS, PANELS, PRIMARY, TARGETS, decision_months, score, scored_pairs, split
    from .coverage import SEGMENTS, load_snapshot
    from .modeling_table import build, month_end, month_index
    from .ridge import (FEATURES, MIN_FIT_MONTHS, SEGMENT_CODES, SYSTEM_FEATURES, VALIDATION_MONTHS,
                        evaluate_config, features, system_changes, training_pairs)
else:
    from baseline import LAGS, PANELS, PRIMARY, TARGETS, decision_months, score, scored_pairs, split
    from coverage import SEGMENTS, load_snapshot
    from modeling_table import build, month_end, month_index
    from ridge import (FEATURES, MIN_FIT_MONTHS, SEGMENT_CODES, SYSTEM_FEATURES, VALIDATION_MONTHS,
                       evaluate_config, features, system_changes, training_pairs)

ALL_FEATURES = FEATURES + SYSTEM_FEATURES
DEPTHS = (1, 2, 3)
LEARNING_RATES = (0.05, 0.2)
MAX_TREES = 200            # 0.95 ** 200 < 1e-4: at the smaller rate the path can reach the unshrunk fit
MIN_LEAF_WEIGHT = 1.0      # a leaf holds at least one origin month's worth of exposure
LEAF_SENSITIVITY = (0.5, 2.0)   # rerun on the primary configuration with these minimum leaf weights
MAX_BINS = 32              # candidate thresholds per feature, from fitting-set quantiles
WINDOW = (2021 * 12 + 8, 2022 * 12 + 1)   # decision dates September 2021 to February 2022
DIGITS = 6


# ---------------------------------------------------------------- trees

def thresholds(values, max_bins=MAX_BINS):
    """Candidate split points: up to max_bins - 1 distinct quantiles of the fitting values.

    A split at threshold e sends x <= e left. Using only fitting values keeps the
    candidates free of information from later months.
    """
    ordered = sorted(values)
    n = len(ordered)
    cuts = sorted({ordered[(k * n) // max_bins] for k in range(1, max_bins)})
    return cuts[:-1] if cuts and cuts[-1] == ordered[-1] else cuts


class Data:
    """Fitting rows in column form, with each value replaced by its bin under `edges`."""

    def __init__(self, x, y, w, edges=None):
        self.y, self.w, self.n = y, w, len(y)
        columns = list(zip(*x)) if x else []
        self.edges = edges if edges is not None else [thresholds(c) for c in columns]
        self.bins = [len(e) + 1 for e in self.edges]
        offsets = [0]
        for b in self.bins:
            offsets.append(offsets[-1] + b)
        self.offsets = offsets
        # One list of global histogram positions per row, so a histogram is one pass over the rows.
        coded = [[o + bisect_left(e, v) for v in c] for o, e, c in zip(offsets, self.edges, columns)]
        self.positions = list(zip(*coded)) if coded else []


def histogram(data, rows, g, hw=None):
    """Sums of weight and of weighted residual by (feature, bin) over `rows`.

    The weight sums do not depend on the residuals; pass them as hw to skip them.
    """
    hg = [0.0] * data.offsets[-1]
    positions = data.positions
    if hw is not None:
        for i in rows:
            gi = g[i]
            for p in positions[i]:
                hg[p] += gi
        return hw, hg
    hw = [0.0] * data.offsets[-1]
    w = data.w
    for i in rows:
        wi, gi = w[i], g[i]
        for p in positions[i]:
            hw[p] += wi
            hg[p] += gi
    return hw, hg


def best_split(data, hw, hg, min_leaf):
    """Split maximizing the fall in weighted squared error, or None if no split is allowed.

    For a node with weight W and weighted residual sum G, the best constant is G/W and
    the weighted squared error falls by G^2/W relative to predicting zero. A split
    gains G_L^2/W_L + G_R^2/W_R - G^2/W, which is never negative.
    """
    best = None
    for f, (start, bins) in enumerate(zip(data.offsets, data.bins)):
        total_w = sum(hw[start:start + bins])
        total_g = sum(hg[start:start + bins])
        parent = total_g * total_g / total_w
        left_w = left_g = 0.0
        for b in range(bins - 1):
            left_w += hw[start + b]
            left_g += hg[start + b]
            right_w = total_w - left_w
            if left_w < min_leaf or right_w < min_leaf:
                continue
            right_g = total_g - left_g
            gain = left_g * left_g / left_w + right_g * right_g / right_w - parent
            if best is None or gain > best[0] + 1e-12:
                best = (gain, f, b)
    return best


def grow(data, rows, g, hist, depth, min_leaf, leaves, gains):
    """Grow one node. Leaves are (rows, value); internal nodes are (feature, threshold, left, right)."""
    hw, hg = hist
    f0 = data.offsets[1]                       # every feature's histogram sums to the node totals
    total_w, total_g = sum(hw[:f0]), sum(hg[:f0])
    split_at = best_split(data, hw, hg, min_leaf) if depth > 0 else None
    if split_at is None or split_at[0] <= 0:
        leaves.append((rows, total_g / total_w))
        return ("leaf", len(leaves) - 1)
    gain, f, b = split_at
    gains[f] += gain
    position = data.offsets[f]
    left = [i for i in rows if data.positions[i][f] - position <= b]
    right = [i for i in rows if data.positions[i][f] - position > b]
    small, large = (left, right) if len(left) <= len(right) else (right, left)
    small_hist = histogram(data, small, g)
    large_hist = ([a - c for a, c in zip(hw, small_hist[0])], [a - c for a, c in zip(hg, small_hist[1])])
    left_hist, right_hist = (small_hist, large_hist) if small is left else (large_hist, small_hist)
    return ("split", f, data.edges[f][b],
            grow(data, left, g, left_hist, depth - 1, min_leaf, leaves, gains),
            grow(data, right, g, right_hist, depth - 1, min_leaf, leaves, gains))


def finish(node, leaves, rate):
    """Replace leaf references by shrunken values."""
    if node[0] == "leaf":
        return ("leaf", rate * leaves[node[1]][1])
    return ("split", node[1], node[2], finish(node[3], leaves, rate), finish(node[4], leaves, rate))


def tree_predict(node, x):
    while node[0] == "split":
        node = node[3] if x[node[1]] <= node[2] else node[4]
    return node[1]


def boost(data, depth, rate, trees, min_leaf=MIN_LEAF_WEIGHT, after_tree=None):
    """Fit up to `trees` shrunken trees to the weighted residuals, starting from zero.

    Each tree is fitted to r = y - F with weights w; its leaf values are the weighted
    mean residual of the leaf, multiplied by `rate`. after_tree(t, tree) may return
    True to stop early. Returns the trees and the total split gain per feature.
    """
    fitted = [0.0] * data.n
    model, gains = [], [0.0] * len(data.bins)
    rows = list(range(data.n))
    root_w = histogram(data, rows, data.w)[0]   # the root's weight sums are the same for every tree
    for t in range(1, trees + 1):
        g = [w * (y - f) for w, y, f in zip(data.w, data.y, fitted)]
        leaves = []
        root = grow(data, rows, g, histogram(data, rows, g, root_w), depth, min_leaf, leaves, gains)
        for leaf_rows, value in leaves:
            step = rate * value
            for i in leaf_rows:
                fitted[i] += step
        tree = finish(root, leaves, rate)
        model.append(tree)
        if after_tree is not None and after_tree(t, tree):
            break
    return model, gains


def predict(model, x):
    return sum(tree_predict(tree, x) for tree in model)


# ---------------------------------------------------------------- selection

def stack(pairs_by_month, months):
    """Rows of the given origin months, with weights normalized to sum to one within each month."""
    x, y, w, origin = [], [], [], []
    for m in months:
        pairs = pairs_by_month[m]
        total = sum(p["weight"] for p in pairs)
        for p in pairs:
            x.append(p["x"])
            y.append(p["y"])
            w.append(p["weight"] / total)
            origin.append(p["x"][0])
    return x, y, w, origin


def clipped_loss(changes, y, w, origin, months):
    """Weighted squared error per origin month, with forecasts clipped to [0, 100] like test predictions."""
    total = 0.0
    for c, yi, wi, r in zip(changes, y, w, origin):
        c = min(max(r + c, 0.0), 100.0) - r
        total += wi * (yi - c) ** 2
    return total / months


def choose(pairs_by_month, train_months, horizon, min_leaf=MIN_LEAF_WEIGHT):
    """Pick depth, rate and number of trees on the inner split. Returns (depth, rate, trees) or None.

    The split is ridge's: the last VALIDATION_MONTHS training origins validate, fitting
    origins end `horizon` months before them. Every path is scored after each tree,
    including zero trees (carry-forward). Ties go to fewer trees, then smaller depth
    and rate, so validation must show an improvement before boosting departs from
    carry-forward.
    """
    train_months = sorted(m for m in train_months if m in pairs_by_month)
    if len(train_months) < MIN_FIT_MONTHS + VALIDATION_MONTHS:
        return None
    validation = train_months[-VALIDATION_MONTHS:]
    fitting = [m for m in train_months if m <= validation[0] - horizon]
    if len(fitting) < MIN_FIT_MONTHS:
        return None
    x, y, w, _ = stack(pairs_by_month, fitting)
    data = Data(x, y, w)
    vx, vy, vw, vorigin = stack(pairs_by_month, validation)
    best = (clipped_loss([0.0] * len(vy), vy, vw, vorigin, len(validation)), 0, 0, 0.0)
    for depth in DEPTHS:
        for rate in LEARNING_RATES:
            changes = [0.0] * len(vy)

            def after_tree(t, tree):
                nonlocal best
                for i, xi in enumerate(vx):
                    changes[i] += tree_predict(tree, xi)
                candidate = (clipped_loss(changes, vy, vw, vorigin, len(validation)), t, depth, rate)
                if candidate < best:
                    best = candidate
                return False

            boost(data, depth, rate, MAX_TREES, min_leaf, after_tree)
    _, trees, depth, rate = best
    return depth, rate, trees


def evaluate_boosting(rows, target, lag, panel, decisions=None, min_leaf=MIN_LEAF_WEIGHT, use_system=True,
                      unscored=False):
    """Boosting pairs by decision date for one configuration; `decisions` restricts the dates."""
    horizon = lag + TARGETS[target]
    table, _ = build(rows, lag, horizon)
    system = system_changes(table) if use_system else None
    index, pairs_by_month = training_pairs(table, horizon, panel, system)
    by_date, choices, short, fallbacks = {}, [], 0, 0
    gains_total = [0.0] * len(ALL_FEATURES if use_system else FEATURES)
    last = None
    for d in decision_months(rows) if decisions is None else decisions:
        train, _ = split(table, d, lag)
        train_months = {month_index(r["month_end"]) for r in train}
        chosen = choose(pairs_by_month, train_months, horizon, min_leaf)
        model = []
        if chosen is None:
            short += 1
        else:
            depth, rate, trees = chosen
            choices.append(chosen)
            if trees:
                months = sorted(m for m in train_months if m in pairs_by_month)
                x, y, w, _ = stack(pairs_by_month, months)
                model, gains = boost(Data(x, y, w), depth, rate, trees, min_leaf)
                gains_total = [a + b for a, b in zip(gains_total, gains)]
            last = (d, chosen)
        as_of = month_end(d)
        out = []
        for p in scored_pairs(table, d, lag, unscored):
            if panel == "balanced" and not p["balanced_panel"]:
                continue
            x = features(index, p["bank_code"], SEGMENT_CODES[p["segment"]],
                         month_index(p["origin_month_end"]), as_of, system)
            change = 0.0
            if x is None:
                fallbacks += 1
            elif model:
                change = predict(model, x)
            prediction = min(max(p["prediction_pp"] + change, 0.0), 100.0)
            # Shift carry-forward's own error so an unchanged prediction gives an identical error.
            out.append({**p, "prediction_pp": prediction,
                        "error_pp": None if p["error_pp"] is None
                        else p["error_pp"] + (prediction - p["prediction_pp"])})
        by_date[d] = out
    return by_date, choices, short, fallbacks, gains_total, last


# ---------------------------------------------------------------- comparison

def exposure_mse(pairs):
    total = sum(p["weight_gross_cop"] for p in pairs)
    return sum(p["weight_gross_cop"] / total * p["error_pp"] ** 2 for p in pairs)


def paired(first, second):
    """Per-date exposure MSE of `first` minus `second`, over dates with scored pairs."""
    diffs = sorted(exposure_mse(pairs) - exposure_mse(second[d]) for d, pairs in first.items() if pairs)
    if not diffs:
        return None
    n = len(diffs)
    median = diffs[n // 2] if n % 2 else (diffs[n // 2 - 1] + diffs[n // 2]) / 2
    return {"dates": n,
            "mean_exposure_mse_difference_pp2": round(sum(diffs) / n, DIGITS) + 0.0,   # no -0.0
            "median_exposure_mse_difference_pp2": round(median, DIGITS) + 0.0,
            "share_of_dates_first_better": round(sum(x < 0 for x in diffs) / n, DIGITS),
            "share_of_dates_tied": round(sum(x == 0 for x in diffs) / n, DIGITS)}


def window(models):
    """Per-date exposure MSE and portfolio error of each model over the 2021-2022 window."""
    dates = []
    for d in range(WINDOW[0], WINDOW[1] + 1):
        entry = {"decision_date": month_end(d).isoformat()}
        for name, by_date in models.items():
            pairs = by_date[d]
            total = sum(p["weight_gross_cop"] for p in pairs)
            entry[name] = {
                "exposure_mse_pp2": round(exposure_mse(pairs), DIGITS),
                "portfolio_error_pp": round(sum(p["weight_gross_cop"] / total * p["error_pp"]
                                                for p in pairs), DIGITS) + 0.0}
        dates.append(entry)
    totals = {name: round(sum(e[name]["exposure_mse_pp2"] - e["carry_forward"]["exposure_mse_pp2"]
                              for e in dates), DIGITS) + 0.0 for name in models}
    better = {name: sum(e[name]["exposure_mse_pp2"] < e["carry_forward"]["exposure_mse_pp2"] for e in dates)
              for name in models}
    return {"dates": dates, "excess_exposure_mse_over_carry_forward_pp2": totals,
            "dates_better_than_carry_forward": better}


def summarize_choices(choices):
    """How often each depth and rate was chosen, and how many trees when boosting was used."""
    used = sorted(t for _, _, t in choices if t)
    by_setting = Counter("carry_forward" if not t else f"depth={d} rate={r}" for d, r, t in choices)
    return {"settings": dict(sorted(by_setting.items())),
            "trees_when_used": {"dates": len(used),
                                "median": used[len(used) // 2] if used else None,
                                "max": used[-1] if used else None}}


def run_sensitivity(args):
    """Boosting alone on the primary configuration with another minimum leaf weight."""
    rows, min_leaf = args
    boosting, choices, *_ = evaluate_boosting(rows, PRIMARY, 3, "full", min_leaf=min_leaf)
    return boosting, choices


def run_config(args):
    """All models for one (target, lag, panel). Runs in a worker process."""
    rows, target, lag, panel = args
    boosting, choices, short, fallbacks, gains, last = evaluate_boosting(rows, target, lag, panel)
    ridge, carry, *_ = evaluate_config(rows, target, lag, panel)
    ridge_system, _, penalties, *_ = evaluate_config(rows, target, lag, panel, use_system=True)
    return {"boosting": boosting, "ridge": ridge, "ridge_system": ridge_system,
            "carry_forward": carry}, {
        "dates_with_too_little_history": short,
        "pairs_without_complete_features": fallbacks,
        "boosting_choices": summarize_choices(choices),
        "boosting_split_gain_share": {name: round(g / sum(gains), DIGITS) if sum(gains) else 0.0
                                      for name, g in zip(ALL_FEATURES, gains)},
        "boosting_last_choice": None if last is None else {
            "decision_date": month_end(last[0]).isoformat(),
            "depth": last[1][0], "learning_rate": last[1][1], "trees": last[1][2]},
        "ridge_system_penalty_choices": dict(sorted(Counter(
            "carry_forward" if p == float("inf") else repr(p) for p in penalties).items())),
    }


COMPARISONS = (("boosting", "carry_forward"), ("boosting", "ridge"),
               ("ridge_system", "carry_forward"), ("ridge_system", "ridge"))


def evaluate(rows, workers=None):
    configs = [(t, lag, panel) for t in TARGETS for lag in LAGS for panel in PANELS]
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        sensitivity_jobs = pool.map(run_sensitivity, [(rows, leaf) for leaf in LEAF_SENSITIVITY])
        outputs = list(pool.map(run_config, [(rows, *c) for c in configs]))
        sensitivity_runs = list(sensitivity_jobs)
    results, comparisons, diagnostics, windows = [], [], [], []
    for (target, lag, panel), (models, diagnostic) in zip(configs, outputs):
        common = {"target": target, "lag_months": lag, "panel": panel}
        diagnostics.append({**common, **diagnostic})
        windows.append({**common, **window(models)})
        for segment in ("all", *SEGMENTS.values()):
            def pick(by_date):
                return {d: [p for p in pairs if segment in ("all", p["segment"])]
                        for d, pairs in by_date.items()}
            picked = {name: pick(by_date) for name, by_date in models.items()}
            for name, by_date in picked.items():
                results.append({**common, "segment": segment, "model": name,
                                **score(by_date, attribution=False)})
            for first, second in COMPARISONS:
                comparisons.append({**common, "segment": segment, "model": first, "against": second,
                                    **(paired(picked[first], picked[second]) or {"dates": 0})})
    primary = outputs[configs.index((PRIMARY, 3, "full"))][0]
    sensitivity = []
    for leaf, (boosting, choices) in zip((MIN_LEAF_WEIGHT, *LEAF_SENSITIVITY),
                                         [(primary["boosting"], None), *sensitivity_runs]):
        models = {"carry_forward": primary["carry_forward"], "boosting": boosting}
        sensitivity.append({
            "min_leaf_weight": leaf, **score(boosting, attribution=False),
            "paired_with_carry_forward": paired(boosting, primary["carry_forward"]),
            "window_excess_exposure_mse_pp2":
                window(models)["excess_exposure_mse_over_carry_forward_pp2"]["boosting"],
            **({"choices": summarize_choices(choices)} if choices is not None else {})})
    return {"models": ["carry_forward", "ridge", "ridge_system", "boosting"],
            "primary_target": PRIMARY,
            "features": list(FEATURES), "system_features": list(SYSTEM_FEATURES),
            "boosting_grid": {"depths": list(DEPTHS), "learning_rates": list(LEARNING_RATES),
                              "max_trees": MAX_TREES, "min_leaf_weight": MIN_LEAF_WEIGHT,
                              "max_bins": MAX_BINS},
            "window": [month_end(WINDOW[0]).isoformat(), month_end(WINDOW[1]).isoformat()],
            "error_sign": "prediction minus outcome, percentage points",
            "results": results, "paired": comparisons, "window_2021_2022": windows,
            "min_leaf_weight_sensitivity": {"target": PRIMARY, "lag_months": 3, "panel": "full",
                                            "segment": "all", "runs": sensitivity},
            "diagnostics": diagnostics}


def fit_ablation_dates(args):
    rows, decisions, use_system = args
    predictions = evaluate_boosting(rows, PRIMARY, 3, "full", decisions=decisions,
                                    use_system=use_system)[0]
    return use_system, predictions


def primary_ablation(rows, workers):
    """Refit and retune both feature sets on exactly the same primary forecast pairs."""
    dates = list(decision_months(rows))
    chunks = min(workers, len(dates))
    jobs = [(rows, dates[i::chunks], use_system)
            for i in range(chunks) for use_system in (False, True)]
    models = {False: {}, True: {}}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for use_system, predictions in pool.map(fit_ablation_dates, jobs):
            models[use_system].update(predictions)
    plain, augmented = [dict(sorted(models[v].items())) for v in (False, True)]
    for d in dates:
        fields = ("bank_code", "segment", "origin_month_end", "weight_gross_cop")
        if [tuple(p[k] for k in fields) for p in plain[d]] != [
                tuple(p[k] for k in fields) for p in augmented[d]]:
            raise ValueError(f"Different evaluation pairs on {month_end(d)}")
    return {"target": PRIMARY, "lag_months": 3, "panel": "full",
            "without_system": score(plain, attribution=False),
            "with_system": score(augmented, attribution=False),
            "with_minus_without_system": paired(augmented, plain),
            "window_exposure_mse_difference_pp2": [
                {"date": month_end(d).isoformat(),
                 "difference": round(exposure_mse(augmented[d]) - exposure_mse(plain[d]), DIGITS)}
                for d in range(WINDOW[0], WINDOW[1] + 1)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--workers", type=int, help="processes to use (default: all cores)")
    parser.add_argument("--primary-ablation", action="store_true",
                        help="compare boosting with and without the two system features at lag 3")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be positive")
    rows = load_snapshot(args.snapshot)
    if args.primary_ablation:
        report = primary_ablation(rows, args.workers or os.cpu_count() or 1)
    else:
        report = evaluate(rows, args.workers)
    report["snapshot_sha256"] = Path(args.snapshot.name.removesuffix(".gz")).stem
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
