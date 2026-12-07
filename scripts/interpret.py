"""Map a Spanish committee question to a scenario, without a language model.

The rules read the decision date, the cap, the models, the bank, the product
scope, the size mapping, the funding and loss bases, and the intent
(allocation, outcome or why the allocation changed). A follow-up question
inherits every field it does not mention from the previous scenario.

A field the question does not mention takes its default (or the previous
scenario's value). A choice the question states but the rules cannot read
exactly is never replaced by a default: it is refused (an unavailable model
or option, a cap out of range) or sent back as a clarification (a year
without a month, a date that is not a month-end, two dates, two caps, a
percentage that is not clearly the cap). The answer is `ok` with a validated
scenario, `clarify`, or `refuse` with a coded reason; a refusal takes
precedence over a clarification. See docs/learning/11-spanish-assistant.md.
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
BUFFER = re.compile(  # a buffer and its own quantile; read before the cap so its percentile is not taken as the cap
    r"\bcolchon(?:es)?(\s+reciente)?(?:\s+(?:de\s+la\s+mediana|(?:del?\s+)?(?:la\s+)?"
    r"(?:(?:percentil|cuantil)\s*(?:p\s*)?|p\s*)(\d{1,3})))?(\s+reciente)?\b")
QUANTILE = r"\b(?:(?:percentil|cuantil)\s*(?:p\s*)?|p\s*)(\d{1,3})\b"   # "percentil 90", "cuantil p90", "p90"
# A cap value: an optional sign (a dash of any kind, or "menos" not followed by "de"), the number, an optional
# "negativo". A comparison ("menos de 4,8 %", "más de 4,8 %") does not state a cap, so it is asked about.
CAP_VALUE = re.compile(r"(?<![\w.,])(?:(-|menos(?!\s+de\b))\s*)?(\d+(?:[.,]\d+)?)\s*(?:%|por\s+ciento)"
                       r"(\s+negativ[oa])?")
COMPARISON = re.compile(r"\b(?:(?:menos|mas)\s+(?:de|que)|(?:menor|mayor|inferior|superior)\s+(?:a|al|que)|"
                        r"(?:por\s+)?(?:debajo|encima)\s+del?|al\s+menos|como\s+(?:minimo|maximo))\s+(?:un\s+|el\s+)?(?=\d)")
MODELS = (  # phrase -> model; longer phrases first
    ("carry-forward", "carry_forward"), ("carry forward", "carry_forward"), ("arrastre", "carry_forward"),
    ("persistencia", "carry_forward"), ("ingenuo", "carry_forward"),
    ("ridge", "ridge"), ("boosting", "boosting"), ("gross only", "gross_only"), ("solo bruto", "gross_only"),
    ("selector", "selected"), ("selected", "selected"),
)
UNAVAILABLE_MODELS = ("arima", "sarima", "garch", "lstm", "red neuronal", "redes neuronales", "random forest",
                      "bosque aleatorio", "xgboost", "lightgbm", "catboost", "prophet", "regresion logistica",
                      "regresion lineal", "promedio movil", "media movil", "suavizamiento", "holt", "var ", "vecm",
                      "montecarlo", "monte carlo", "markov", "bayes")
MODEL_NAME = re.compile(r"\b(?:modelo|pronostico|metodo)\s+(?:de\s+|del\s+)?([a-z][\w-]*)")
NOT_A_NAME = {"en", "para", "de", "del", "el", "la", "los", "las", "que", "con", "y", "o", "a", "al", "se", "si", "su",
              "sus", "es", "era", "fue", "sugeria", "sugiere", "sugirio", "recomendaba", "recomienda", "asignaba",
              "asigna", "daba", "da", "habria", "hubiera", "tenia", "tiene", "estaba", "esta", "mas", "menos", "mejor",
              "peor", "usado", "usa", "elegido", "elegia", "seleccionado", "por", "sin", "como", "cuando", "segun",
              "frente", "contra", "ni", "pero", "mora", "anterior", "actual", "base", "primario", "principal"}
FIELD_CUES = (  # (cue, recognised options, field) - a cue with none of its options is a choice we cannot read
    ("mapeo", ("tipo de credito", "por tamano", "tamano de empresa"), "el mapeo de segmentos"),
    ("fondeo", ("costo marginal", "cdt", "costo promedio", "cuif"), "el costo de fondeo"),
    ("perdida", ("escalad", "todas las provisiones", "provision total", "cartera vigente", "perdida esperada"),
     "la pérdida esperada"),
)
CAP_WORDS = ("limite", "tope", "mora maxima", "restriccion")
WHY = ("por que cambio", "por que es distinta", "por que es diferente", "por que se movio", "que cambio en la asignacion")
OUTCOME = ("que paso", "que hubiera pasado", "que habria pasado", "se supero", "supero el limite", "incumpl",
           "resultado", "mora observada", "mora realizada", "rompio el limite")


DASHES = str.maketrans({c: "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe63\uff0d"})


def plain(text):
    """Lower case without accents, every dash and minus sign as "-", so rules match however it was typed."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).translate(DASHES)


def month_end(year, month):
    day = 29 if month == 2 and year % 4 == 0 else LAST_DAY[month]
    return f"{year:04d}-{month:02d}-{day:02d}"


def find_dates(q):
    """(dates, years, problems): the month-ends named, the years named without a month, and dates that
    are not month-ends. A full date must be the month's last day, because decisions are month-ends."""
    dates, problems, rest = [], [], q
    names = "|".join(MONTH)
    for pattern, ymd in ((r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lambda m: (m[1], m[2], m[3])),
                         (r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", lambda m: (m[3], m[2], m[1])),
                         (rf"\b(\d{{1,2}})\s+de\s+({names})\s+(?:de(?:l)?\s+)?(\d{{4}})\b",
                          lambda m: (m[3], MONTH[m[2]], m[1]))):
        for m in re.finditer(pattern, rest):
            y, mo, d = (int(x) for x in ymd(m))
            if not 1 <= mo <= 12 or month_end(y, mo) != f"{y:04d}-{mo:02d}-{d:02d}":
                problems.append(m.group(0))
            else:
                dates.append(month_end(y, mo))
        rest = re.sub(pattern, " ", rest)
    for m in re.finditer(rf"\b({names})\s+(?:de(?:l)?\s+)?(\d{{4}})\b", rest):
        dates.append(month_end(int(m.group(2)), MONTH[m.group(1)]))
    rest = re.sub(rf"\b({names})\s+(?:de(?:l)?\s+)?(\d{{4}})\b", " ", rest)
    years = sorted({int(y) for y in re.findall(r"\b(20\d\d|19\d\d)\b", rest)})
    return sorted(set(dates)), years, problems


def find_buffers(q):
    """(buffer models named, the question without those phrases). A buffer's own percentile belongs to the
    buffer, not to the cap. A bare "colchón" is lesson 9's benchmark, the expanding-window median."""
    found = []
    for m in BUFFER.finditer(q):
        window = "recent" if (m.group(1) or m.group(3)) else "expanding"
        quantile = str(int(m.group(2)) / 100) if m.group(2) else "0.5"
        model = f"buffer_{window}_q{quantile}"
        if model not in found:
            found.append(model)
    return found, BUFFER.sub(" ", q)


def find_cap(q):
    """({'cap_quantile': ...} or {'cap_value_pct': ...} or {}, ambiguity or None). The sign of a value is
    kept, so a negative cap is refused instead of read as positive."""
    quantiles = {str(int(x) / 100) for x in re.findall(QUANTILE, q)}
    values = {(-1 if sign or negative else 1) * float(v.replace(",", "."))
              for sign, v, negative in CAP_VALUE.findall(q)}
    if values and COMPARISON.search(q):
        return {}, "comparacion"
    if values and not any(w in q for w in CAP_WORDS):
        return {}, "porcentaje"
    if len(quantiles) + len(values) > 1:
        return {}, "limite"
    if quantiles:
        return {"cap_quantile": quantiles.pop(), "cap_value_pct": None}, None
    if values:
        return {"cap_quantile": None, "cap_value_pct": values.pop()}, None
    return {}, None


def unavailable_model(q):
    """A model the question asks for by name that has no recorded forecast, or None."""
    for name in UNAVAILABLE_MODELS:
        if name in q:
            return name.strip()
    known = {w for phrase, _ in MODELS for w in phrase.split()} | {"colchon", "colchones"}
    for m in MODEL_NAME.finditer(q):
        if m.group(1) not in NOT_A_NAME and m.group(1) not in known:
            return m.group(1)
    return None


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
    first, last = inputs.decisions[0], inputs.decisions[-1]
    calibrated = f"del {sc.spanish_date(first)} al {sc.spanish_date(last)}"
    dates, years, bad_dates = find_dates(q)
    if any(not int(first[:4]) <= y <= int(last[:4]) for y in years):
        return answer("refuse", "fecha_fuera_de_rango", message=f"Las decisiones calibradas son los cierres de mes "
                      f"{calibrated}.")
    name = unavailable_model(q)
    if name:
        return answer("refuse", "modelo_no_disponible", message=f"No hay pronósticos calculados con «{name}». Los "
                      "modelos disponibles son carry-forward, ridge, boosting, gross only, el selector y los "
                      "colchones de la lección 9.")
    for cue, options, field in FIELD_CUES:
        if cue in q and not any(o in q for o in options):
            return answer("refuse", "opcion_no_disponible", message=f"No reconozco la opción pedida para {field}; "
                          "solo están calculadas las de la lección 7.")
    buffers, rest = find_buffers(q)
    if any(b not in sc.EXTRA_MODELS for b in buffers):
        return answer("refuse", "modelo_no_disponible", message="Los colchones calculados usan la mediana o los "
                      "percentiles 75 y 90 de los errores pasados.")
    cap, cap_problem = find_cap(rest)

    s = dict(context) if context else {}
    if dates or years or bad_dates:            # a date the question names replaces the previous one, or is asked for
        s.pop("decision", None)
    if len(dates) == 1 and not years and not bad_dates:
        s["decision"] = dates[0]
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
    s.update(cap)
    models = buffers + find_models(rest)
    if models:
        s["models"] = models
    if "todos los productos" in q or re.search(r"\b(con|incluid[oa]s?)\s+(los\s+)?sobregiros", q):
        s["product_scope"] = "all_products"
    elif "sin sobregiros" in q:
        s["product_scope"] = "matched"
    if "tipo de credito" in q:
        s["mapping"] = "by_credit_type"
    elif "por tamano" in q or "tamano de empresa" in q:
        s["mapping"] = "by_size"
    if "costo marginal" in q or re.search(r"\bcdt\b", q):
        s["funding"] = "marginal_cdt"
    elif "costo promedio" in q or "cuif" in q:
        s["funding"] = "average_cuif"
    if "escalad" in q:
        s["loss"] = "performing_arrears_scaled"
    elif "todas las provisiones" in q or "provision total" in q:
        s["loss"] = "all_allowance"
    elif "cartera vigente" in q:
        s["loss"] = "performing"
    scenario = sc.normalize(s)
    try:                                       # every refusal first, so it takes precedence over a clarification
        sc.validate(scenario, inputs, dated=scenario["decision"] is not None)
    except sc.Refusal as r:
        return answer("refuse", r.code, scenario, r.message)
    if bad_dates:
        return answer("clarify", "fecha_no_es_cierre", message=f"Las decisiones se toman al cierre de cada mes; "
                      f"«{bad_dates[0]}» no es un último día de mes. ¿Qué cierre de mes quiere?")
    if len(dates) > 1 or (dates and years):
        return answer("clarify", "varias_fechas", message="La pregunta nombra más de una fecha; ¿para qué cierre "
                      "de mes quiere la respuesta?")
    if scenario["decision"] is None:
        month = f" de {years[0]}" if years else ""
        return answer("clarify", "falta_fecha", message=f"¿Para qué cierre de mes{month}? Las decisiones calibradas "
                      f"van {calibrated}.")
    if cap_problem == "limite":
        return answer("clarify", "limite_ambiguo", message="La pregunta da más de un límite de mora; ¿cuál quiere "
                      "usar: un percentil (50, 75 o 90) o un valor fijo?")
    if cap_problem == "comparacion":
        return answer("clarify", "limite_ambiguo", message="El límite de mora es un valor, no una comparación; "
                      "¿qué valor quiere usar? Por ejemplo: «con un límite de mora de 4,8 %».")
    if cap_problem == "porcentaje":
        return answer("clarify", "limite_ambiguo", message="No sé a qué se refiere el porcentaje. Si es el límite "
                      "de mora, dígalo así: «con un límite de mora de 4,8 %».")
    return answer("ok", scenario=scenario)
