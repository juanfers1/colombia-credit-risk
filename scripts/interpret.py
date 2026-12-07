"""Map a Spanish committee question to a scenario, without a language model.

The rules read the decision date, the cap, the models, the bank, the product
scope, the size mapping, the funding and loss bases, and the intent
(allocation, outcome or why the allocation changed). A follow-up question
inherits every field it does not mention from the previous scenario. The
answer is `ok` with a validated scenario, `clarify` when the date is missing,
or `refuse` with a coded reason; a refusal takes precedence over a
clarification. See docs/learning/11-spanish-assistant.md.
"""

import re
import unicodedata

if __package__:
    from . import scenario as sc
else:
    import scenario as sc

MONTH = {m: i + 1 for i, m in enumerate(sc.MONTHS)}
MONTH["setiembre"] = 9
LAST_DAY = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}

OUT_OF_SCOPE = ("comprar", "vender", "invertir", "inversion", "acciones", "cripto", "bitcoin", "dolar", "credito personal",
                "prestamo para mi")
KNOWN_BANK = "bancolombia"
OTHER_BANKS = ("davivienda", "bbva", "banco de bogota", "occidente", "banco popular", "itau", "scotiabank", "colpatria",
               "av villas", "caja social", "banco agrario", "gnb", "sudameris", "pichincha", "falabella", "bancoomeva",
               "serfinanza", "mundo mujer", "banco w", "finandina", "coopcentral", "nu ", "lulo")
MODELS = (  # phrase -> model; longer phrases first
    ("colchon reciente", "buffer_recent_q0.5"), ("colchon de la mediana", "buffer_expanding_q0.5"),
    ("colchon", "buffer_expanding_q0.5"),
    ("carry-forward", "carry_forward"), ("carry forward", "carry_forward"), ("arrastre", "carry_forward"),
    ("persistencia", "carry_forward"), ("ingenuo", "carry_forward"),
    ("ridge", "ridge"), ("boosting", "boosting"), ("gross only", "gross_only"), ("solo bruto", "gross_only"),
    ("selector", "selected"), ("selected", "selected"),
)
WHY = ("por que cambio", "por que es distinta", "por que es diferente", "por que se movio", "que cambio en la asignacion")
OUTCOME = ("que paso", "que hubiera pasado", "que habria pasado", "se supero", "supero el limite", "incumpl",
           "resultado", "mora observada", "mora realizada", "rompio el limite")


def plain(text):
    """Lower case without accents, so rules match with or without tildes."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("–", "-")


def month_end(year, month):
    day = 29 if month == 2 and year % 4 == 0 else LAST_DAY[month]
    return f"{year:04d}-{month:02d}-{day:02d}"


def find_date(q):
    """(ISO month-end or None, a year mentioned without a month or None)."""
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", q)
    if m and 1 <= int(m.group(2)) <= 12:
        return month_end(int(m.group(3)), int(m.group(2))), None
    names = "|".join(MONTH)
    m = re.search(rf"\b({names})\s+(?:de(?:l)?\s+)?(\d{{4}})\b", q)
    if m:
        return month_end(int(m.group(2)), MONTH[m.group(1)]), None
    m = re.search(r"\b(20\d\d|19\d\d)\b", q)
    return None, (int(m.group(1)) if m else None)


def find_cap(q):
    """{'cap_quantile': ...} or {'cap_value_pct': ...} or {}."""
    m = re.search(r"\b(?:percentil|p)\s*(\d{2})\b", q)
    if m:
        return {"cap_quantile": str(int(m.group(1)) / 100), "cap_value_pct": None}
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|por ciento)", q)
    if m and "limite" in q:
        return {"cap_quantile": None, "cap_value_pct": float(m.group(1).replace(",", "."))}
    return {}


def find_models(q):
    found, rest = [], q
    for phrase, model in MODELS:
        if phrase in rest:
            rest = rest.replace(phrase, " ")
            if model not in found:
                found.append(model)
    return found


def answer(status, reason=None, scenario=None, message=None):
    return {"status": status, "reason": reason, "scenario": scenario, "message": message}


def interpret(question, inputs, context=None):
    q = plain(question)
    if any(w in q for w in OUT_OF_SCOPE):
        return answer("refuse", "fuera_de_alcance", message="El asistente explica las asignaciones simuladas del "
                      "proyecto; no da recomendaciones de inversión ni de crédito.")
    if any(b in q for b in OTHER_BANKS) or (re.search(r"\bbanco\b", q) and KNOWN_BANK not in q
                                            and "banco de la republica" not in q):
        return answer("refuse", "banco_no_calculado", message="Solo hay cálculos para el sistema y para Bancolombia.")
    decision, year = find_date(q)
    first, last = inputs.decisions[0], inputs.decisions[-1]
    if decision is None and year is not None and not int(first[:4]) <= year <= int(last[:4]):
        return answer("refuse", "fecha_fuera_de_rango", message=f"Las decisiones calibradas son los cierres de mes "
                      f"del {sc.spanish_date(first)} al {sc.spanish_date(last)}.")
    s = dict(context) if context else {}
    if decision is not None:
        s["decision"] = decision
    elif "decision" not in s:
        return answer("clarify", "falta_fecha", message=f"¿Para qué cierre de mes? Las decisiones calibradas van del "
                      f"{sc.spanish_date(first)} al {sc.spanish_date(last)}.")
    if any(w in q for w in WHY):
        s["intent"] = "why_changed"
    elif any(w in q for w in OUTCOME):
        s["intent"] = "outcome"
    elif not context:
        s["intent"] = "allocation"
    if KNOWN_BANK in q:
        s["scope"] = "bank_" + sc.al.BANK
    elif "sistema" in q:
        s["scope"] = "system"
    s.update(find_cap(q))
    models = find_models(q)
    if models:
        s["models"] = models
    if "todos los productos" in q or re.search(r"\b(con|incluid[oa]s?)\s+(los\s+)?sobregiros", q):
        s["product_scope"] = "all_products"
    elif "sin sobregiros" in q:
        s["product_scope"] = "matched"
    if "tipo de credito" in q:
        s["mapping"] = "by_credit_type"
    if "costo marginal" in q or re.search(r"\bcdt\b", q):
        s["funding"] = "marginal_cdt"
    elif "costo promedio" in q:
        s["funding"] = "average_cuif"
    if "escalad" in q:
        s["loss"] = "performing_arrears_scaled"
    elif "todas las provisiones" in q or "provision total" in q:
        s["loss"] = "all_allowance"
    scenario = sc.normalize(s)
    try:
        sc.validate(scenario, inputs)
    except sc.Refusal as r:
        return answer("refuse", r.code, scenario, r.message)
    return answer("ok", scenario=scenario)
