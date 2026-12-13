"""Re-solve the 45 allocation decisions with a limit on how much of the book may move per month.

Lesson 9, section 9. Every plan of lessons 8 and 9 may move the whole book at every decision. Here the
plan at decision d must stay within delta of the plan at d - 1:

    maximize   sum_s m_s x_s
    subject to sum_s x_s = 1,  x >= 0,  sum_s r_s x_s <= c,  (1/2) sum_s |x_s - p_s| <= delta,

where p is the previous plan. The first plan starts from the system mix published at the first
decision (the passive mix of section 8). If no plan within delta meets the cap, the plan moves as far
toward safety as delta allows (the least forecast arrears within delta) and is marked infeasible.

delta is calibrated from public data: the monthly change of each bank's own mix across corporativo,
empresarial and pymes in the pinned Formato 453 snapshot, weighted by the bank's gross balance, over
report months public at the first decision. The median, 90th and 99th percentiles are reported;
delta = 1 allows any move and must reproduce the unrestricted plans.

Offline, from committed files:
    python3 scripts/mobility.py data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz \
        > docs/mobility-2026-12-13.json
"""

import argparse
import json
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

try:
    from scripts import calibration as cal
    from scripts import coverage as cov
    from scripts import lp
    from scripts import passive
except ImportError:  # run as a script
    import calibration as cal
    import coverage as cov
    import lp
    import passive

SEGMENTS = tuple(sorted(cal.SEGMENTS))          # ("19", "20", "21")
MODELS = ("carry_forward", "boosting", "buffer_expanding_q0.5", "buffer_expanding_q0.75",
          "buffer_expanding_q0.9", "perfect_foresight")
HORIZONS = (1, 3, 6, 12)                       # months of perfect foresight in the rolling plans
QUANTILES = (("median", Fraction(1, 2)), ("p90", Fraction(9, 10)), ("p99", Fraction(99, 100)))
LAG = 3                                         # report month d - 3 is the newest public at decision d
DIGITS = 6


def frac(x):
    return Fraction(str(x))


# ---------------------------------------------------------------- the solver

def constraints(risk, cap, previous, delta):
    """Half-planes a . y <= b in y = (x_20, x_21), with x_19 = 1 - x_20 - x_21.

    A linear form sum_s k_s x_s becomes (k_20 - k_19) x_20 + (k_21 - k_19) x_21 + k_19.
    The mobility limit sum_s |x_s - p_s| <= 2 delta holds exactly when sigma . (x - p) <= 2 delta
    for all eight sign vectors sigma, because the largest sigma . z is sum_s |z_s|.
    """
    def form(k, bound):
        return ((k[1] - k[0], k[2] - k[0]), bound - k[0])
    rows = [((Fraction(-1), Fraction(0)), Fraction(0)), ((Fraction(0), Fraction(-1)), Fraction(0)),
            ((Fraction(1), Fraction(1)), Fraction(1))]
    if risk is not None:
        rows.append(form([risk[s] for s in SEGMENTS], cap))
    if delta is not None:
        for sigma in product((-1, 1), repeat=3):
            rows.append(form(sigma, 2 * delta + sum(sg * previous[s] for sg, s in zip(sigma, SEGMENTS))))
    return rows


def vertices(rows):
    """Every point where two constraint lines cross and all constraints hold: the polygon's corners."""
    out = set()
    for ((a1, b1), c1), ((a2, b2), c2) in combinations(rows, 2):
        det = a1 * b2 - a2 * b1
        if det == 0:
            continue
        y = ((c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det)
        if all(a * y[0] + b * y[1] <= c for (a, b), c in rows):
            out.add(y)
    return [{"19": 1 - y[0] - y[1], "20": y[0], "21": y[1]} for y in out]


def solve(margin, risk, cap, previous, delta):
    """The best plan within delta of `previous` (delta None: no limit). Exact, in fractions.

    Among plans that earn the same, the least forecast arrears is chosen, as in calibration.solve.
    If no plan within delta meets the cap, returns the least-arrears plan within delta, infeasible.
    """
    value = lambda x: sum(margin[s] * x[s] for s in SEGMENTS)
    arrears = lambda x: sum(risk[s] * x[s] for s in SEGMENTS)
    corners = vertices(constraints(risk, cap, previous, delta))
    if corners:
        top = max(value(x) for x in corners)
        best = min((x for x in corners if value(x) == top), key=lambda x: (arrears(x), x["19"], x["20"]))
        return best, False
    corners = vertices(constraints(None, None, previous, delta))
    low = min(arrears(x) for x in corners)
    best = max((x for x in corners if arrears(x) == low), key=lambda x: (value(x), x["19"], x["20"]))
    return best, True


def plan_path(margins, risks, caps, previous, delta):
    """Plan several months at once: the multi-period program of lesson 9, section 10.

    Month k has shares x_k; the limit applies between consecutive months and from `previous` to the
    first. Each month's cap may be exceeded by an excess v_k >= 0. Two exact solves, lexicographic:
    first the least total excess, then the most total margin among plans with that excess.
    Returns the list of plans and the excess of each month.
    """
    T = len(margins)
    col = lambda k, j: 3 * k + j                    # j = 0: x_20, 1: x_21, 2: excess v_k
    rows = []
    for k in range(T):
        rows.append(({col(k, 0): 1, col(k, 1): 1}, 1))
        r = [risks[k][s] for s in SEGMENTS]
        rows.append(({col(k, 0): r[1] - r[0], col(k, 1): r[2] - r[0], col(k, 2): -1}, caps[k] - r[0]))
        for sigma in product((-1, 1), repeat=3):
            a, b = sigma[1] - sigma[0], sigma[2] - sigma[0]
            row = {col(k, 0): a, col(k, 1): b}
            if k == 0:
                bound = 2 * delta + sum(sg * previous[s] for sg, s in zip(sigma, SEGMENTS)) - sigma[0]
            else:
                row[col(k - 1, 0)], row[col(k - 1, 1)], bound = -a, -b, 2 * delta
            rows.append(({j: v for j, v in row.items() if v}, bound))
    least, _ = lp.maximize({col(k, 2): -1 for k in range(T)}, rows, 3 * T)
    rows.append(({col(k, 2): 1 for k in range(T)}, -least))
    objective = {}
    for k in range(T):
        m = [margins[k][s] for s in SEGMENTS]
        objective[col(k, 0)], objective[col(k, 1)] = m[1] - m[0], m[2] - m[0]
    _, y = lp.maximize(objective, rows, 3 * T)
    plans = [{"19": 1 - y[col(k, 0)] - y[col(k, 1)], "20": y[col(k, 0)], "21": y[col(k, 1)]} for k in range(T)]
    return plans, [y[col(k, 2)] for k in range(T)]


def moved(x, y):
    return sum(abs(x[s] - y[s]) for s in SEGMENTS) / 2


# ---------------------------------------------------------------- calibrating delta

def bank_mix_changes(rows, last_report):
    """(change, previous gross) for every bank and report month t <= last_report with t - 1 present.

    The change is half the L1 distance between the bank's segment mix at t and at t - 1.
    """
    gross = defaultdict(Fraction)
    for r in rows:
        if str(r["renglon"]) == "5" and str(r["unicap"]) in SEGMENTS:
            gross[r["codigo_entidad"], cal.index(r["fecha_corte"]), str(r["unicap"])] += frac(r[cal.GROSS])
    banks = defaultdict(lambda: defaultdict(dict))
    for (bank, month, s), g in gross.items():
        banks[bank][month][s] = g
    out = []
    for months in banks.values():
        for t, now in months.items():
            before = months.get(t - 1)
            if t > last_report or before is None:
                continue
            a, b = sum(before.values()), sum(now.values())
            if a <= 0 or b <= 0:
                continue
            out.append((sum(abs(now.get(s, 0) / b - before.get(s, 0) / a) for s in SEGMENTS) / 2, a))
    return out


def weighted_quantile(pairs, p):
    """The smallest value whose cumulative weight reaches p of the total."""
    pairs = sorted(pairs)
    total, running = sum(w for _, w in pairs), Fraction(0)
    for value, w in pairs:
        running += w
        if running >= p * total:
            return value
    raise ValueError("no observations")


# ---------------------------------------------------------------- the experiment

def evaluate(rows, calibration=None, allocations=None, lookahead=True):
    calibration = calibration or json.loads(passive.CALIBRATION.read_text())
    allocations = allocations or json.loads(passive.ALLOCATIONS.read_text())
    by_date = {d["decision"]: d for d in calibration["decisions"]}
    system = [p for p in allocations["plans"] if p["scope"] == "system"]
    plans = {(p["model"], p["cap_quantile"], p["decision"]): p for p in system}
    decisions = sorted({p["decision"] for p in system})
    first = cal.index(decisions[0]) - LAG
    for a, b in zip(decisions, decisions[1:]):
        assert cal.index(b) == cal.index(a) + 1, "decisions must be consecutive months"
    changes = bank_mix_changes(rows, first)
    deltas = [(name, weighted_quantile(changes, p)) for name, p in QUANTILES] + [("unbounded", None)]
    realized = {(d, q): {s: frac(v) for s, v in plans["perfect_foresight", q, d]["forecast_pct"].items()}
                for (_, q, d) in plans}
    start = {s: frac(v) for s, v in by_date[decisions[0]]["mix"].items()}

    results, paths = [], []
    for (name, delta), q, model in product(deltas, sorted({q for _, q, _ in plans}), MODELS):
        previous, rows_out = start, []
        for d in decisions:
            p = plans[model, q, d]
            margin = {s: frac(v) for s, v in by_date[d]["plans"][passive.CONFIG]["margin_pp"].items()}
            risk = {s: frac(v) for s, v in p["forecast_pct"].items()}
            cap = frac(p["cap_pct"])
            x, infeasible = solve(margin, risk, cap, previous, delta)
            outcome = sum(realized[d, q][s] * x[s] for s in SEGMENTS)
            rows_out.append({"decision": d, "shares": x, "margin_pp": sum(margin[s] * x[s] for s in SEGMENTS),
                             "realized_arrears_pct": outcome, "cap_pct": cap, "moved": moved(x, previous),
                             "breach": outcome > cap + frac(passive.TOLERANCE), "infeasible": infeasible})
            previous = x
        n = len(rows_out)
        results.append({"delta": name, "cap_quantile": q, "model": model, "decisions": n,
                        "breaches": sum(r["breach"] for r in rows_out),
                        "infeasible": sum(r["infeasible"] for r in rows_out),
                        "mean_margin_pp": sum(r["margin_pp"] for r in rows_out) / n,
                        "mean_moved": sum(r["moved"] for r in rows_out) / n,
                        "largest_moved": max(r["moved"] for r in rows_out)})
        if q == "0.75" and model in ("carry_forward", "buffer_expanding_q0.9"):
            paths.append({"delta": name, "model": model, "plans": rows_out})
    # Benchmarks that need no forecast: hold the first published mix; plan with perfect foresight over a
    # rolling window of H months (implement the first month, then re-plan), or over all 45 at once.
    fixed = []
    for q in sorted({q for _, q, _ in plans}):
        out = [sum(realized[d, q][s] * start[s] for s in SEGMENTS) > frac(plans["carry_forward", q, d]["cap_pct"])
               + frac(passive.TOLERANCE) for d in decisions]
        margin = sum(sum(frac(v) * start[s] for s, v in by_date[d]["plans"][passive.CONFIG]["margin_pp"].items())
                     for d in decisions) / len(decisions)
        fixed.append({"cap_quantile": q, "breaches": sum(out), "mean_margin_pp": margin})
    lookahead_rows = []
    for (name, delta), q in product([d for d in deltas if d[1] is not None], sorted({q for _, q, _ in plans})):
        M = [{s: frac(v) for s, v in by_date[d]["plans"][passive.CONFIG]["margin_pp"].items()} for d in decisions]
        R = [realized[d, q] for d in decisions]
        C = [frac(plans["carry_forward", q, d]["cap_pct"]) for d in decisions]
        T = len(decisions)
        for h in (HORIZONS + ("full",)) if lookahead else ():
            if h == "full":
                path, _ = plan_path(M, R, C, start, delta)
            else:
                path, previous = [], start
                for k in range(T):
                    window = range(k, min(T, k + h))
                    plan, _ = plan_path([M[i] for i in window], [R[i] for i in window], [C[i] for i in window],
                                        previous, delta)
                    path.append(plan[0])
                    previous = plan[0]
            breaches = sum(sum(R[k][s] * path[k][s] for s in SEGMENTS) > C[k] + frac(passive.TOLERANCE)
                           for k in range(T))
            lookahead_rows.append({"delta": name, "cap_quantile": q, "horizon_months": h, "breaches": breaches,
                              "mean_margin_pp": sum(sum(M[k][s] * path[k][s] for s in SEGMENTS) for k in range(T)) / T})
    return {
        "policy": "the allocation LP plus a monthly limit on the share of the book that moves",
        "margins": passive.CONFIG,
        "start": {"decision": decisions[0], "mix": start},
        "delta_calibration": {
            "measure": "half the L1 change of each bank's corporativo/empresarial/pymes mix between consecutive "
                       "report months, weighted by the previous month's gross balance (Formato 453, renglon 5)",
            "report_months": [cov.month_label(min(cal.index(r["fecha_corte"]) for r in rows)),
                              cov.month_label(first)],
            "observations": len(changes),
            "deltas": {name: d for name, d in deltas if d is not None}},
        "summary": results, "fixed_start": fixed, "perfect_foresight_lookahead": lookahead_rows, "paths": paths}


def rounded(x):
    if isinstance(x, Fraction):
        return float(round(Decimal(x.numerator) / Decimal(x.denominator), DIGITS))
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [rounded(v) for v in x]
    return x


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("snapshot", type=Path, help="pinned Formato 453 snapshot")
    args = parser.parse_args()
    print(json.dumps(rounded(evaluate(cov.load_snapshot(args.snapshot))), indent=1))


if __name__ == "__main__":
    main()
