"""Structured claims: each number an explanation states, named by its key in the solver output.

A claim is a record

    {"version": product scope, "model": model or null, "segment": "19" | "20" | "21" | gap | null,
     "field": field name, "value": number or boolean, "decimals": decimals shown in the text}

and `claim_problems` looks the key up in the output of `scenario.run` and compares
the value at the precision the text shows. A number is right only if it is the
right number for the right model, segment and field: "89 % pymes" written for
boosting fails when boosting's pymes share is 0, even if 89 is some other plan's
share. That is the difference from lesson 11's text check, which accepts any
solver value. `text_without_claims` then ties the text to the claims: every
number token in the text must equal a claim's value at the precision written, or
be a part of the scenario (date, percentile). See docs/learning/13-llm-evaluation.md.
"""

if __package__:
    from .assistant_eval import NUMBER, scenario_numbers
else:
    from assistant_eval import NUMBER, scenario_numbers

PLAN_FIELDS = {   # field -> True if it is indexed by segment
    "shares_pct": True, "forecast_pct": True, "margin_pp": False, "cap_binds": False,
    "shadow_price_pp_per_pp": False, "forecast_arrears_pct": False, "realized_arrears_pct": False,
    "excess_pp": False, "breach": False, "breach_pp": False, "feasible": False}
VERSION_FIELDS = {"cap_pct": False, "margins_pp": True, "realized_pct": True, "margin_gaps_pp": True}
KEYS = ("version", "model", "segment", "field", "value", "decimals")


def lookup(result, claim):
    """The solver value at the claim's key. Raises KeyError with a reason if there is none."""
    version = result["versions"].get(claim["version"])
    if version is None:
        raise KeyError(f"no version {claim['version']!r}")
    field, segment = claim["field"], claim["segment"]
    if claim["model"] is None:
        if field not in VERSION_FIELDS:
            raise KeyError(f"{field!r} is not a field of a version")
        container, indexed = version, VERSION_FIELDS[field]
    else:
        plan = next((p for p in version["plans"] if p["model"] == claim["model"]), None)
        if plan is None:
            raise KeyError(f"no plan for model {claim['model']!r}")
        if field not in PLAN_FIELDS:
            raise KeyError(f"{field!r} is not a field of a plan")
        container, indexed = plan, PLAN_FIELDS[field]
    if field not in container or container[field] is None:
        raise KeyError(f"{field!r} is not in the output for this plan")
    if indexed != (segment is not None):
        raise KeyError(f"{field!r} {'needs' if indexed else 'takes no'} segment")
    if indexed and segment not in container[field]:
        raise KeyError(f"no segment {segment!r} in {field!r}")
    return container[field][segment] if indexed else container[field]


def shown(value, decimals):
    """The value as the text shows it, before the decimal comma."""
    return f"{value:.{decimals}f}"


def claim_problems(claims, result):
    """A list of problems, empty when every claim names an existing key and states its value."""
    problems = []
    for i, c in enumerate(claims):
        if not isinstance(c, dict) or set(c) != set(KEYS):
            problems.append(f"claim {i}: needs exactly the keys {', '.join(KEYS)}")
            continue
        try:
            truth = lookup(result, c)
        except KeyError as e:
            problems.append(f"claim {i}: {e.args[0]}")
            continue
        if isinstance(truth, bool) or isinstance(c["value"], bool):
            if c["value"] is not truth:
                problems.append(f"claim {i}: {c['field']} is {truth}, not {c['value']}")
            continue
        if not isinstance(c["decimals"], int) or isinstance(c["decimals"], bool) or not 0 <= c["decimals"] <= 6:
            problems.append(f"claim {i}: decimals must be an integer from 0 to 6")
            continue
        if not isinstance(c["value"], (int, float)) or shown(c["value"], c["decimals"]) != shown(truth, c["decimals"]):
            problems.append(f"claim {i}: {c['model'] or c['version']}/{c['segment'] or '-'}/{c['field']} is "
                            f"{shown(truth, c['decimals'])}, not {c['value']}")
    return problems


def text_without_claims(text, claims, scenario):
    """Number tokens in `text` that no claim states at the precision written, and that are not
    a part of the scenario. Signs are not written in the text, so magnitudes are compared."""
    allowed = scenario_numbers(scenario)
    values = [abs(c["value"]) for c in claims if isinstance(c, dict) and isinstance(c.get("value"), (int, float))
              and not isinstance(c.get("value"), bool)]
    bad = []
    for token in NUMBER.findall(text):
        if token in allowed:
            continue
        decimals = len(token.split(",")[1]) if "," in token else 0
        if not any(shown(v, decimals) == token.replace(",", ".") for v in values):
            bad.append(token)
    return bad
