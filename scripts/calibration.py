"""Dated inputs for the allocation model, derived offline from pinned public data.

For each decision month d and commercial segment this module gives the
lending rate, the funding cost, the expected-loss rate, the starting mix and
candidate arrears caps, each built only from data assumed public by d. The
mapping from company size to segment is an analytical decision, with an
alternative for sensitivity. So is the product scope: the primary "matched"
scope leaves out overdrafts and business credit cards, which Formato 88 kept
outside commercial credit (lesson 10); "all_products" reproduces the report
lessons 7-9 first published. See docs/learning/07-calibration.md.
"""

from collections import defaultdict
from decimal import Decimal
from pathlib import Path

if __package__:
    from .bridge_fetch import OUTSIDE_F88
    from .bridge_fetch import load as load_bridge
    from .calibration_fetch import ACCOUNTS, load
    from .coverage import CURRENT, GROSS, SEGMENTS, load_snapshot
    from .modeling_table import month_end
else:
    from bridge_fetch import OUTSIDE_F88
    from bridge_fetch import load as load_bridge
    from calibration_fetch import ACCOUNTS, load
    from coverage import CURRENT, GROSS, SEGMENTS, load_snapshot
    from modeling_table import month_end

# Months after month-end until a source is assumed public at a decision (end of month d).
LAGS = {"lending_rates": 1, "cdt_rates": 1, "cuif": 3, "f453": 3}

# Company size and credit type -> Formato 453 segment code. The SFC does not publish this map.
SIZE = {"Gran empresa": "19", "Mediana empresa": "20", "Pequeña empresa": "21", "Microempresa": "21"}
MAPPINGS = {
    # Primary: the reference model's asset-size classes (large > 15,000 SMMLV, medium 5,000-15,000, small).
    "by_size": lambda credit_type, size: SIZE[size],
    # Alternative: the preferential/corporate credit type is corporativo whatever the size.
    "by_credit_type": lambda credit_type, size: ("19" if credit_type == "Comercial preferencial o corporativo"
                                                 else "20" if size in ("Gran empresa", "Mediana empresa")
                                                 else "21"),
}


# Product scope of the lending rates. Overdrafts and business cards are revolving lines: a "disbursement"
# is a drawing, repeated month after month near the usury cap, so amount weights overcount them.
PRODUCT_SCOPES = {"matched": OUTSIDE_F88, "all_products": ()}
PRIMARY_SCOPE = "matched"
BRIDGE_SNAPSHOT = Path(__file__).resolve().parents[1] / "data/reference/bridge-5f17716a9bbb.json.gz"


def index(day):
    """Month index (year * 12 + month - 1) of an ISO date or timestamp."""
    return int(day[:4]) * 12 + int(day[5:7]) - 1


def lending_rates(rows, mapping, minus=()):
    """{(month, segment): (amount-weighted effective annual rate in %, amount)} over the banks in `rows`,
    with the disbursements in `minus` (a subset of the same cells, such as excluded products) taken out."""
    product, amount = defaultdict(Decimal), defaultdict(Decimal)
    for sign, part in ((1, rows), (-1, minus)):
        for r in part:
            size = r["tama_o_de_empresa"]
            if size not in SIZE:
                continue                                   # "No aplica": not a firm
            key = (index(r["fecha_corte"]), MAPPINGS[mapping](r["tipo_de_cr_dito"], size))
            product[key] += sign * Decimal(r["rate_x_amount"])
            amount[key] += sign * Decimal(r["amount"])
    if any(a < 0 for a in amount.values()):
        raise ValueError("More disbursements removed than reported; the two fetches disagree")
    return {k: (product[k] / amount[k], amount[k]) for k in amount if amount[k] > 0}


def excluded_rows(snapshot, excluded, scope):
    """The disbursements a product scope leaves out, checked against the calibration snapshot's release."""
    if not PRODUCT_SCOPES[scope]:
        return ()
    if excluded is None:
        raise ValueError(f"Scope {scope!r} needs the excluded product rows (the bridge snapshot)")
    if excluded["rows_updated_at"] != snapshot["lending_rates"]["rows_updated_at"]:
        raise ValueError("Excluded products and lending-rate totals come from different releases")
    rows = [r for r in excluded["rows"] if r["producto_de_cr_dito"] in PRODUCT_SCOPES[scope]]
    if {r["producto_de_cr_dito"] for r in rows} != set(PRODUCT_SCOPES[scope]):
        raise ValueError("The excluded rows do not cover every product of the scope")
    return rows


def excluded_shares(rows, minus):
    """Share of firm commercial volume, and of Comercial ordinario's, that each excluded product had."""
    firm = [r for r in rows if r["tama_o_de_empresa"] in SIZE]
    total = sum(Decimal(r["amount"]) for r in firm)
    ordinary = sum(Decimal(r["amount"]) for r in firm if r["tipo_de_cr_dito"] == "Comercial ordinario")
    out = {}
    for product in sorted({r["producto_de_cr_dito"] for r in minus}):
        a = sum(Decimal(r["amount"]) for r in minus
                if r["producto_de_cr_dito"] == product and r["tama_o_de_empresa"] in SIZE)
        out[product] = {"of_commercial": a / total, "of_ordinario": a / ordinary}
    return out


def cdt_rates(rows):
    """{month: (amount-weighted CDT issuance rate in % effective annual, amount)} over all banks."""
    product, amount = defaultdict(Decimal), defaultdict(Decimal)
    for r in rows:
        m = index(r["month"])
        product[m] += Decimal(r["rate_x_amount"])
        amount[m] += Decimal(r["amount"])
    return {m: (product[m] / amount[m], amount[m]) for m in amount if amount[m] > 0}


def cuif_values(rows, accounts):
    """{(month, bank): {name: value}}. Exact duplicate rows collapse; conflicting ones raise."""
    out = defaultdict(dict)
    for r in rows:
        key, name = (index(r["fecha_corte"]), str(r["codigo_entidad"])), accounts[r["cuenta"]]
        value = Decimal(r["valor"])
        if out[key].get(name, value) != value:
            raise ValueError(f"Conflicting CUIF values for {key} {name}")
        out[key][name] = value
    return dict(out)


def reported(values, name, month, bank):
    """An account's value in a month the bank reported. The CUIF omits zero accounts (none of the
    interest or liability accounts used here ever appears with an explicit zero), so an account
    missing from a reported month is zero; a month the bank did not report is None."""
    cell = values.get((month, bank))
    return None if cell is None else cell.get(name, Decimal(0))


def monthly_flow(values, name, month, bank):
    """One month's flow from a year-to-date account; January's year-to-date is its own flow."""
    now = reported(values, name, month, bank)
    if now is None or month % 12 == 0:
        return now
    before = reported(values, name, month - 1, bank)
    return None if before is None else now - before


# ---------------------------------------------------------------- system series by source month

INTEREST = ("interest_deposits_ytd", "interest_bank_credit_ytd", "interest_money_market_ytd")
LIABILITIES = ("liabilities_amortized_cost", "liabilities_bank_credit")


def cuif_series(values):
    """Per bank and system: monthly interest flow, month-end interest-bearing liabilities,
    commercial gross balance and its allowance (procyclical + countercyclical)."""
    banks = defaultdict(dict)
    for (month, bank), v in values.items():
        flows = [monthly_flow(values, name, month, bank) for name in INTEREST]
        banks[bank][month] = {
            "interest": None if any(f is None for f in flows) else sum(flows),
            "liabilities": sum(v.get(name, Decimal(0)) for name in LIABILITIES),
            "gross": v.get("commercial_gross"),
            "allowance": (v.get("commercial_allowance", Decimal(0))
                          + v.get("commercial_countercyclical", Decimal(0))),
            "gross_a": v.get("commercial_gross_a"),
            "allowance_a": v.get("commercial_allowance_a"),
            "written_off": v.get("commercial_written_off")}
    return dict(banks)


def funding_rate(banks, newest, months=3, bank=None):
    """Effective annual average funding cost in % over the `months` CUIF months ending `newest`.

    (1 + F / Lbar) ** (12 / months) - 1, where F is the interest paid over the window and Lbar the
    mean of its month-end interest-bearing liabilities, summed over banks reporting every month.
    """
    window = range(newest - months + 1, newest + 1)
    flow = level = Decimal(0)
    for code, series in banks.items():
        if bank is not None and code != bank:
            continue
        cells = [series.get(m) for m in window]
        if any(c is None or c["interest"] is None or not c["liabilities"] for c in cells):
            continue
        flow += sum(c["interest"] for c in cells)
        level += sum(c["liabilities"] for c in cells) / months
    if not level:
        return None
    return 100 * ((1 + flow / level) ** Decimal(12 / months) - 1)


def expected_loss_rate(banks, month, basis="performing", bank=None):
    """12-month expected loss in % of exposure, from the reference model's allowances.

    performing: allowance on category A commercial loans over their balance, the expected loss of a
    loan that has not deteriorated, which is what a new loan starts as. all: total commercial
    allowance (procyclical + countercyclical) over gross, which also carries loans already in default.
    """
    allowance = gross = Decimal(0)
    loss, base = ("allowance_a", "gross_a") if basis == "performing" else ("allowance", "gross")
    for code, series in banks.items():
        c = series.get(month)
        if (bank is None or code == bank) and c and c[base] and c[loss] is not None:
            allowance += c[loss]
            gross += c[base]
    return 100 * allowance / gross if gross else None


def writeoff_rate(banks, month):
    """Net growth of the commercial written-off stock over the 12 months to `month`, in % of the
    commercial gross balance 12 months earlier, over banks reporting both months. Sales and
    recoveries reduce the stock, so this understates gross write-offs."""
    added = base = Decimal(0)
    for series in banks.values():
        now, before = series.get(month), series.get(month - 12)
        if now and before and now["written_off"] is not None and before["written_off"] is not None \
                and before["gross"]:
            added += now["written_off"] - before["written_off"]
            base += before["gross"]
    return 100 * added / base if base else None


def f453_system(rows):
    """{(month, segment): (gross, overdue)} summed over banks, renglon 5 of the pinned SFC snapshot."""
    out = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for r in rows:
        if str(r["renglon"]) != "5" or str(r["unicap"]) not in SEGMENTS:
            continue
        g, c = Decimal(str(r[GROSS])), Decimal(str(r[CURRENT]))
        cell = out[index(r["fecha_corte"]), str(r["unicap"])]
        cell[0] += g
        cell[1] += g - c
    return {k: tuple(v) for k, v in out.items()}


# ---------------------------------------------------------------- inputs dated at a decision

QUANTILES = ("0.5", "0.75", "0.9")
DIGITS = 6


def window(d, lag, months=3):
    """The `months` source months ending at the newest one public at decision d."""
    return range(d - lag - months + 1, d - lag + 1)


def window_rate(series, months):
    """Amount-weighted rate over several months of {(month, ...): (rate, amount)} cells."""
    cells = [series[m] for m in months if m in series]
    total = sum(a for _, a in cells)
    return sum(r * a for r, a in cells) / total if total else None


def quantile(values, q):
    """Nearest-rank quantile: the smallest value with at least a fraction q of values at or below it."""
    ordered = sorted(values)
    k = max(1, -(-int(Decimal(q) * len(ordered) * 10**6) // 10**6))      # ceil(q n) without floats
    return ordered[k - 1]


def quarterly(annual_pct):
    """A 3-month rate in % from an effective annual rate in %: (1 + i) ** (1/4) - 1."""
    return 100 * ((1 + annual_pct / 100) ** Decimal(0.25) - 1)


TIE = Decimal("1e-12")                     # pp of margin; equal margins can differ by Decimal rounding


def solve(margins, risks, cap):
    """Maximize sum x_s m_s subject to sum x_s = 1, x >= 0 and sum x_s r_s <= cap.

    With one budget and one risk row, some optimal solution uses at most two segments
    (a vertex of the feasible set), so enumerating single segments and binding pairs is exact.
    Returns shares, objective, whether the cap binds and its shadow price (objective units per
    percentage point of cap), or None when even the safest segment breaches the cap.
    """
    segments = sorted(margins)
    vertices = [({s: Decimal(1)}, None) for s in segments if risks[s] <= cap]
    for i, s in enumerate(segments):
        for t in segments[i + 1:]:
            lo, hi = (s, t) if risks[s] < risks[t] else (t, s)
            if risks[lo] < cap < risks[hi]:
                x = (cap - risks[lo]) / (risks[hi] - risks[lo])
                vertices.append(({lo: 1 - x, hi: x}, (lo, hi)))
    if not vertices:
        return None
    value = lambda v: sum(margins[s] * w for s, w in v[0].items())
    risk = lambda v: sum(risks[s] * w for s, w in v[0].items())
    top = max(value(v) for v in vertices)
    # Among plans that earn the same (to rounding), take the least risky; then the first in a fixed order.
    best = min((v for v in vertices if top - value(v) <= TIE), key=risk)
    shares, pair = best
    shadow = Decimal(0)
    if pair is not None:
        lo, hi = pair
        shadow = (margins[hi] - margins[lo]) / (risks[hi] - risks[lo])
    return {"shares": {s: shares.get(s, Decimal(0)) for s in segments}, "margin_pp": value(best),
            "cap_binds": pair is not None, "shadow_price_pp_per_pp": shadow}


def decision_inputs(d, rates, cdt, banks, system, mappings=("by_size", "by_credit_type")):
    """Every input as of the end of month d, from months public by then (see LAGS)."""
    t = d - LAGS["cuif"]                            # newest CUIF and Formato 453 month
    gross = {s: system[t, s][0] for s in SEGMENTS}
    arrears = {s: 100 * system[t, s][1] / gross[s] for s in SEGMENTS}
    pooled = 100 * sum(system[t, s][1] for s in SEGMENTS) / sum(gross.values())
    history = [100 * sum(system[m, s][1] for s in SEGMENTS) / sum(system[m, s][0] for s in SEGMENTS)
               for m in sorted({m for m, _ in system}) if m <= t]
    performing, everything = expected_loss_rate(banks, t), expected_loss_rate(banks, t, "all")
    return {
        "decision": month_end(d).isoformat(),
        "newest_month": {"lending_rates": month_end(d - LAGS["lending_rates"]).isoformat(),
                         "cdt_rates": month_end(d - LAGS["cdt_rates"]).isoformat(),
                         "cuif": month_end(t).isoformat(), "f453": month_end(t).isoformat()},
        "lending_rate_ea_pct": {m: {s: window_rate({k[0]: v for k, v in rates[m].items() if k[1] == s},
                                                   window(d, LAGS["lending_rates"]))
                                       for s in SEGMENTS} for m in mappings},
        "funding_ea_pct": {"average_cuif": funding_rate(banks, t),
                           "marginal_cdt": window_rate(cdt, window(d, LAGS["cdt_rates"]))},
        "expected_loss_12m_pct": {
            "performing": {s: performing for s in SEGMENTS},
            "performing_arrears_scaled": {s: performing * arrears[s] / pooled for s in SEGMENTS},
            "all_allowance": {s: everything for s in SEGMENTS}},
        "realized_writeoffs_12m_pct": writeoff_rate(banks, t),
        "mix": {s: gross[s] / sum(gross.values()) for s in SEGMENTS},
        "arrears_pct": arrears,
        "pooled_arrears_pct": pooled,
        "cap_candidates_pct": {q: quantile(history, q) for q in QUANTILES},
        "history_months": len(history)}


def margins(inputs, mapping="by_size", funding="average_cuif", loss="performing"):
    """Three-month margin per peso in percentage points: quarterly lending rate minus quarterly
    funding cost minus a quarter of the 12-month expected loss."""
    f = quarterly(inputs["funding_ea_pct"][funding])
    return {s: quarterly(inputs["lending_rate_ea_pct"][mapping][s]) - f
            - inputs["expected_loss_12m_pct"][loss][s] / 4 for s in SEGMENTS}


# ---------------------------------------------------------------- report

CONFIGS = [(m, f, l) for m in MAPPINGS for f in ("average_cuif", "marginal_cdt")
           for l in ("performing", "performing_arrears_scaled", "all_allowance")]
PRIMARY = ("by_size", "average_cuif", "performing")


def rounded(value):
    if isinstance(value, dict):
        return {str(k): rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    if isinstance(value, Decimal):
        return round(float(value), DIGITS) + 0.0
    return value


def decision_months(rates):
    """Decisions whose three-month lending-rate window lies inside the pinned rate data."""
    months = {k[0] for k in rates}
    return [d for d in range(min(months) + 3, max(months) + 2)
            if all(m in months for m in range(d - 3, d))]


def evaluate(snapshot, f453_rows, scope="all_products", excluded=None):
    """The calibration report. `excluded` is the bridge snapshot's outside_f88_products part,
    needed by any scope that leaves products out."""
    minus = excluded_rows(snapshot, excluded, scope)
    rates = {m: lending_rates(snapshot["lending_rates"]["rows"], m, minus) for m in MAPPINGS}
    cdt = cdt_rates(snapshot["cdt_rates"]["rows"])
    banks = cuif_series(cuif_values(snapshot["cuif"]["rows"], ACCOUNTS))
    system = f453_system(f453_rows)
    out = []
    for d in decision_months(rates[PRIMARY[0]]):
        inputs = decision_inputs(d, rates, cdt, banks, system)
        plans = {}
        for config in CONFIGS:
            m = margins(inputs, *config)
            plans["/".join(config)] = {"margin_pp": m, **{f"cap_q{q}": solve(m, inputs["arrears_pct"], cap)
                                                          for q, cap in inputs["cap_candidates_pct"].items()}}
        out.append({**inputs, "plans": plans})
    scoped = {}
    if minus:                                  # the all-products report keeps its published form
        scoped = {"product_scope": scope, "excluded_products": list(PRODUCT_SCOPES[scope]),
                  "excluded_rows_updated_at": excluded["rows_updated_at"],
                  "excluded_volume_share": rounded(excluded_shares(snapshot["lending_rates"]["rows"], minus))}
    return {**scoped, "lags_months": LAGS, "mappings": list(MAPPINGS), "primary": "/".join(PRIMARY),
            "units": {"rates": "effective annual %, amount-weighted",
                      "margin_pp": "three-month margin per peso, percentage points",
                      "shadow_price": "margin pp per pp of arrears cap"},
            "decisions": rounded(out)}


def main():
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("calibration", type=Path)
    parser.add_argument("snapshot", type=Path, help="pinned Formato 453 snapshot")
    parser.add_argument("--products", choices=list(PRODUCT_SCOPES), default=PRIMARY_SCOPE)
    parser.add_argument("--bridge-snapshot", type=Path, default=BRIDGE_SNAPSHOT,
                        help="pinned bridge snapshot holding the excluded products")
    args = parser.parse_args()
    excluded = load_bridge(args.bridge_snapshot)["outside_f88_products"] if PRODUCT_SCOPES[args.products] else None
    report = evaluate(load(args.calibration), load_snapshot(args.snapshot), args.products, excluded)
    print(json.dumps(report, indent=1, ensure_ascii=args.products == "all_products"))


if __name__ == "__main__":
    main()
