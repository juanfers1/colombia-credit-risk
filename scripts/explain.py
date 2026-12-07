"""Spanish explanations of a solved scenario, with citations to dated public sources.

`explain` turns the output of `scenario.run` into a short text for a credit
committee. Every number it writes is a value of that output, rounded for
display, so the faithfulness check in scripts/assistant_eval.py can verify it.
The body carries no source identifiers or retrieval dates; those go in the
structured citations, which `render` appends under "Fuentes". Each citation
quotes a passage from a source pinned in docs/sources-2026-12-07.json.
See docs/learning/11-spanish-assistant.md.
"""

import json
from pathlib import Path

if __package__:
    from .scenario import number, spanish_date
else:
    from scenario import number, spanish_date

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "docs/sources-2026-12-07.json"
SEGMENT = {"19": "corporativo", "20": "empresarial", "21": "pymes"}
MODEL = {"carry_forward": "carry-forward", "ridge": "ridge", "boosting": "boosting", "gross_only": "gross only",
         "selected": "el selector", "buffer_expanding_q0.5": "el colchón de la mediana",
         "buffer_expanding_q0.75": "el colchón del cuantil p75", "buffer_expanding_q0.9": "el colchón del cuantil p90",
         "buffer_recent_q0.5": "el colchón reciente de la mediana",
         "buffer_recent_q0.75": "el colchón reciente del cuantil p75",
         "buffer_recent_q0.9": "el colchón reciente del cuantil p90"}
SCOPE = {"matched": "tasas sin sobregiros ni tarjetas de crédito empresariales",
         "all_products": "tasas con todos los productos, incluidos sobregiros y tarjetas empresariales"}
# What each pinned source supports, and the passage quoted from its published title or description.
PASSAGES = {
    "w9zh-vetq": ("title", "Tasas de interés activas por tipo de crédito – Histórico"),
    "rvii-eis8": ("description", "Presenta el saldo mensual de cartera por Entidad, modalidad, producto, altura de "
                                 "mora y calificación de riesgo"),
    "mxk5-ce6w": ("title", "Información financiera con fines de supervisión – CUIF por moneda Entidades vigiladas"),
    "axk9-g2nh": ("title", "Tasas de interés de captación y operaciones del mercado monetario."),
}


def pct(v, d=2):
    return f"{number(v, d)} %"


def pp(v, d=3):
    return f"{number(v, d)} pp"


def share(v):
    text = number(v, 1)
    return f"{text[:-2] if text.endswith(',0') else text} %"


def listed(items):
    return items[0] if len(items) == 1 else " y ".join([", ".join(items[:-1]), items[-1]])


def capital(text):
    return text[:1].upper() + text[1:]


def mix(shares):
    return listed([f"{share(v)} {SEGMENT[s]}" for s, v in shares.items() if round(v, 1) > 0])


def cap_text(result, version):
    s = result["scenario"]
    if s["cap_quantile"]:
        return f"el límite de mora del percentil {int(round(float(s['cap_quantile']) * 100))} ({pct(version['cap_pct'])})"
    return f"un límite de mora de {pct(version['cap_pct'])}"


def margins_text(margins):
    return ", ".join(f"{SEGMENT[s]} {pp(v)}" for s, v in margins.items())


def plan_text(plan):
    name = capital(MODEL[plan["model"]])
    if not plan["feasible"]:
        return f"{name}: ningún segmento cabe bajo el límite con su pronóstico."
    text = f"{name}: {mix(plan['shares_pct'])}; margen estimado de {pp(plan['margin_pp'])} por trimestre"
    if plan["cap_binds"]:
        text += f"; límite activo, con precio sombra de {pp(plan['shadow_price_pp_per_pp'], 4)} por punto de mora."
    else:
        text += (f". El límite no está activo: la mora pronosticada de la asignación es "
                 f"{pct(plan['forecast_arrears_pct'])}, por debajo del límite.")
    return text


def outcome_text(plan):
    if "realized_arrears_pct" not in plan:
        return ""
    where = (f"por encima del límite en {pp(plan['excess_pp'])}" if plan["breach"]
             else f"por debajo del límite en {pp(-plan['excess_pp'])}" if plan["excess_pp"] < 0 else "justo en el límite")
    return f" La mora observada de esa asignación fue {pct(plan['realized_arrears_pct'])}, {where}."


def heading(result, version, scope=True):
    s = result["scenario"]
    who = "el sistema" if s["scope"] == "system" else "Bancolombia"
    rates = f" y {SCOPE[version['product_scope']]}" if scope else ""
    return f"Decisión del {spanish_date(result['decision'])}, para {who}, con {cap_text(result, version)}{rates}."


def allocation(result, with_outcome):
    v = next(iter(result["versions"].values()))
    lines = [heading(result, v), f"Márgenes estimados por trimestre: {margins_text(v['margins_pp'])}."]
    if any(p.get("cap_binds") for p in v["plans"]):
        lines.append("Cuando el límite está activo, su precio sombra es el margen que se pierde, en el margen, "
                     "por exigir un punto menos de mora.")
    if with_outcome and v["realized_pct"]:
        lines.append("Mora observada tres meses después: " + ", ".join(
            f"{SEGMENT[s]} {pct(x)}" for s, x in v["realized_pct"].items()) + ".")
    for plan in v["plans"]:
        lines.append(plan_text(plan) + (outcome_text(plan) if with_outcome else ""))
    return lines


def changed(a, b):
    return any(abs(a["shares_pct"][s] - b["shares_pct"][s]) > 1e-4 for s in a["shares_pct"])


def why_changed(result):
    before, after = result["versions"]["all_products"], result["versions"]["matched"]
    lines = [heading(result, after, scope=False)]
    lines.append(f"Al excluir los sobregiros y las tarjetas empresariales del cálculo de las tasas, los márgenes "
                 f"estimados por trimestre pasaron de {margins_text(before['margins_pp'])} a "
                 f"{margins_text(after['margins_pp'])}.")
    top = lambda m: max(m, key=m.get)
    hi, lo = top(after["margins_pp"]), top(before["margins_pp"])
    if hi != lo:
        gap = after["margin_gaps_pp"].get(f"{hi}-{lo}", after["margin_gaps_pp"].get(f"{lo}-{hi}"))
        lines.append(f"El segmento de mayor margen pasó de {SEGMENT[lo]} a {SEGMENT[hi]}: ahora {SEGMENT[hi]} "
                     f"gana {pp(abs(gap))} más que {SEGMENT[lo]} por trimestre.")
    if result["same_forecasts_and_cap"]:
        lines.append(f"El pronóstico de mora y {cap_text(result, after)} son los mismos en ambos cálculos, así que "
                     "cualquier cambio en la asignación viene de los márgenes.")
    same = []
    for a, b in zip(before["plans"], after["plans"]):
        if not (a["feasible"] and b["feasible"]) or not changed(a, b):
            same.append(MODEL[a["model"]])
            continue
        text = (f"{capital(MODEL[a['model']])} pasó de asignar {mix(a['shares_pct'])} a asignar {mix(b['shares_pct'])}; "
                f"su margen estimado pasó de {pp(a['margin_pp'])} a {pp(b['margin_pp'])}.")
        if "realized_arrears_pct" in a:
            state = lambda p: (f"un exceso de {pp(p['excess_pp'])} sobre el límite" if p["breach"]
                               else "ningún exceso sobre el límite")
            text += (f" Con la mora observada tres meses después, pasó de {state(a)} a {state(b)}.")
        lines.append(text)
    if same:
        if len(same) == len(before["plans"]):
            lines.append(f"Ninguna asignación cambió ({listed(same)}).")
        else:
            lines.append(f"La asignación no cambió para {listed(same)}.")
    return lines


def citations(result):
    s = result["scenario"]
    used = ["w9zh-vetq", "rvii-eis8", "axk9-g2nh" if s["funding"] == "marginal_cdt" else "mxk5-ce6w"]
    if s["funding"] == "marginal_cdt":
        used.append("mxk5-ce6w")                     # expected loss still comes from the CUIF
    sources = json.loads(SOURCES.read_text())
    return [{"source": k, "field": PASSAGES[k][0], "passage": PASSAGES[k][1], "publisher": sources[k]["publisher"],
             "url": sources[k]["url"], "retrieved_utc": sources[k]["retrieved_utc"]} for k in used]


def explain(result):
    intent = result["scenario"]["intent"]
    lines = why_changed(result) if intent == "why_changed" else allocation(result, intent == "outcome")
    return {"text": " ".join(lines), "citations": citations(result)}


def render(explanation):
    """The text a committee reads: the body, then the sources with their retrieval dates."""
    sources = "; ".join(f"«{c['passage']}», {c['publisher']}, {c['url']}, consultado el "
                        f"{spanish_date(c['retrieved_utc'])}" for c in explanation["citations"])
    return f"{explanation['text']}\n\nFuentes: {sources}."
