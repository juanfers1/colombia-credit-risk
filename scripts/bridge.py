"""Can Formato 88's size-free rates stand in for the size-based margins? A bridge test on 2022+ data.

Formato 88 (2002-2022) reports commercial rates by credit type without company size,
and outside the commercial modality it reports overdrafts and business cards, which
the current format puts inside "Comercial ordinario". On the current data this module
rebuilds lesson 7's margins three ways and re-solves the recorded plans of lessons 8-9
(same forecasts, caps, funding and expected loss):

- current:   by company size, all products (lesson 7);
- matched:   by company size, without overdrafts and business cards (Formato 88's scope);
- size_free: corporativo at the preferential rate, empresarial and pymes at the ordinary
             rate, without overdrafts and business cards (what Formato 88 can provide).

It counts how often plans and breaches change, applies the criterion fixed in HANDOFF.md,
and compares the two sources month by month around the July 2022 format change.
See docs/learning/10-bridging-sources.md.
"""

import argparse
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

if __package__:
    from . import calibration as cal
    from .allocation import BANK, PLAN, TOLERANCE, bank_margins
    from .bridge_fetch import OUTSIDE_F88
    from .bridge_fetch import load as load_bridge
else:
    import calibration as cal
    from allocation import BANK, PLAN, TOLERANCE, bank_margins
    from bridge_fetch import OUTSIDE_F88
    from bridge_fetch import load as load_bridge

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "docs/calibration-2026-12-05.json"
ALLOCATIONS = ROOT / "docs/allocations-2026-12-07.json"
OVERDRAFT, CARD = OUTSIDE_F88                  # reported under Formato 88's unit 12, not 11
PREFERENTIAL, ORDINARY = "Comercial preferencial o corporativo", "Comercial ordinario"
POLICIES = ("carry_forward", "boosting", "buffer_expanding_q0.5")
BOUND = "perfect_foresight"
VARIANTS = ("current", "matched", "size_free")
COMPARISONS = (("size_free", "matched"), ("matched", "current"), ("size_free", "current"))
BREACH_CHANGE_LIMIT = 5                          # criterion (a): of 135 date-policy pairs
SHARE_TOLERANCE = Decimal("1e-6")


def segments_of(row, mapping):
    """Segments a lending-rate row counts toward; empty if it carries no firm size (by_size only)."""
    if mapping == "by_size":
        size = row["tama_o_de_empresa"]
        return (cal.SIZE[size],) if size in cal.SIZE else ()
    if mapping == "by_modality":                 # what Formato 88 can provide: no size
        return ("19",) if row["tipo_de_cr_dito"] == PREFERENTIAL else ("20", "21")
    raise ValueError(mapping)


def rates(rows, mapping, minus=(), bank=None):
    """{(month, segment): (amount-weighted effective annual rate in %, amount)} from `rows` with the
    disbursements in `minus` (a subset of the same cells) taken out."""
    product, amount = defaultdict(Decimal), defaultdict(Decimal)
    for sign, part in ((1, rows), (-1, minus)):
        for r in part:
            if bank is not None and str(r["codigo_entidad"]) != bank:
                continue
            for s in segments_of(r, mapping):
                key = (cal.index(r["fecha_corte"]), s)
                product[key] += sign * Decimal(r["rate_x_amount"])
                amount[key] += sign * Decimal(r["amount"])
    if any(a < 0 for a in amount.values()):
        raise ValueError("More disbursements removed than reported; the two fetches disagree")
    return {k: (product[k] / amount[k], amount[k]) for k in amount if amount[k] > 0}


def margins(series, d, funding, loss):
    """Lesson 7's three-month margin in pp from a rate series, funding (% E.A.) and annual loss (%)."""
    window = cal.window(d, cal.LAGS["lending_rates"])
    lending = {s: cal.window_rate({k[0]: v for k, v in series.items() if k[1] == s}, window) for s in cal.SEGMENTS}
    if any(v is None for v in lending.values()):
        return None
    return {s: cal.quarterly(lending[s]) - cal.quarterly(funding) - loss / 4 for s in cal.SEGMENTS}


def variant_margins(outside, calibration_snapshot, dates, bank=None):
    """{variant: {decision: margins}} for the system (bank None) or one bank."""
    banks = cal.cuif_series(cal.cuif_values(calibration_snapshot["cuif"]["rows"], cal.ACCOUNTS))
    totals = calibration_snapshot["lending_rates"]["rows"]
    series = {"matched": rates(totals, "by_size", outside, bank),
              "size_free": rates(totals, "by_modality", outside, bank)}
    out = {v: {} for v in VARIANTS}
    for d in dates:
        t = d - cal.LAGS["cuif"]
        f = cal.funding_rate(banks, t, bank=bank)
        el = cal.expected_loss_rate(banks, t, bank=bank)
        if bank is None:
            out["current"][d] = None                 # filled from the calibration report by the caller
        else:
            out["current"][d] = bank_margins(banks, calibration_snapshot, d, bank)
        for v, s in series.items():
            out[v][d] = margins(s, d, f, el)
    return out


def solve_scored(margins_, forecast, realized, cap):
    plan = cal.solve(margins_, forecast, cap)
    if plan is None:
        return None
    x = plan["shares"]
    arrears = sum(x[s] * realized[s] for s in x)
    return {"shares": x, "margin_pp": plan["margin_pp"], "realized_arrears_pct": arrears,
            "breach": arrears > cap + TOLERANCE, "holds_pymes": x["21"] > 0}


def plans(record, margins_by_variant, scope):
    """Re-solve every recorded plan of the policies and the bound under each variant's margins."""
    rows = record["plans"] if scope == "system" else record["bank_plans"]
    realized = {r["decision"]: r["forecast_pct"] for r in rows if r["model"] == BOUND}
    out = []
    for r in rows:
        if r["model"] not in (*POLICIES, BOUND):
            continue
        d = cal.index(r["decision"])
        forecast = {s: Decimal(str(v)) for s, v in r["forecast_pct"].items()}
        outcome = {s: Decimal(str(v)) for s, v in realized[r["decision"]].items()}
        cap = Decimal(str(r["cap_pct"]))
        solved = {v: solve_scored(m[d], forecast, outcome, cap) for v, m in margins_by_variant.items()
                  if m.get(d) is not None}
        if len(solved) < len(VARIANTS):
            continue
        out.append({"scope": scope, "decision": r["decision"], "model": r["model"], "cap_quantile": r["cap_quantile"],
                    "recorded_shares": r["shares"], "recorded_breach": r["breach"], **solved,
                    "margins": {v: margins_by_variant[v][d] for v in VARIANTS}})
    return out


def changed(a, b):
    return any(abs(a["shares"][s] - b["shares"][s]) > SHARE_TOLERANCE for s in a["shares"])


def compare(rows):
    """Counts per comparison, scope, cap and policy: plan and breach changes, breaches and margins."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["scope"], r["cap_quantile"], r["model"]].append(r)
    out = []
    for (scope, q, model), rs in sorted(groups.items()):
        for new, base in COMPARISONS:
            out.append(cal.rounded({
                "comparison": f"{new}_vs_{base}", "scope": scope, "cap_quantile": q, "model": model,
                "dates": len(rs),
                "plan_changes": sum(changed(r[new], r[base]) for r in rs),
                "breach_changes": sum(r[new]["breach"] != r[base]["breach"] for r in rs),
                "breaches_new": sum(r[new]["breach"] for r in rs), "breaches_base": sum(r[base]["breach"] for r in rs),
                "holds_pymes_new": sum(r[new]["holds_pymes"] for r in rs),
                "holds_pymes_base": sum(r[base]["holds_pymes"] for r in rs),
                "mean_margin_new_pp": sum(r[new]["margin_pp"] for r in rs) / len(rs),
                "mean_margin_base_pp": sum(r[base]["margin_pp"] for r in rs) / len(rs),
                # What the new plan earns at the base margins, minus what the base plan earns: <= 0.
                "mean_regret_at_base_margins_pp": sum(
                    sum(r[new]["shares"][s] * r["margins"][base][s] for s in cal.SEGMENTS) - r[base]["margin_pp"]
                    for r in rs) / len(rs),
            }))
    return out


def sign(x):
    return (x > 0) - (x < 0)


def criterion(rows, comparisons):
    """The criterion fixed in HANDOFF.md for one comparison (new against base)."""
    new, base = comparisons
    primary = [r for r in rows if r["scope"] == "system" and r["cap_quantile"] == "0.75" and r["model"] in POLICIES]
    breach_changes = sum(r[new]["breach"] != r[base]["breach"] for r in primary)
    orders = []
    for scope in sorted({r["scope"] for r in rows}):
        for q in sorted({r["cap_quantile"] for r in rows}):
            count = {(v, m): sum(r[v]["breach"] for r in rows if r["scope"] == scope and r["cap_quantile"] == q
                                 and r["model"] == m) for v in (new, base) for m in POLICIES}
            pairs = [(a, b) for i, a in enumerate(POLICIES) for b in POLICIES[i + 1:]]
            same = all(sign(count[new, a] - count[new, b]) == sign(count[base, a] - count[base, b]) for a, b in pairs)
            orders.append({"scope": scope, "cap_quantile": q, "same_order": same,
                           "breaches_new": {m: count[new, m] for m in POLICIES},
                           "breaches_base": {m: count[base, m] for m in POLICIES}})
    return {"comparison": f"{new}_vs_{base}", "breach_changes_primary": breach_changes,
            "pairs_primary": len(primary), "limit": BREACH_CHANGE_LIMIT,
            "a_holds": breach_changes <= BREACH_CHANGE_LIMIT, "orders": orders,
            "b_holds": all(o["same_order"] for o in orders),
            "survives": breach_changes <= BREACH_CHANGE_LIMIT and all(o["same_order"] for o in orders)}


def monthly(rows, date_field, key, scale=1):
    """{(month 'YYYY-MM', key): (amount-weighted rate %, amount in COP)}."""
    product, amount = defaultdict(Decimal), defaultdict(Decimal)
    for r in rows:
        k = key(r)
        if k is None:
            continue
        m = r[date_field][:7]
        product[m, k] += Decimal(r["rate_x_amount"])
        amount[m, k] += Decimal(r["amount"])
    return {mk: (product[mk] / amount[mk], amount[mk] * scale) for mk in amount if amount[mk] > 0}


def f88_line(r):
    if str(r["unidad_de_captura"]) == "11":
        return {"ORDINARIO": "ordinary", "PREFERENCIAL O CORPORATIVO": "preferential"}.get(r["tipo"])
    return {"DESCUBIERTOS EN CUENTA CORRIENTE BANCARIA": "overdraft",
            "TARJETAS DE CREDITO EMPRESARIALES": "business_card"}.get(r["tipo"])


def junction(bridge, totals):
    """Monthly system rates and amounts by line, 12 months either side of the July 2022 change.
    The current ordinary line excludes overdrafts and business cards, as Formato 88's did."""
    old = monthly(bridge["formato88"]["rows"], "fechacorte", f88_line, scale=1000)    # thousands of COP
    outside = bridge["outside_f88_products"]["rows"]
    new = monthly(totals, "fecha_corte",
                  lambda r: "preferential" if r["tipo_de_cr_dito"] == PREFERENTIAL else "ordinary_all")
    new.update(monthly(outside, "fecha_corte", lambda r: {OVERDRAFT: "overdraft", CARD: "business_card"}[
        r["producto_de_cr_dito"]]))
    removed = monthly(outside, "fecha_corte", lambda r: "removed")
    for (m, line), (rate, amount) in list(new.items()):
        if line == "ordinary_all":
            r2, a2 = removed.get((m, "removed"), (Decimal(0), Decimal(0)))
            new[m, "ordinary"] = ((rate * amount - r2 * a2) / (amount - a2), amount - a2)
    out = []
    for source, series, first, last in (("formato88", old, "2021-07", "2022-06"),
                                        ("current", new, "2022-07", "2023-06")):
        for (m, line), (rate, amount) in sorted(series.items()):
            if first <= m <= last:
                out.append(cal.rounded({"source": source, "month": m, "line": line, "rate_ea_pct": rate,
                                        "amount_cop_bn": amount / 10 ** 9}))
    return out


def product_shares(bridge, totals):
    """Share of 'Comercial ordinario' disbursements that Formato 88 reported elsewhere, whole series."""
    total = sum(Decimal(r["amount"]) for r in totals if r["tipo_de_cr_dito"] == ORDINARY)
    amount = defaultdict(Decimal)
    for r in bridge["outside_f88_products"]["rows"]:
        amount[r["producto_de_cr_dito"]] += Decimal(r["amount"])
    return cal.rounded({p: a / total for p, a in amount.items()})


def evaluate(bridge, calibration_snapshot, calibration, record, bank=BANK):
    outside = bridge["outside_f88_products"]["rows"]
    totals = calibration_snapshot["lending_rates"]["rows"]
    dates = sorted({cal.index(r["decision"]) for r in record["plans"]})
    recorded = {cal.index(x["decision"]): {s: Decimal(str(v)) for s, v in x["plans"][PLAN]["margin_pp"].items()}
                for x in calibration["decisions"]}
    system = variant_margins(outside, calibration_snapshot, dates)
    system["current"] = {d: recorded[d] for d in dates}
    rows = plans(record, system, "system")
    rows += plans(record, variant_margins(outside, calibration_snapshot, dates, bank), "bank_" + bank)
    reproduced = all(not changed(r["current"], {"shares": {s: Decimal(str(v)) for s, v in r["recorded_shares"].items()}})
                     and r["current"]["breach"] == r["recorded_breach"] for r in rows)
    return {"bank": bank, "decisions": len(dates), "excluded_products": list(OUTSIDE_F88),
            "rows_updated_at": {"calibration": calibration_snapshot["lending_rates"]["rows_updated_at"],
                                "outside_f88_products": bridge["outside_f88_products"]["rows_updated_at"]},
            "policies": list(POLICIES), "recorded_plans_reproduced": reproduced,
            "criteria": [criterion(rows, c) for c in COMPARISONS],
            "comparisons": compare(rows), "junction": junction(bridge, totals),
            "ordinary_product_shares": product_shares(bridge, totals),
            "margins": cal.rounded([{"scope": r["scope"], "decision": r["decision"], **r["margins"]}
                                    for r in rows if r["model"] == "carry_forward" and r["cap_quantile"] == "0.75"]),
            "plans": cal.rounded([{k: v for k, v in r.items() if k not in ("margins", "recorded_shares")} for r in rows])}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bridge", type=Path, help="pinned bridge snapshot (scripts/bridge_fetch.py)")
    parser.add_argument("--calibration-snapshot", type=Path,
                        default=ROOT / "data/reference/calibration-17e9e8d16307.json.gz")
    args = parser.parse_args()
    report = evaluate(load_bridge(args.bridge), cal.load(args.calibration_snapshot),
                      json.loads(CALIBRATION.read_text()), json.loads(ALLOCATIONS.read_text()))
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
