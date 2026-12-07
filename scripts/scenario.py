"""Validated allocation scenarios, solved with the recorded inputs of lessons 7-9.

A scenario names what the committee can change: the decision date, the cap,
the forecast models, the product scope of the lending rates, the size mapping,
the funding and loss bases, and system or Bancolombia. `validate` refuses
anything outside what the pipeline has computed, with a coded reason and a
Spanish explanation. `run` solves lesson 7's linear program for each model
with the margins, caps, forecasts and realized arrears recorded in the
calibration and allocation reports, and returns every number an explanation
may use. No language model is involved. See docs/learning/11-spanish-assistant.md.
"""

import json
import math
from decimal import Decimal
from pathlib import Path

if __package__:
    from . import allocation as al
    from . import calibration as cal
else:
    import allocation as al
    import calibration as cal

ROOT = Path(__file__).resolve().parents[1]
REPORTS = {   # product scope -> (calibration report, allocation report)
    "matched": (ROOT / "docs/calibration-matched-2026-12-07.json", ROOT / "docs/allocations-matched-2026-12-07.json"),
    "all_products": (ROOT / "docs/calibration-2026-12-05.json", ROOT / "docs/allocations-2026-12-07.json"),
}
MODELS = ("carry_forward", "ridge", "boosting", "gross_only", "selected")      # lesson 8
EXTRA_MODELS = al.BUFFERS                                     # lesson 9: carry-forward plus a dated buffer
INTENTS = ("allocation", "outcome", "why_changed")
SCOPES = ("system", "bank_" + al.BANK)
QUANTILES = cal.QUANTILES
MAPPINGS, FUNDING, LOSSES = tuple(cal.MAPPINGS), ("average_cuif", "marginal_cdt"), (
    "performing", "performing_arrears_scaled", "all_allowance")
DEFAULTS = {"intent": "allocation", "scope": "system", "cap_quantile": "0.75", "cap_value_pct": None,
            "models": list(MODELS), "product_scope": cal.PRIMARY_SCOPE, "mapping": "by_size",
            "funding": "average_cuif", "loss": "performing"}
FIELDS = ("intent", "decision", *(k for k in DEFAULTS if k != "intent"))
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


class Refusal(Exception):
    """A scenario the pipeline cannot answer: `code` for tests, `message` in Spanish for the committee."""

    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def number(value, decimals):
    """A number in Spanish notation: decimal comma, no thousands separator."""
    return f"{float(value):.{decimals}f}".replace(".", ",")


def spanish_date(iso):
    year, month, day = (int(x) for x in iso[:10].split("-"))
    return f"{day} de {MONTHS[month - 1]} de {year}"


def check_fields(partial):
    """Refuse a scenario with a field the schema does not have, or a value of the wrong type.

    An omitted field (or one set to null) takes its default. A field the schema does not name is refused,
    never dropped, so a misspelled choice cannot silently become the default."""
    if not isinstance(partial, dict):
        raise Refusal("campo_mal_formado", "El escenario debe ser un objeto JSON con los campos del esquema.")
    unknown = sorted(k for k in partial if k not in FIELDS)
    if unknown:
        raise Refusal("campo_no_reconocido", f"Campos no reconocidos: {', '.join(map(str, unknown))}. Los campos "
                      f"del escenario son: {', '.join(FIELDS)}.")
    for k, v in partial.items():
        if v is None:
            continue
        if k == "cap_value_pct":
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        elif k == "models":
            ok = isinstance(v, list) and all(isinstance(m, str) for m in v)
        else:
            ok = isinstance(v, str)
        if not ok:
            raise Refusal("campo_mal_formado", f"El campo {k} tiene un valor de tipo no válido: {v!r}.")


def normalize(partial):
    """The full scenario: missing fields take DEFAULTS. A cap value replaces the default quantile, and a
    quantile replaces a cap value, so a follow-up can switch between them. Raises Refusal for a field the
    schema does not have or a value of the wrong type (`check_fields`)."""
    check_fields(partial)
    out = {k: v for k, v in DEFAULTS.items()}
    out.update({k: v for k, v in partial.items() if v is not None})
    if partial.get("cap_value_pct") is not None:
        out["cap_value_pct"] = float(partial["cap_value_pct"])
        if partial.get("cap_quantile") is None:
            out["cap_quantile"] = None
    elif partial.get("cap_quantile") is not None:
        out["cap_value_pct"] = None
    known = (*MODELS, *EXTRA_MODELS)
    out["models"] = [m for m in known if m in out["models"]] + [m for m in out["models"] if m not in known]
    return {k: out.get(k) for k in FIELDS}


class Inputs:
    """The recorded reports, read once. Bancolombia's margins are recomputed as in lesson 8."""

    def __init__(self):
        self.calibration = {p: json.loads(c.read_text()) for p, (c, _) in REPORTS.items()}
        self.allocation = {p: json.loads(a.read_text()) for p, (_, a) in REPORTS.items()}
        primary = self.calibration[cal.PRIMARY_SCOPE]
        self.decisions = [d["decision"] for d in primary["decisions"]]
        caps = [v for d in primary["decisions"] for v in d["cap_candidates_pct"].values()]
        self.cap_range = (min(caps), max(caps))
        self.last_outcome = self.allocation[cal.PRIMARY_SCOPE]["last_decision"]
        self._bank = None
        self._records = {}

    def records(self, product_scope):
        """{(scope, decision, model, cap quantile): recorded plan} of one allocation report."""
        if product_scope not in self._records:
            r = self.allocation[product_scope]
            self._records[product_scope] = {(p["scope"], p["decision"], p["model"], p["cap_quantile"]): p
                                            for p in r["plans"] + r["bank_plans"] + r["pending_plans"]}
        return self._records[product_scope]

    def bank_margins(self, decision, product_scope):
        if self._bank is None:
            snapshot = cal.load(cal.BRIDGE_SNAPSHOT.parent / "calibration-17e9e8d16307.json.gz")
            excluded = cal.load_bridge(cal.BRIDGE_SNAPSHOT)["outside_f88_products"]
            self._bank = (snapshot, cal.cuif_series(cal.cuif_values(snapshot["cuif"]["rows"], cal.ACCOUNTS)),
                          {p: cal.excluded_rows(snapshot, excluded, p) for p in cal.PRODUCT_SCOPES})
        snapshot, banks, minus = self._bank
        return al.bank_margins(banks, snapshot, cal.index(decision), al.BANK, minus=minus[product_scope])


def validate(scenario, inputs, dated=True):
    """Raise Refusal unless the pipeline has computed everything the scenario needs. With dated=False the
    decision is not checked yet, so a question missing its date can still be refused for another reason."""
    s = scenario
    first, last = inputs.decisions[0], inputs.decisions[-1]
    if dated and s["decision"] not in inputs.decisions:
        raise Refusal("fecha_fuera_de_rango", f"Las decisiones calibradas son los cierres de mes del "
                      f"{spanish_date(first)} al {spanish_date(last)}.")
    if dated and s["intent"] == "outcome" and s["decision"] > inputs.last_outcome:
        raise Refusal("resultado_no_publicado", "La mora tres meses después de esa decisión aún no está publicada; "
                      f"el último resultado disponible corresponde a la decisión del {spanish_date(inputs.last_outcome)}.")
    if s["scope"] not in SCOPES:
        raise Refusal("banco_no_calculado", "Solo hay cálculos para el sistema y para Bancolombia.")
    if s["intent"] not in INTENTS:
        raise Refusal("fuera_de_alcance", "El asistente explica asignaciones, sus resultados y el cambio de precios.")
    for field, allowed in (("product_scope", tuple(cal.PRODUCT_SCOPES)), ("mapping", MAPPINGS),
                           ("funding", FUNDING), ("loss", LOSSES)):
        if s[field] not in allowed:
            raise Refusal("opcion_no_disponible", f"Opción no disponible para {field}: {s[field]}. Las calculadas "
                          f"son: {', '.join(allowed)}.")
    if s["scope"] != "system" and (s["mapping"], s["funding"], s["loss"]) != (
            DEFAULTS["mapping"], DEFAULTS["funding"], DEFAULTS["loss"]):
        raise Refusal("configuracion_no_disponible_por_banco", "Para Bancolombia solo se calcularon márgenes con "
                      "el mapeo por tamaño, el costo promedio de fondeo y la pérdida esperada de la cartera vigente.")
    if (s["cap_quantile"] is None) == (s["cap_value_pct"] is None):
        raise Refusal("limite_ambiguo", "El límite se fija con un percentil o con un valor, no con ambos.")
    if s["cap_quantile"] is not None and s["cap_quantile"] not in QUANTILES:
        raise Refusal("limite_fuera_de_rango", "Los límites calculados son los percentiles 50, 75 y 90.")
    lo, hi = inputs.cap_range
    if s["cap_value_pct"] is not None and not lo <= s["cap_value_pct"] <= hi:
        raise Refusal("limite_fuera_de_rango", f"Un límite fijo debe estar entre {number(lo, 2)} % y {number(hi, 2)} %, "
                      "el rango de los límites históricos calculados.")
    unknown = [m for m in s["models"] if m not in (*MODELS, *EXTRA_MODELS)]
    if unknown or not s["models"]:
        raise Refusal("modelo_no_disponible", "Los modelos disponibles son carry-forward, ridge, boosting, "
                      "gross only, el selector y los colchones de la lección 9.")


def solve(margins, forecast, cap, realized):
    plan = cal.solve(margins, forecast, cap)
    if plan is None:
        return {"feasible": False}
    x = plan["shares"]
    out = {"feasible": True, "shares_pct": {s: 100 * v for s, v in x.items()}, "margin_pp": plan["margin_pp"],
           "cap_binds": plan["cap_binds"], "shadow_price_pp_per_pp": plan["shadow_price_pp_per_pp"],
           "segments_held": [s for s in cal.SEGMENTS if x[s] > 0],
           "forecast_arrears_pct": sum(x[s] * forecast[s] for s in x)}
    if realized is not None:
        arrears = sum(x[s] * realized[s] for s in x)
        out.update({"realized_arrears_pct": arrears, "excess_pp": arrears - cap,
                    "breach": arrears > cap + al.TOLERANCE, "breach_pp": max(arrears - cap, Decimal(0))})
    return out


def version(scenario, inputs, product_scope):
    """Margins, cap and one solved plan per model under one product scope."""
    s = scenario
    d = next(x for x in inputs.calibration[product_scope]["decisions"] if x["decision"] == s["decision"])
    D = lambda v: Decimal(str(v))
    if s["scope"] == "system":
        margins = {k: D(v) for k, v in d["plans"][f"{s['mapping']}/{s['funding']}/{s['loss']}"]["margin_pp"].items()}
    else:
        margins = inputs.bank_margins(s["decision"], product_scope)
    cap = D(d["cap_candidates_pct"][s["cap_quantile"]]) if s["cap_quantile"] else D(s["cap_value_pct"])
    records = inputs.records(product_scope)
    known = s["decision"] <= inputs.last_outcome
    realized = ({k: D(v) for k, v in records[s["scope"], s["decision"], "perfect_foresight", "0.75"]["forecast_pct"].items()}
                if known else None)
    plans = []
    for m in s["models"]:
        forecast = {k: D(v) for k, v in records[s["scope"], s["decision"], m, "0.75"]["forecast_pct"].items()}
        plans.append({"model": m, "forecast_pct": forecast, **solve(margins, forecast, cap, realized)})
    gaps = {f"{a}-{b}": margins[a] - margins[b] for a, b in (("20", "19"), ("21", "19"), ("21", "20"))}
    return {"product_scope": product_scope, "cap_pct": cap, "margins_pp": margins, "margin_gaps_pp": gaps,
            "realized_pct": realized, "plans": plans}


def run(scenario, inputs):
    """Every number an explanation may cite, rounded to six decimals as in the reports."""
    s = normalize(scenario)
    validate(s, inputs)
    scopes = (s["product_scope"],) if s["intent"] != "why_changed" else ("all_products", "matched")
    versions = {p: version(s, inputs, p) for p in scopes}
    out = {"scenario": s, "decision": s["decision"], "outcome_known": s["decision"] <= inputs.last_outcome,
           "versions": versions}
    if s["intent"] == "why_changed":
        a, b = versions["all_products"], versions["matched"]
        out["same_forecasts_and_cap"] = (a["cap_pct"] == b["cap_pct"] and
                                         [p["forecast_pct"] for p in a["plans"]] == [p["forecast_pct"] for p in b["plans"]])
    return cal.rounded(out)
