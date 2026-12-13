"""Score the passive policy: hold the latest published system mix, without optimizing.

At each decision d the plan keeps the system's segment shares in the newest public Formato 453
report, month d - 3, as the calibration report records them (`mix`). It is valued with the same
primary margins and scored on the same realized arrears and cap as the optimized plans of
docs/allocations-matched-2026-12-07.json. It needs no forecast and no solver, so it shows how much
of the optimized plans' breaches and margin comes from moving the book. Lesson 9, section 8.

Offline, from committed files:
    python3 scripts/passive.py > docs/passive-2026-12-13.json
"""

import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = ROOT / "docs" / "calibration-matched-2026-12-07.json"
ALLOCATIONS = ROOT / "docs" / "allocations-matched-2026-12-07.json"
CONFIG = "by_size/average_cuif/performing"          # the primary margins of lessons 7-9
TOLERANCE = Decimal("1e-9")                         # pp, as in scripts/allocation.py
DIGITS = 6


def dec(x):
    return Decimal(str(x))


def distance(x, y):
    """Half the L1 distance between two mixes: the share of the book that must move."""
    return sum(abs(dec(x[s]) - dec(y[s])) for s in x) / 2


def evaluate(calibration=None, allocations=None):
    calibration = calibration or json.loads(CALIBRATION.read_text())
    allocations = allocations or json.loads(ALLOCATIONS.read_text())
    by_date = {d["decision"]: d for d in calibration["decisions"]}
    system = [p for p in allocations["plans"] if p["scope"] == "system"]
    # Perfect foresight planned with the realized ratios, so its forecast is the outcome.
    realized = {(p["decision"], p["cap_quantile"]): p["forecast_pct"] for p in system if p["model"] == "perfect_foresight"}
    carry = {(p["decision"], p["cap_quantile"]): p for p in system if p["model"] == "carry_forward"}
    rows = []
    for (decision, q), rho in sorted(realized.items()):
        c = by_date[decision]
        mix, margins, cap = c["mix"], c["plans"][CONFIG]["margin_pp"], dec(carry[decision, q]["cap_pct"])
        arrears = sum(dec(mix[s]) * dec(rho[s]) for s in mix)
        rows.append({"decision": decision, "cap_quantile": q, "mix": mix, "cap_pct": cap,
                     "margin_pp": sum(dec(mix[s]) * dec(margins[s]) for s in mix),
                     "realized_arrears_pct": arrears, "room_pp": cap - arrears,
                     "breach": arrears > cap + TOLERANCE,
                     "carry_forward_moves": distance(carry[decision, q]["shares"], mix)})
    summary = []
    for q in sorted({r["cap_quantile"] for r in rows}):
        sel = [r for r in rows if r["cap_quantile"] == q]
        summary.append({"cap_quantile": q, "decisions": len(sel), "breaches": sum(r["breach"] for r in sel),
                        "mean_margin_pp": sum(r["margin_pp"] for r in sel) / len(sel),
                        "least_room_pp": min(r["room_pp"] for r in sel),
                        "carry_forward_mean_move": sum(r["carry_forward_moves"] for r in sel) / len(sel),
                        "carry_forward_largest_move": max(r["carry_forward_moves"] for r in sel)})
    return {"policy": "latest published system mix, not optimized", "margins": CONFIG,
            "sources": [str(CALIBRATION.relative_to(ROOT)), str(ALLOCATIONS.relative_to(ROOT))],
            "first_decision": rows[0]["decision"], "last_decision": rows[-1]["decision"],
            "summary": rounded(summary), "plans": rounded(rows)}


def rounded(x):
    if isinstance(x, Decimal):
        return float(round(x, DIGITS))
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [rounded(v) for v in x]
    return x


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=1))
