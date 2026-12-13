"""Fit exposure-weighted ridge regression on dated splits and compare it with carry-forward.

The model predicts the change in the arrears ratio from the newest public report,
in percentage points. A zero prediction reproduces carry-forward, and the penalty
shrinks every coefficient, including the intercept, toward zero. The model is refit
at each decision date on labels public by then, with the penalty chosen on an
inner calendar split. See docs/learning/03-ridge-regression.md.
"""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

if __package__:
    from .baseline import (LAGS, PANELS, PRIMARY, TARGETS, decision_months, score,
                           scored_pairs, split)
    from .coverage import SEGMENTS, load_snapshot
    from .modeling_table import build, month_end, month_index
else:
    from baseline import (LAGS, PANELS, PRIMARY, TARGETS, decision_months, score,
                          scored_pairs, split)
    from coverage import SEGMENTS, load_snapshot
    from modeling_table import build, month_end, month_index

FEATURES = ("ratio_pp", "change_1m_pp", "change_3m_pp", "change_6m_pp", "ratio_3m_plus_pp",
            "gross_growth_3m", "gross_growth_12m", "log_gross", "empresarial", "pymes")
HISTORY = (0, 1, 3, 6, 12)                  # report months each feature row looks back
SYSTEM_FEATURES = ("system_change_1m_pp", "system_change_3m_pp")
SYSTEM_HISTORY = (1, 3)
MACRO_SIZE = 2                              # macro.FEATURES, appended after the system features
PENALTIES = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0, math.inf)   # inf = carry-forward
VALIDATION_MONTHS = 12
MIN_FIT_MONTHS = 12
SEGMENT_CODES = {name: code for code, name in SEGMENTS.items()}
DIGITS = 6


def system_changes(table):
    """Exposure-weighted change in the arrears ratio across all banks and segments, by report month.

    For month t and k in SYSTEM_HISTORY the value is sum_i G_it (r_it - r_i,t-k) / sum_i G_it
    in percentage points, over every bank-segment with valid reports in both months,
    whatever the panel. Matching the rows keeps entries and exits out of the change.
    Returns {month: (values, available_on)}, the release date being month t's.
    """
    by_month = defaultdict(dict)
    released = {}
    for r in table:
        if r["valid_balance"]:
            month = month_index(r["month_end"])
            by_month[month][(r["bank_code"], r["segment_code"])] = (
                100 * float(r["ratio_residual"]), float(r["gross_cop"]))
            released[month] = max(released.get(month, r["available_on"]), r["available_on"])
    out = {}
    for month, now in by_month.items():
        values = []
        for back in SYSTEM_HISTORY:
            before = by_month.get(month - back, {})
            common = [key for key in now if key in before]
            weight = sum(now[key][1] for key in common)
            if not weight:
                break
            values.append(sum(now[key][1] * (now[key][0] - before[key][0]) for key in common) / weight)
        else:
            out[month] = (values, released[month])
    return out


def features(index, bank, segment_code, month, as_of, system=None, macro=None):
    """Feature vector for one bank-segment at one report month, using only rows public by `as_of`.

    Raises ValueError if any row it needs was not yet public. Returns None if the
    history is incomplete, in which case the caller falls back to carry-forward.
    With `system` from system_changes, the two system-wide changes are appended.
    With `macro` from macro.feature_function, its values at the month-end the origin
    report became public are appended after them.
    """
    rows = {}
    for back in HISTORY:
        row = index.get((bank, segment_code, month - back))
        if row is not None and row["available_on"] > as_of:
            raise ValueError(f"Feature month {month_end(month - back)} is not public on {as_of}")
        if row is None or not row["valid_balance"]:
            return None
        rows[back] = row
    if rows[0]["ratio_3m_plus"] is None:
        return None

    def ratio(back):
        return 100 * float(rows[back]["ratio_residual"])

    def gross(back):
        return float(rows[back]["gross_cop"])

    segment = SEGMENTS[segment_code]
    x = [ratio(0), ratio(0) - ratio(1), ratio(0) - ratio(3), ratio(0) - ratio(6),
         100 * float(rows[0]["ratio_3m_plus"]),
         math.log(gross(0) / gross(3)), math.log(gross(0) / gross(12)), math.log(gross(0)),
         float(segment == "empresarial"), float(segment == "pymes")]
    if system is not None:
        entry = system.get(month)
        if entry is None:
            return None
        if entry[1] > as_of:
            raise ValueError(f"System change for {month_end(month)} is not public on {as_of}")
        x = x + entry[0]
    if macro is not None:
        x = x + macro(rows[0]["available_on"])
    return x


def solve(matrix, vector):
    """Solve a small symmetric positive definite system by Gaussian elimination with pivoting."""
    n = len(vector)
    a = [list(row) + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        if a[col][col] == 0:
            raise ValueError("Singular system")
        for r in range(col + 1, n):
            factor = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= factor * a[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (a[r][n] - sum(a[r][c] * x[c] for c in range(r + 1, n))) / a[r][r]
    return x


class Moments:
    """Weighted sums over one or more origin months: S = sum w z z', b = sum w z y, c = sum w y².

    z = [1, x]. Within each origin month the weights are gross-balance shares and sum
    to one, so `months` is also the total weight.
    """

    def __init__(self, size):
        self.s = [[0.0] * size for _ in range(size)]
        self.b = [0.0] * size
        self.c = 0.0
        self.months = 0

    def add_month(self, pairs):
        total = sum(p["weight"] for p in pairs)
        for p in pairs:
            w = p["weight"] / total
            z = [1.0, *p["x"]]
            for i, zi in enumerate(z):
                self.b[i] += w * zi * p["y"]
                row = self.s[i]
                for j, zj in enumerate(z):
                    row[j] += w * zi * zj
            self.c += w * p["y"] ** 2
        self.months += 1

    def __add__(self, other):
        out = Moments(len(self.b))
        out.s = [[a + b for a, b in zip(r1, r2)] for r1, r2 in zip(self.s, other.s)]
        out.b = [a + b for a, b in zip(self.b, other.b)]
        out.c = self.c + other.c
        out.months = self.months + other.months
        return out


def total(moments_by_month, months):
    size = len(next(iter(moments_by_month.values())).b)
    out = Moments(size)
    for m in months:
        out = out + moments_by_month[m]
    return out


def standardizer(m):
    """Matrix A with A z = [1, (x - mean) / sd], from the weighted moments of the fitting months."""
    size = len(m.b)
    mean = [m.s[0][j] / m.months for j in range(size)]
    sd = [math.sqrt(max(m.s[j][j] / m.months - mean[j] ** 2, 0.0)) or 1.0 for j in range(size)]
    a = [[0.0] * size for _ in range(size)]
    a[0][0] = 1.0
    for j in range(1, size):
        a[j][0] = -mean[j] / sd[j]
        a[j][j] = 1 / sd[j]
    return a


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def _transpose(a):
    return [list(col) for col in zip(*a)]


def transformed(m, a):
    """Standardized moments: A S A' and A b."""
    return _matmul(_matmul(a, m.s), _transpose(a)), [sum(r[k] * m.b[k] for k in range(len(m.b))) for r in a]


def fit(m, a, penalty):
    """Coefficients on standardized z for loss (1/M) sum_months sum w (y - beta'Az)² + penalty |beta|²."""
    size = len(m.b)
    if math.isinf(penalty):
        return [0.0] * size
    s, b = transformed(m, a)
    lhs = [[s[i][j] / m.months + (penalty if i == j else 0.0) for j in range(size)] for i in range(size)]
    return solve(lhs, [v / m.months for v in b])


def loss(m, a, beta):
    """Weighted squared error of beta on the pairs summarized by m, per origin month."""
    s, b = transformed(m, a)
    quad = sum(beta[i] * s[i][j] * beta[j] for i in range(len(beta)) for j in range(len(beta)))
    return (m.c - 2 * sum(x * y for x, y in zip(beta, b)) + quad) / m.months


def predict(beta, a, x):
    z = [1.0, *x]
    return sum(beta[i] * sum(a[i][k] * z[k] for k in range(len(z))) for i in range(len(beta)))


def training_pairs(table, horizon, panel, system=None, macro=None):
    """Labelled pairs with complete features, grouped by origin month. Features are dated at the origin."""
    index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r for r in table}
    by_month = defaultdict(list)
    for r in table:
        if not r["valid_balance"] or r["target_status"] != "observed":
            continue
        if panel == "balanced" and not r["balanced_panel"]:
            continue
        month = month_index(r["month_end"])
        x = features(index, r["bank_code"], r["segment_code"], month, r["available_on"], system, macro)
        if x is None:
            continue
        y = 100 * (float(r["target_ratio_residual"]) - float(r["ratio_residual"]))
        by_month[month].append({"x": x, "y": y, "weight": float(r["gross_cop"])})
    return index, dict(by_month)


def validation_split(months, horizon):
    """Use the last twelve eligible origins for validation and purge unmatured fit labels."""
    validation = months[-VALIDATION_MONTHS:]
    fitting = [m for m in months if validation and m <= validation[0] - horizon]
    if len(validation) < VALIDATION_MONTHS or len(fitting) < MIN_FIT_MONTHS:
        return [], []
    return fitting, validation


def tune_penalty(moments_by_month, fitting, validation):
    """Return the winning penalty and its fitting-only model for held-out prediction."""
    fit_m, val_m = total(moments_by_month, fitting), total(moments_by_month, validation)
    a = standardizer(fit_m)
    models = {p: fit(fit_m, a, p) for p in PENALTIES}
    best = min(PENALTIES, key=lambda p: (loss(val_m, a, models[p]), -p))
    return best, models[best], a


def choose_and_fit(moments_by_month, train_months, horizon):
    """Tune on dated validation origins, then refit on all eligible origins."""
    train_months = sorted(m for m in train_months if m in moments_by_month)
    fitting, validation = validation_split(train_months, horizon)
    if not fitting:
        return math.inf, None, None
    best, _, _ = tune_penalty(moments_by_month, fitting, validation)
    all_m = total(moments_by_month, train_months)
    a = standardizer(all_m)
    return best, fit(all_m, a, best), a


def evaluate_config(rows, target, lag, panel, use_system=False, decisions=None, unscored=False,
                    macro=None, fits=None, forced_penalties=None):
    """Ridge and carry-forward pairs by decision date for one configuration.

    With use_system, the two system-wide changes are added to the features.
    `decisions` restricts the dates (default: every decision month); each date is fit independently.
    `unscored` also forecasts origins whose target is not yet observed (see baseline.scored_pairs).
    `macro` (from macro.feature_function) appends the two macroeconomic features, and a
    `fits` list receives (date, penalty, coefficients) for every fitted date.
    `forced_penalties` ({date: penalty}) replaces the tuned penalty on those dates and refits with it
    on the same training months: a diagnostic, not a forecast anyone could have made.
    """
    horizon = lag + TARGETS[target]
    table, _ = build(rows, lag, horizon)
    system = system_changes(table) if use_system else None
    index, pairs_by_month = training_pairs(table, horizon, panel, system, macro)
    moments_by_month = {}
    for month, pairs in pairs_by_month.items():
        m = Moments(len(FEATURES) + 1 + (len(SYSTEM_FEATURES) if use_system else 0)
                    + (MACRO_SIZE if macro is not None else 0))
        m.add_month(pairs)
        moments_by_month[month] = m
    ridge_by_date, carry_by_date, penalties, fallbacks, short_history = {}, {}, [], 0, 0
    last = None
    for d in decision_months(rows) if decisions is None else decisions:
        train, _ = split(table, d, lag)
        train_months = {month_index(r["month_end"]) for r in train}
        penalty, beta, a = choose_and_fit(moments_by_month, train_months, horizon)
        if forced_penalties is not None and d in forced_penalties and beta is not None:
            penalty = forced_penalties[d]
            all_m = total(moments_by_month, sorted(m for m in train_months if m in moments_by_month))
            a = standardizer(all_m)
            beta = fit(all_m, a, penalty)
        if beta is None:
            short_history += 1
        else:
            penalties.append(penalty)
        as_of = month_end(d)
        carry = [p for p in scored_pairs(table, d, lag, unscored) if panel == "full" or p["balanced_panel"]]
        ridge = []
        for p in carry:
            x = features(index, p["bank_code"], SEGMENT_CODES[p["segment"]],
                         month_index(p["origin_month_end"]), as_of, system, macro)
            change = 0.0
            if x is None:
                fallbacks += 1
            elif beta is not None:
                change = predict(beta, a, x)
            prediction = min(max(p["prediction_pp"] + change, 0.0), 100.0)
            # Shift carry-forward's own error so an unchanged prediction gives an identical error.
            error = None if p["error_pp"] is None else p["error_pp"] + (prediction - p["prediction_pp"])
            ridge.append({**p, "prediction_pp": prediction, "error_pp": error})
        ridge_by_date[d], carry_by_date[d] = ridge, carry
        if beta is not None:
            last = (d, penalty, beta)
            if fits is not None:
                fits.append((d, penalty, beta))
    return ridge_by_date, carry_by_date, penalties, fallbacks, short_history, last


def paired(ridge_by_date, carry_by_date):
    """Per-date exposure MSE of ridge minus carry-forward, over dates with scored pairs."""
    diffs = []
    for d, ridge in ridge_by_date.items():
        if not ridge:
            continue
        total_w = sum(p["weight_gross_cop"] for p in ridge)

        def mse(pairs):
            return sum(p["weight_gross_cop"] / total_w * p["error_pp"] ** 2 for p in pairs)
        diffs.append(mse(ridge) - mse(carry_by_date[d]))
    if not diffs:
        return None                                  # same convention as baseline.score
    diffs.sort()
    n = len(diffs)
    median = diffs[n // 2] if n % 2 else (diffs[n // 2 - 1] + diffs[n // 2]) / 2
    return {"dates": n,
            "mean_exposure_mse_difference_pp2": round(sum(diffs) / n, DIGITS) + 0.0,   # no -0.0
            "median_exposure_mse_difference_pp2": round(median, DIGITS) + 0.0,
            "share_of_dates_ridge_better": round(sum(x < 0 for x in diffs) / n, DIGITS),
            "share_of_dates_tied": round(sum(x == 0 for x in diffs) / n, DIGITS)}


def evaluate(rows):
    results, comparisons, diagnostics = [], [], []
    for target in TARGETS:
        for lag in LAGS:
            for panel in PANELS:
                ridge, carry, penalties, fallbacks, short, last = evaluate_config(rows, target, lag, panel)
                for segment in ("all", *SEGMENTS.values()):
                    def pick(by_date):
                        return {d: [p for p in pairs if segment in ("all", p["segment"])]
                                for d, pairs in by_date.items()}
                    common = {"target": target, "lag_months": lag, "panel": panel, "segment": segment}
                    results.append({**common, "model": "ridge", **score(pick(ridge), attribution=False)})
                    results.append({**common, "model": "carry_forward",
                                    **score(pick(carry), attribution=False)})
                    comparisons.append({**common, **(paired(pick(ridge), pick(carry)) or {"dates": 0})})
                counts = defaultdict(int)
                for p in penalties:
                    counts["carry_forward" if math.isinf(p) else repr(p)] += 1
                diagnostics.append({
                    "target": target, "lag_months": lag, "panel": panel,
                    "dates_with_too_little_history": short,
                    "penalty_choices": dict(sorted(counts.items())),
                    "pairs_without_complete_features": fallbacks,
                    "last_fit": None if last is None else {
                        "decision_date": month_end(last[0]).isoformat(),
                        "penalty": "carry_forward" if math.isinf(last[1]) else last[1],
                        "standardized_coefficients": dict(zip(("intercept", *FEATURES),
                                                              (round(b, DIGITS) for b in last[2])))},
                })
    return {"model": "ridge", "baseline": "carry_forward", "primary_target": PRIMARY,
            "features": list(FEATURES), "penalties": [repr(p) for p in PENALTIES],
            "error_sign": "prediction minus outcome, percentage points",
            "results": results, "paired_with_carry_forward": comparisons, "diagnostics": diagnostics}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    report = evaluate(load_snapshot(args.snapshot))
    report["snapshot_sha256"] = Path(args.snapshot.name.removesuffix(".gz")).stem
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
