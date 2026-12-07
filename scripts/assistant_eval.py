"""Score the Spanish assistant on the fixed question set, and check every answer it gives.

For each question in docs/assistant-questions-2026-12-07.json:

- interpretation: the status, reason and normalized scenario must equal the expected ones;
- solver: for an answered question, every plan must reproduce the recorded plan of the
  allocation report when that plan was recorded (quantile caps);
- faithfulness: every number in the explanation must equal a value of the solver output,
  rounded to the decimals shown, or a part of the scenario (date, percentile, buffer quantile);
- attribution: every citation must name a source pinned in docs/sources-2026-12-07.json,
  published by the SFC or Banco de la República, with a retrieval date, and quote a passage
  that occurs verbatim in that source's pinned title or description.

Development and held-out questions are reported separately. Run:
    python3 scripts/assistant_eval.py > docs/assistant-eval-2026-12-07.json
See docs/learning/11-spanish-assistant.md.
"""

import json
import re
from pathlib import Path

if __package__:
    from . import explain as ex
    from . import interpret as it
    from . import scenario as sc
else:
    import explain as ex
    import interpret as it
    import scenario as sc

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "docs/assistant-questions-2026-12-07.json"
PUBLISHERS = ("Superintendencia Financiera de Colombia", "Banco de la República")
NUMBER = re.compile(r"\d+(?:,\d+)?")


def leaves(value):
    """Every number in a nested result, booleans excluded."""
    if isinstance(value, dict):
        for v in value.values():
            yield from leaves(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from leaves(v)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield value


def scenario_numbers(scenario):
    """Numbers a text may take from the scenario rather than the solver: date parts, percentiles."""
    year, month, day = (int(x) for x in scenario["decision"].split("-"))
    out = {str(year), str(day)}
    quantiles = [scenario["cap_quantile"]] + [m.rsplit("_q", 1)[1] for m in scenario["models"] if "_q" in m]
    out.update(str(int(round(float(q) * 100))) for q in quantiles if q)
    return out


def unsupported_numbers(text, result):
    """Numbers in `text` that no solver value explains, at the precision written."""
    values = [abs(v) for v in leaves(result)]
    allowed = scenario_numbers(result["scenario"])
    bad = []
    for token in NUMBER.findall(text):
        if token in allowed:
            continue
        decimals = len(token.split(",")[1]) if "," in token else 0
        written = token.replace(",", ".")
        if not any(f"{v:.{decimals}f}" == written for v in values):
            bad.append(token)
    return bad


def citation_problems(citations, sources):
    problems = []
    for c in citations:
        src = sources.get(c.get("source"))
        if src is None:
            problems.append(f"unknown source {c.get('source')!r}")
            continue
        if not any(src["publisher"].startswith(p) for p in PUBLISHERS):
            problems.append(f"{c['source']}: publisher {src['publisher']!r} is not the SFC or Banco de la República")
        if not src.get("retrieved_utc"):
            problems.append(f"{c['source']}: no retrieval date")
        if c.get("field") not in ("title", "description") or c.get("passage", "") not in src[c["field"]] \
                or not c.get("passage"):
            problems.append(f"{c['source']}: passage not found in the pinned {c.get('field')}")
    if not citations:
        problems.append("no citations")
    return problems


def recorded_mismatches(result, inputs):
    """Plans that differ from the allocation report (only quantile caps were recorded)."""
    s = result["scenario"]
    if not s["cap_quantile"] or s["mapping"] != "by_size" or s["funding"] != "average_cuif" or s["loss"] != "performing":
        return None
    bad = []
    for scope, v in result["versions"].items():
        records = inputs.records(scope)
        for plan in v["plans"]:
            r = records[s["scope"], s["decision"], plan["model"], s["cap_quantile"]]
            if any(abs(plan["shares_pct"][k] / 100 - r["shares"][k]) > 2e-6 for k in r["shares"]) \
                    or plan.get("breach") != r.get("breach"):
                bad.append(f"{scope}/{plan['model']}")
    return bad


def evaluate(questions=None, inputs=None, sources=None):
    questions = questions or json.loads(QUESTIONS.read_text())["questions"]
    inputs = inputs or sc.Inputs()
    sources = sources or json.loads(ex.SOURCES.read_text())
    by_id = {q["id"]: q for q in questions}
    rows = []
    for q in questions:
        context = by_id[q["context"]]["scenario"] if q["context"] else None
        a = it.interpret(q["question"], inputs, context)
        row = {"id": q["id"], "split": q["split"], "status": a["status"], "reason": a["reason"],
               "interpretation_correct": (a["status"], a["reason"]) == (q["status"], q["reason"])
               and (q["status"] != "ok" or a["scenario"] == q["scenario"])}
        if a["status"] == "ok":
            result = sc.run(a["scenario"], inputs)
            e = ex.explain(result)
            row.update({"recorded_mismatches": recorded_mismatches(result, inputs),
                        "unsupported_numbers": unsupported_numbers(e["text"], result),
                        "citation_problems": citation_problems(e["citations"], sources),
                        "answer": ex.render(e)})
        else:
            row["answer"] = a["message"]
        rows.append(row)
    summary = {}
    for split in ("development", "held_out"):
        rs = [r for r in rows if r["split"] == split]
        answered = [r for r in rs if r["status"] == "ok"]
        summary[split] = {
            "questions": len(rs), "interpretation_correct": sum(r["interpretation_correct"] for r in rs),
            "answered": len(answered),
            "solver_checked": sum(r["recorded_mismatches"] is not None for r in answered),
            "solver_mismatches": sum(len(r["recorded_mismatches"] or []) for r in answered),
            "faithful": sum(not r["unsupported_numbers"] for r in answered),
            "attributed": sum(not r["citation_problems"] for r in answered)}
    return {"questions_file": QUESTIONS.name, "sources_file": ex.SOURCES.name, "summary": summary, "rows": rows}


def main():
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
