"""Score a recorded language-model run on the assistant's questions, with lesson 11's criteria.

A run is recorded once, by scripts/llm_record.py, into a JSON file under docs/:

    {"provider": ..., "model": ..., "recorded_utc": ..., "prompts": {"interpreter": ..., "phraser": ...},
     "questions_file": ..., "outputs": [{"id": ..., "interpretation": {"status", "reason", "scenario"},
                                         "phrasing": {"text", "claims", "citations"} | null}, ...]}

This module reads only that file and the committed reports: no network, no credentials.
For each question:

- interpretation: the model's scenario goes through the same validation as the rule-based
  interpreter's (scenario.normalize and scenario.validate), so an invalid choice becomes the
  pipeline's refusal. Status, reason and normalized scenario must equal the expected ones.
- phrasing, for a question the pipeline answered: the solver output is recomputed from the
  recorded scenario, and the text is checked as in lesson 11 (every number some solver value,
  citations to pinned passages), and each structured claim at its key (scripts/claims.py).

The hybrid (the model's interpretation, phrased by lesson 11's rules) and the rule-based pipeline
are scored on the same questions for comparison. Run:
    python3 scripts/llm_eval.py docs/llm-run-....json QUESTIONS.json [...] > docs/llm-eval-....json
See docs/learning/13-llm-evaluation.md.
"""

import argparse
import json
from math import comb
from pathlib import Path

if __package__:
    from . import assistant_eval as ae
    from . import claims as cl
    from . import explain as ex
    from . import scenario as sc
else:
    import assistant_eval as ae
    import claims as cl
    import explain as ex
    import scenario as sc

ROOT = Path(__file__).resolve().parents[1]
STATUSES = ("ok", "clarify", "refuse")


def pipeline(interpretation, inputs):
    """(status, reason, scenario) after the model's answer goes through the pipeline's validation."""
    if not isinstance(interpretation, dict) or interpretation.get("status") not in STATUSES:
        return "malformed", None, None
    if not isinstance(interpretation.get("scenario"), (dict, type(None))):
        return "malformed", None, None
    if interpretation["status"] != "ok":
        return interpretation["status"], interpretation.get("reason"), None
    try:
        s = sc.normalize(interpretation.get("scenario") or {})
        sc.validate(s, inputs, dated=s.get("decision") is not None)
    except sc.Refusal as r:
        return "refuse", r.code, None
    if s.get("decision") is None:
        return "clarify", "falta_fecha", None
    return "ok", None, s


def score_phrasing(phrasing, result, sources):
    if not isinstance(phrasing, dict) or not isinstance(phrasing.get("text"), str):
        return {"phrasing_missing": True}
    claims, citations = phrasing.get("claims") or [], phrasing.get("citations") or []
    if not isinstance(claims, list) or not all(isinstance(c, dict) for c in claims):
        claims, claim_shape = [], ["claims is not a list of records"]
    else:
        claim_shape = []
    if not isinstance(citations, list) or not all(isinstance(c, dict) for c in citations):
        citations, citation_shape = [], ["citations is not a list of records"]
    else:
        citation_shape = []
    return {"unsupported_numbers": ae.unsupported_numbers(phrasing["text"], result),
            "claim_problems": claim_shape + cl.claim_problems(claims, result),
            "numbers_without_claims": cl.text_without_claims(phrasing["text"], claims, result["scenario"]),
            "citation_problems": citation_shape + ae.citation_problems(citations, sources),
            "claims": len(claims)}


def evaluate(run, questions=None, inputs=None, sources=None, rule_phrasing=False):
    """Score a run. With rule_phrasing, the hybrid: the model's interpretation, validated and
    solved as usual, then phrased by lesson 11's explain.explain instead of the model's text."""
    questions = questions or json.loads(ae.QUESTIONS.read_text())["questions"]
    inputs = inputs or sc.Inputs()
    sources = sources or json.loads(ex.SOURCES.read_text())
    outputs = {o["id"]: o for o in run["outputs"]}
    rows = []
    for q in questions:
        o = outputs.get(q["id"], {})
        status, reason, scenario = pipeline(o.get("interpretation"), inputs)
        row = {"id": q["id"], "split": q.get("split", "second_author"), "status": status, "reason": reason,
               "interpretation_correct": (status, reason) == (q["status"], q["reason"])
               and (q["status"] != "ok" or scenario == q["scenario"])}
        if status == "ok":
            result = sc.run(scenario, inputs)
            phrasing = ex.explain(result) if rule_phrasing else o.get("phrasing")
            row.update(score_phrasing(phrasing, result, sources))
        rows.append(row)
    return rows


PHRASING_CHECKS = ("unsupported_numbers", "claim_problems", "numbers_without_claims", "citation_problems")


def phrasing_passes(row):
    return not row.get("phrasing_missing") and not any(row[k] for k in PHRASING_CHECKS)


def answered_as_asked(row):
    """The question answered as asked: the per-question form of end_to_end."""
    return row["interpretation_correct"] and (row["status"] != "ok" or phrasing_passes(row))


def sign_test(a_only, b_only):
    """Exact two-sided sign test on the discordant pairs (exact McNemar, lesson 13 section 4):
    under the null each of the n = a_only + b_only discordant questions favors either side with
    probability 1/2, so p = min(1, 2 * P(Binomial(n, 1/2) <= min(a_only, b_only)))."""
    n, k = a_only + b_only, min(a_only, b_only)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def paired(rows_a, rows_b, names=("language_model", "rule_based")):
    """Per split, how two pipelines' end_to_end outcomes pair up on the same questions."""
    other = {r["id"]: answered_as_asked(r) for r in rows_b}
    a_only, b_only = names[0] + "_only", names[1] + "_only"
    out = {}
    for split in sorted({r["split"] for r in rows_a}):
        pairs = [(answered_as_asked(r), other[r["id"]]) for r in rows_a if r["split"] == split]
        c = {"both": sum(a and b for a, b in pairs), a_only: sum(a and not b for a, b in pairs),
             b_only: sum(b and not a for a, b in pairs), "neither": sum(not a and not b for a, b in pairs)}
        c["sign_test_p"] = round(sign_test(c[a_only], c[b_only]), 6)
        out[split] = c
    return out


def summarize(rows):
    """Counts per split. The phrasing counts judge an answer against the scenario it ran, so a
    wrong scenario can still state only true numbers: end_to_end is the question answered as asked,
    and silent_wrong an answer given to a question other than the one asked."""
    out = {}
    for split in sorted({r["split"] for r in rows}):
        rs = [r for r in rows if r["split"] == split]
        answered = [r for r in rs if r["status"] == "ok"]
        phrased = [r for r in answered if not r.get("phrasing_missing")]
        out[split] = {"questions": len(rs), "interpretation_correct": sum(r["interpretation_correct"] for r in rs),
                      "answered": len(answered), "phrased": len(phrased),
                      "faithful": sum(not r["unsupported_numbers"] for r in phrased),
                      "claims_correct": sum(not r["claim_problems"] for r in phrased),
                      "text_covered_by_claims": sum(not r["numbers_without_claims"] for r in phrased),
                      "attributed": sum(not r["citation_problems"] for r in phrased),
                      "silent_wrong": sum(not r["interpretation_correct"] for r in answered),
                      "end_to_end": sum(answered_as_asked(r) for r in rs)}
    return out


def rule_based(questions, inputs, sources):
    """Lesson 11's pipeline in the same row format, its claims checked too."""
    rows = []
    for row in ae.evaluate(questions, inputs, sources)["rows"]:
        out = {k: row[k] for k in ("id", "split", "status", "reason", "interpretation_correct")}
        if row["status"] == "ok":
            q = next(x for x in questions if x["id"] == row["id"])
            context = next((x["scenario"] for x in questions if x["id"] == q["context"]), None)
            result = sc.run(ae.it.interpret(q["question"], inputs, context)["scenario"], inputs)
            out.update(score_phrasing(ex.explain(result), result, sources))
        rows.append(out)
    return rows


def report(run, questions_paths=(ae.QUESTIONS,)):
    questions = [{"split": "second_author", **q} for path in questions_paths
                 for q in json.loads(Path(path).read_text())["questions"]]
    inputs, sources = sc.Inputs(), json.loads(ex.SOURCES.read_text())
    llm = evaluate(run, questions, inputs, sources)
    hybrid = evaluate(run, questions, inputs, sources, rule_phrasing=True)
    base = rule_based(questions, inputs, sources)
    return {"run": {k: run[k] for k in ("provider", "model", "weights", "recorded_utc", "settings") if k in run},
            "questions_files": [Path(p).name for p in questions_paths],
            "summary": {"language_model": summarize(llm), "hybrid": summarize(hybrid), "rule_based": summarize(base)},
            "paired_end_to_end": {
                "language_model_vs_rule_based": paired(llm, base),
                "hybrid_vs_rule_based": paired(hybrid, base, ("hybrid", "rule_based")),
                "hybrid_vs_language_model": paired(hybrid, llm, ("hybrid", "language_model"))},
            "rows": {"language_model": llm, "hybrid": hybrid, "rule_based": base}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("questions", type=Path, nargs="*", default=[ae.QUESTIONS])
    args = parser.parse_args()
    print(json.dumps(report(json.loads(args.run.read_text()), args.questions or [ae.QUESTIONS]), indent=1,
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
