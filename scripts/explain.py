"""Spanish explanations of a solved scenario, with citations to dated public sources.

`explain` turns the output of `scenario.run` into a short text for a credit
committee. Every number it writes is a value of that output, rounded for
display, so the faithfulness check in scripts/assistant_eval.py can verify it.
It also returns each number as a structured claim, keyed by version, model,
segment and field, which scripts/claims.py checks against the solver output.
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


class Writer:
    """Formats each number from its key in the solver output and records it as a claim.

    Every number the text shows is read here, never passed in, so the text and the
    claims cannot disagree. `claims` is the list scripts/claims.py checks."""

    def __init__(self, result):
        self.result, self.claims = result, []

    def value(self, version, model, segment, field, decimals):
        v = self.result["versions"][version]
        container = v if model is None else next(p for p in v["plans"] if p["model"] == model)
        value = container[field] if segment is None else container[field][segment]
        self.claims.append({"version": version, "model": model, "segment": segment, "field": field,
                            "value": value, "decimals": decimals})
        return value

    def pct(self, version, model, segment, field, d=2):
        return f"{number(self.value(version, model, segment, field, d), d)} %"

    def pp(self, version, model, segment, field, d=3, magnitude=False):
        v = self.value(version, model, segment, field, d)
        return f"{number(abs(v) if magnitude else v, d)} pp"

    def share(self, version, model, segment):
        text = number(self.value(version, model, segment, "shares_pct", 1), 1)
        return f"{text[:-2] if text.endswith(',0') else text} %"


def listed(items):
    return items[0] if len(items) == 1 else " y ".join([", ".join(items[:-1]), items[-1]])


def capital(text):
    return text[:1].upper() + text[1:]


def mix(w, version, plan):
    return listed([f"{w.share(version, plan['model'], s)} {SEGMENT[s]}"
                   for s, v in plan["shares_pct"].items() if round(v, 1) > 0])


def cap_text(w, result, version):
    s = result["scenario"]
    if s["cap_quantile"]:
        return (f"el límite de mora del percentil {int(round(float(s['cap_quantile']) * 100))} "
                f"({w.pct(version, None, None, 'cap_pct')})")
    return f"un límite de mora de {w.pct(version, None, None, 'cap_pct')}"


def margins_text(w, version, margins):
    return ", ".join(f"{SEGMENT[s]} {w.pp(version, None, s, 'margins_pp')}" for s in margins)


def plan_text(w, version, plan):
    name, m = capital(MODEL[plan["model"]]), plan["model"]
    if not plan["feasible"]:
        return f"{name}: ningún segmento cabe bajo el límite con su pronóstico."
    text = f"{name}: {mix(w, version, plan)}; margen estimado de {w.pp(version, m, None, 'margin_pp')} por trimestre"
    if plan["cap_binds"]:
        text += (f"; límite activo, con precio sombra de {w.pp(version, m, None, 'shadow_price_pp_per_pp', 4)} "
                 "por punto de mora.")
    else:
        text += (f". El límite no está activo: la mora pronosticada de la asignación es "
                 f"{w.pct(version, m, None, 'forecast_arrears_pct')}, por debajo del límite.")
    return text


def outcome_text(w, version, plan):
    if "realized_arrears_pct" not in plan:
        return ""
    m = plan["model"]
    where = (f"por encima del límite en {w.pp(version, m, None, 'excess_pp')}" if plan["breach"]
             else f"por debajo del límite en {w.pp(version, m, None, 'excess_pp', magnitude=True)}"
             if plan["excess_pp"] < 0 else "justo en el límite")
    return f" La mora observada de esa asignación fue {w.pct(version, m, None, 'realized_arrears_pct')}, {where}."


def heading(w, result, version, scope=True):
    s = result["scenario"]
    who = "el sistema" if s["scope"] == "system" else "Bancolombia"
    rates = f" y {SCOPE[version]}" if scope else ""
    return f"Decisión del {spanish_date(result['decision'])}, para {who}, con {cap_text(w, result, version)}{rates}."


def allocation(w, result, with_outcome):
    name, v = next(iter(result["versions"].items()))
    lines = [heading(w, result, name), f"Márgenes estimados por trimestre: {margins_text(w, name, v['margins_pp'])}."]
    if any(p.get("cap_binds") for p in v["plans"]):
        lines.append("Cuando el límite está activo, su precio sombra es el margen que se pierde, en el margen, "
                     "por exigir un punto menos de mora.")
    if with_outcome and v["realized_pct"]:
        lines.append("Mora observada tres meses después: " + ", ".join(
            f"{SEGMENT[s]} {w.pct(name, None, s, 'realized_pct')}" for s in v["realized_pct"]) + ".")
    for plan in v["plans"]:
        lines.append(plan_text(w, name, plan) + (outcome_text(w, name, plan) if with_outcome else ""))
    return lines


def changed(a, b):
    return any(abs(a["shares_pct"][s] - b["shares_pct"][s]) > 1e-4 for s in a["shares_pct"])


def why_changed(w, result):
    before, after = result["versions"]["all_products"], result["versions"]["matched"]
    lines = [heading(w, result, "matched", scope=False)]
    lines.append(f"Al excluir los sobregiros y las tarjetas empresariales del cálculo de las tasas, los márgenes "
                 f"estimados por trimestre pasaron de {margins_text(w, 'all_products', before['margins_pp'])} a "
                 f"{margins_text(w, 'matched', after['margins_pp'])}.")
    top = lambda m: max(m, key=m.get)
    hi, lo = top(after["margins_pp"]), top(before["margins_pp"])
    if hi != lo:
        key = f"{hi}-{lo}" if f"{hi}-{lo}" in after["margin_gaps_pp"] else f"{lo}-{hi}"
        lines.append(f"El segmento de mayor margen pasó de {SEGMENT[lo]} a {SEGMENT[hi]}: ahora {SEGMENT[hi]} "
                     f"gana {w.pp('matched', None, key, 'margin_gaps_pp', magnitude=True)} más que {SEGMENT[lo]} "
                     "por trimestre.")
    if result["same_forecasts_and_cap"]:
        lines.append(f"El pronóstico de mora y {cap_text(w, result, 'matched')} son los mismos en ambos cálculos, así "
                     "que cualquier cambio en la asignación viene de los márgenes.")
    same = []
    for a, b in zip(before["plans"], after["plans"]):
        if not (a["feasible"] and b["feasible"]) or not changed(a, b):
            same.append(MODEL[a["model"]])
            continue
        m = a["model"]
        text = (f"{capital(MODEL[m])} pasó de asignar {mix(w, 'all_products', a)} a asignar {mix(w, 'matched', b)}; "
                f"su margen estimado pasó de {w.pp('all_products', m, None, 'margin_pp')} a "
                f"{w.pp('matched', m, None, 'margin_pp')}.")
        if "realized_arrears_pct" in a:
            state = lambda version, p: (f"un exceso de {w.pp(version, m, None, 'excess_pp')} sobre el límite"
                                        if p["breach"] else "ningún exceso sobre el límite")
            text += (f" Con la mora observada tres meses después, pasó de {state('all_products', a)} a "
                     f"{state('matched', b)}.")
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
    """The text, its citations, and a claim for every number the text shows (scripts/claims.py)."""
    intent = result["scenario"]["intent"]
    w = Writer(result)
    lines = why_changed(w, result) if intent == "why_changed" else allocation(w, result, intent == "outcome")
    return {"text": " ".join(lines), "citations": citations(result), "claims": w.claims}


def render(explanation):
    """The text a committee reads: the body, then the sources with their retrieval dates."""
    sources = "; ".join(f"«{c['passage']}», {c['publisher']}, {c['url']}, consultado el "
                        f"{spanish_date(c['retrieved_utc'])}" for c in explanation["citations"])
    return f"{explanation['text']}\n\nFuentes: {sources}."
