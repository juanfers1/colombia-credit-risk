"""Build the static demo page, docs/demo/index.html, from committed files only.

The page has two parts:

1. A chart of breaches against mean quarterly margin for the policies of the findings page
   (section 2), at the 75th-percentile cap, read from docs/allocations-matched-2026-12-07.json and,
   for the passive mix, docs/passive-2026-12-13.json.
2. The Spanish assistant on a few committee questions: lesson 11's rules on three of its own
   questions (an answer, a refusal, a clarification), and one of the second author's questions
   that the rules answer as a different question, beside the hybrid's answer (lesson 13,
   section 8) rebuilt from the recorded model interpretation in docs/llm-run-2026-12-12.json.

No model, network or credentials are needed: every answer is recomputed by the solver.
Run:  python3 scripts/demo.py            (writes docs/demo/index.html)
See docs/learning/09-buffered-benchmark.md, section 7, for how to read the chart.
"""

import html
import json
from pathlib import Path

if __package__:
    from . import explain as ex
    from . import interpret as it
    from . import llm_eval as le
    from . import scenario as sc
else:
    import explain as ex
    import interpret as it
    import llm_eval as le
    import scenario as sc

ROOT = Path(__file__).resolve().parents[1]
ALLOCATIONS = ROOT / "docs" / "allocations-matched-2026-12-07.json"
PASSIVE = ROOT / "docs" / "passive-2026-12-13.json"
FIXTURES = ROOT / "docs" / "assistant-questions-2026-12-07.json"
SECOND_AUTHOR = ROOT / "docs" / "second-author" / "questions-2026-12-08.json"
RUN = ROOT / "docs" / "llm-run-2026-12-12.json"
OUT = ROOT / "docs" / "demo" / "index.html"
CAP = "0.75"

# The seven rows of the findings table, in its order: (model key, label, group)
POLICIES = [
    ("passive", "Keep the latest published mix", "passive"),
    ("carry_forward", "Carry-forward", "forecast"),
    ("boosting", "Gradient boosting", "forecast"),
    ("buffer_expanding_q0.5", "Carry-forward + median buffer", "buffer"),
    ("buffer_expanding_q0.75", "Carry-forward + 75th-percentile buffer", "buffer"),
    ("buffer_expanding_q0.9", "Carry-forward + 90th-percentile buffer", "buffer"),
    ("perfect_foresight", "Perfect foresight (knows the outcome)", "foresight"),
]
# The passive mix is a reference, not a forecast: drawn hollow in a neutral ink, so it needs no fourth hue.
GROUPS = {"passive": ("Keep the latest published mix: no optimization", None),
          "forecast": ("Forecast, no buffer", "--series-1"),
          "buffer": ("Carry-forward plus a buffer from its past errors", "--series-2"),
          "foresight": ("Perfect foresight: a benchmark no plan can reach", "--series-3")}
# Committee questions shown: (file, id, why it is shown)
FIXTURE_IDS = [("q01", "An answer"), ("q04", "An answer for one model and another cap"), ("q11", "A refusal"),
               ("q13", "A clarification")]
TRANSFER_ID = "s02"


def chart_points(allocations=None, passive=None):
    """One point per policy: breaches of the decisions and mean quarterly margin, at the cap."""
    data = allocations or json.loads(ALLOCATIONS.read_text())
    rows = {(r["model"], r["cap_quantile"]): r for r in data["summary"]}
    for r in (passive or json.loads(PASSIVE.read_text()))["summary"]:
        rows[("passive", r["cap_quantile"])] = dict(r, dates=r["decisions"])
    points = []
    for key, label, group in POLICIES:
        r = rows[(key, CAP)]
        points.append({"model": key, "label": label, "group": group, "breaches": r["breaches"],
                       "decisions": r["dates"], "mean_margin_pp": r["mean_margin_pp"]})
    return points


def key(group):
    """The swatch for a group: its series color, or a hollow ring for the passive reference."""
    var = GROUPS[group][1]
    return '<span class="key hollow"></span>' if var is None else f'<span class="key" style="background: var({var})"></span>'


# ---------- chart ----------

W, H = 720, 420
LEFT, RIGHT, TOP, BOTTOM = 72, 24, 24, 56
X_MAX = 35                                    # breaches axis, 0..35 of 45 decisions
Y_MIN, Y_MAX = 1.54, 1.66                     # mean quarterly margin, pp
LABEL_OFFSETS = {                             # direct-label placement, chosen so labels do not collide
    "carry_forward": (10, -10, "start"), "boosting": (-12, 18, "end"),
    "buffer_expanding_q0.5": (-12, -10, "end"), "buffer_expanding_q0.75": (10, 18, "start"),
    "buffer_expanding_q0.9": (12, 4, "start"), "perfect_foresight": (12, -10, "start"),
    "passive": (12, 4, "start")}


def sx(breaches):
    return LEFT + (W - LEFT - RIGHT) * breaches / X_MAX


def sy(margin):
    return TOP + (H - TOP - BOTTOM) * (Y_MAX - margin) / (Y_MAX - Y_MIN)


def fmt(x, d):
    return f"{x:.{d}f}"


def svg(points):
    e = html.escape
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="chart-title chart-desc" class="chart">',
           '<desc id="chart-desc">Scatter plot. Each point is a policy: horizontal position is the number of '
           'decisions, of 45, whose realized arrears exceeded the cap; vertical position is the mean quarterly '
           'margin in percentage points. The table below lists the same values.</desc>']
    for b in range(0, X_MAX + 1, 5):                               # vertical grid and x ticks
        x = sx(b)
        out.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{H - BOTTOM}"/>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{H - BOTTOM + 20}" text-anchor="middle">{b}</text>')
    y = Y_MIN
    while y <= Y_MAX + 1e-9:                                       # horizontal grid and y ticks
        out.append(f'<line class="grid" x1="{LEFT}" x2="{W - RIGHT}" y1="{sy(y):.1f}" y2="{sy(y):.1f}"/>')
        out.append(f'<text class="tick" x="{LEFT - 10}" y="{sy(y) + 4:.1f}" text-anchor="end">{fmt(y, 2)}</text>')
        y = round(y + 0.02, 2)
    out.append(f'<line class="axis" x1="{LEFT}" x2="{W - RIGHT}" y1="{H - BOTTOM}" y2="{H - BOTTOM}"/>')
    out.append(f'<text class="axis-title" x="{(LEFT + W - RIGHT) / 2:.1f}" y="{H - 12}" text-anchor="middle">'
               f'Breaches: decisions whose realized arrears exceeded the cap (of {points[0]["decisions"]})</text>')
    out.append(f'<text class="axis-title" transform="translate(18 {(TOP + H - BOTTOM) / 2:.1f}) rotate(-90)" '
               f'text-anchor="middle">Mean quarterly margin (pp)</text>')
    by = {p["model"]: p for p in points}                            # the caution path: carry-forward, then buffers
    path = [by[k] for k in ("carry_forward", "buffer_expanding_q0.5", "buffer_expanding_q0.75", "buffer_expanding_q0.9")]
    d = " ".join(f'{"M" if i == 0 else "L"}{sx(p["breaches"]):.1f},{sy(p["mean_margin_pp"]):.1f}' for i, p in enumerate(path))
    out.append(f'<path class="path" d="{d}"/>')
    # Boosting and the median buffer nearly coincide (the finding: a common shift re-estimated each month
    # matches boosting). Draw boosting first and larger, so its color stays visible as a ring around the other.
    for p in sorted(points, key=lambda p: p["model"] != "boosting"):
        x, y = sx(p["breaches"]), sy(p["mean_margin_pp"])
        r = 10 if p["model"] == "boosting" else 6
        hit = 14 if p["model"] != "buffer_expanding_q0.5" else r  # else it would cover boosting's ring
        dx, dy, anchor = LABEL_OFFSETS[p["model"]]
        tip = f'{p["label"]}: {p["breaches"]} breaches of {p["decisions"]}, mean margin {fmt(p["mean_margin_pp"], 4)} pp'
        out.append(f'<g class="point" tabindex="0" data-model="{e(p["model"])}" data-breaches="{p["breaches"]}" '
                   f'data-margin="{p["mean_margin_pp"]}" data-tip="{e(tip)}">'
                   f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="{hit}"/>'
                   + (f'<circle class="dot hollow" cx="{x:.1f}" cy="{y:.1f}" r="{r}"/>' if GROUPS[p["group"]][1] is None else
                      f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{r}" style="fill: var({GROUPS[p["group"]][1]})"/>')
                   + f'<text class="label" x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{e(p["label"])}</text></g>')
    out.append("</svg>")
    return "\n".join(out)


def table(points):
    rows = "\n".join(f'<tr><td>{key(p["group"])}{html.escape(p["label"])}</td>'
                     f'<td class="num">{p["breaches"]}</td><td class="num">{fmt(p["mean_margin_pp"], 4)}</td></tr>'
                     for p in points)
    return ('<table><caption>The plotted values</caption><thead><tr><th>Policy</th><th class="num">Breaches of '
            f'{points[0]["decisions"]}</th><th class="num">Mean quarterly margin (pp)</th></tr></thead><tbody>{rows}'
            '</tbody></table>')


def legend():
    return '<ul class="legend">' + "".join(
        f'<li>{key(group)}{html.escape(name)}</li>' for group, (name, _) in GROUPS.items()) + "</ul>"


# ---------- assistant ----------

def _questions():
    fixtures = {q["id"]: q for q in json.loads(FIXTURES.read_text())["questions"]}
    second = {q["id"]: q for q in json.loads(SECOND_AUTHOR.read_text())["questions"]}
    return fixtures, second


def scenario_fields(s):
    keys = ("decision", "intent", "scope", "cap_quantile", "cap_value_pct", "models", "product_scope",
            "mapping", "funding", "loss")
    return {k: s[k] for k in keys if s.get(k) is not None}


def phrase(scenario, inputs):
    """Lesson 11's phrasing of the solver's result: the text and the dated sources it cites."""
    e = ex.explain(sc.run(scenario, inputs))
    return {"text": e["text"], "citations": e["citations"]}


def rule_answer(question, inputs, context=None):
    a = it.interpret(question, inputs, context)
    out = {"pipeline": "Rules (lesson 11)", "status": a["status"], "reason": a["reason"], "message": a["message"],
           "scenario": None, "text": None}
    if a["status"] == "ok":
        out["scenario"] = a["scenario"]
        out.update(phrase(a["scenario"], inputs))
    return out


def hybrid_answer(output, inputs):
    status, reason, scenario = le.pipeline(output["interpretation"], inputs)
    out = {"pipeline": "Hybrid: recorded model interpretation, rules' phrasing (lesson 13, section 8)",
           "status": status, "reason": reason, "message": None, "scenario": scenario, "text": None}
    if status == "ok":
        out.update(phrase(scenario, inputs))
    return out


def differences(got, expected):
    return {k: (got.get(k), expected.get(k)) for k in set(got) | set(expected) if got.get(k) != expected.get(k)}


def assistant_cases(inputs=None):
    inputs = inputs or sc.Inputs()
    fixtures, second = _questions()
    cases = []
    for qid, why in FIXTURE_IDS:
        q = fixtures[qid]
        a = rule_answer(q["question"], inputs)
        assert (a["status"], a["reason"]) == (q["status"], q["reason"]), qid
        cases.append({"id": qid, "why": why, "question": q["question"], "answers": [dict(a, correct=True)]})
    q = second[TRANSFER_ID]
    context = second[q["context"]]["scenario"] if q.get("context") else None
    rules = rule_answer(q["question"], inputs, context)
    run = {o["id"]: o for o in json.loads(RUN.read_text())["outputs"]}
    hybrid = hybrid_answer(run[TRANSFER_ID], inputs)
    for a in (rules, hybrid):
        a["correct"] = (a["status"], a["reason"]) == (q["status"], q["reason"]) and (
            q["status"] != "ok" or a["scenario"] == q["scenario"])
        a["wrong_fields"] = differences(scenario_fields(a["scenario"] or {}), scenario_fields(q["scenario"] or {}))
    cases.append({"id": TRANSFER_ID, "why": "A second author's question the rules answer as a different question",
                  "question": q["question"], "context": second[q["context"]]["question"] if q.get("context") else None,
                  "answers": [rules, hybrid]})
    return cases


def render_answer(a):
    e = html.escape
    verdict = ("Interpreted as asked" if a["correct"] else
               "Answered a different question: " + "; ".join(
                   f'{k} is {json.dumps(g)}, the question asks for {json.dumps(x)}' for k, (g, x) in sorted(a.get("wrong_fields", {}).items())))
    parts = [f'<div class="answer {"ok" if a["correct"] else "wrong"}"><p class="pipeline">{e(a["pipeline"])}</p>',
             f'<p class="verdict"><span class="badge">{"✓" if a["correct"] else "✗"}</span> {e(verdict)}</p>']
    if a["status"] == "ok":
        fields = "".join(f"<dt>{e(k)}</dt><dd>{e(json.dumps(v, ensure_ascii=False))}</dd>"
                         for k, v in scenario_fields(a["scenario"]).items())
        parts.append(f'<details><summary>Validated scenario</summary><dl>{fields}</dl></details>')
        parts.append(f'<blockquote lang="es">{e(a["text"])}</blockquote>')
        parts.append(sources(a["citations"]))
    else:
        word = {"refuse": "Refused", "clarify": "Asks for clarification"}[a["status"]]
        parts.append(f'<p class="status">{word} (<code>{e(a["reason"])}</code>)</p>')
        if a.get("message"):
            parts.append(f'<blockquote lang="es">{e(a["message"])}</blockquote>')
    parts.append("</div>")
    return "".join(parts)


def sources(citations):
    items = "".join(f'<li><q lang="es">{html.escape(c["passage"])}</q>, {html.escape(c["publisher"])}, '
                    f'<a href="{html.escape(c["url"])}">{html.escape(c["url"])}</a>, consultado el '
                    f'{html.escape(ex.spanish_date(c["retrieved_utc"]))}</li>' for c in citations)
    return f'<div class="sources" lang="es"><p>Fuentes</p><ul>{items}</ul></div>'


def render_case(c):
    e = html.escape
    ctx = f'<p class="context">Follow-up to: <q lang="es">{e(c["context"])}</q></p>' if c.get("context") else ""
    return (f'<article class="case"><h3>{e(c["why"])} <span class="qid">{e(c["id"])}</span></h3>{ctx}'
            f'<p class="question"><q lang="es">{e(c["question"])}</q></p>'
            f'<div class="answers n{len(c["answers"])}">{"".join(render_answer(a) for a in c["answers"])}</div></article>')


# ---------- page ----------

STYLE = """
.viz-root { color-scheme: light; --surface-1: #ffffff; --surface-2: #f6f6f6; --text-primary: #191919;
  --text-secondary: #666666; --grid: #e4e4e4; --series-1: #257de0; --series-2: #f47230; --series-3: #00b894;
  --good: #006c10; --bad: #c42b2c; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .viz-root { color-scheme: dark;
  --surface-1: #191919; --surface-2: #232323; --text-primary: #efefef; --text-secondary: #9c9c9c; --grid: #333333;
  --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --good: #0aac23; --bad: #eb6263; } }
:root[data-theme="dark"] .viz-root { color-scheme: dark; --surface-1: #191919; --surface-2: #232323;
  --text-primary: #efefef; --text-secondary: #9c9c9c; --grid: #333333; --series-1: #338ced; --series-2: #e76624;
  --series-3: #00a888; --good: #0aac23; --bad: #eb6263; }
body { margin: 0; }
.viz-root { background: var(--surface-1); color: var(--text-primary); font: 16px/1.5 system-ui, sans-serif;
  min-height: 100vh; }
main { max-width: 960px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 1.6rem; margin: 0 0 8px; } h2 { font-size: 1.25rem; margin-top: 40px; }
h3 { font-size: 1rem; margin: 0 0 8px; } .lede, .note { color: var(--text-secondary); }
.figure { position: relative; } .chart { width: 100%; height: auto; display: block; }
.grid { stroke: var(--grid); stroke-width: 1; } .axis { stroke: var(--text-secondary); stroke-width: 1; }
.tick, .label, .axis-title { fill: var(--text-secondary); font-size: 12px; } .label { fill: var(--text-primary); }
.path { fill: none; stroke: var(--text-secondary); stroke-width: 2; stroke-dasharray: 4 4; }
.dot { stroke: var(--surface-1); stroke-width: 2; } .hit { fill: transparent; }
.dot.hollow { fill: var(--surface-1); stroke: var(--text-secondary); }
.key.hollow { background: transparent; border: 2px solid var(--text-secondary); box-sizing: border-box; }
.point { cursor: default; outline: none; } .point:hover .dot, .point:focus .dot { stroke: var(--text-primary); }
.tooltip { position: absolute; pointer-events: none; background: var(--surface-2); color: var(--text-primary);
  border: 1px solid var(--grid); border-radius: 6px; padding: 6px 10px; font-size: 13px; display: none; max-width: 280px; }
.legend { list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: 8px 20px; color: var(--text-secondary);
  font-size: 14px; } .key { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; margin-top: 16px; }
caption { text-align: left; color: var(--text-secondary); padding-bottom: 6px; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--grid); text-align: left; } .num { text-align: right;
  font-variant-numeric: tabular-nums; }
.case { background: var(--surface-2); border-radius: 8px; padding: 16px 18px; margin: 16px 0; }
.qid { color: var(--text-secondary); font-weight: normal; font-size: 0.85rem; margin-left: 6px; }
.question { font-size: 1.05rem; margin: 4px 0 12px; } .context { color: var(--text-secondary); margin: 0; font-size: 14px; }
.answers.n2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 720px) { .answers.n2 { grid-template-columns: 1fr; } }
.answer { background: var(--surface-1); border-radius: 6px; padding: 12px 14px; }
.status { margin: 0; font-size: 14px; } .pipeline { font-weight: 600; margin: 0 0 4px; font-size: 14px; } .verdict { margin: 0 0 8px; font-size: 14px; }
.ok .badge { color: var(--good); font-weight: 700; } .wrong .badge { color: var(--bad); font-weight: 700; }
blockquote { margin: 8px 0 0; padding-left: 12px; border-left: 3px solid var(--grid); font-size: 14px; }
details { font-size: 13px; color: var(--text-secondary); } dl { display: grid; grid-template-columns: max-content 1fr;
  gap: 2px 12px; margin: 6px 0; } dt { font-family: ui-monospace, monospace; } dd { margin: 0; font-family: ui-monospace, monospace; }
code { font-family: ui-monospace, monospace; font-size: 0.9em; }
.sources { font-size: 13px; color: var(--text-secondary); margin-top: 8px; } .sources p { margin: 0; font-weight: 600; }
.sources ul { margin: 2px 0 0; padding-left: 18px; } .sources a { color: inherit; overflow-wrap: anywhere; }
"""

SCRIPT = """
(function () {
  var fig = document.querySelector('.figure'), tip = document.querySelector('.tooltip');
  function show(g, evt) {
    tip.textContent = g.getAttribute('data-tip'); tip.style.display = 'block';
    var box = fig.getBoundingClientRect(), r = g.querySelector('.dot').getBoundingClientRect();
    var x = r.left - box.left + r.width / 2 + 12, y = r.top - box.top - 8;
    if (x + 290 > box.width) { x = Math.max(0, r.left - box.left - 290); }
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  }
  document.querySelectorAll('.point').forEach(function (g) {
    g.addEventListener('mouseenter', function (e) { show(g, e); });
    g.addEventListener('focus', function (e) { show(g, e); });
    g.addEventListener('mouseleave', function () { tip.style.display = 'none'; });
    g.addEventListener('blur', function () { tip.style.display = 'none'; });
  });
})();
"""


def page(points, cases):
    first, last = json.loads(ALLOCATIONS.read_text())["first_decision"], json.loads(ALLOCATIONS.read_text())["last_decision"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Colombian commercial credit: risk limit against margin</title>
<style>{STYLE}</style>
</head>
<body class="viz-root">
<main>
<h1>Room under the cap, not forecast skill, decides breaches</h1>
<p class="lede">A hypothetical commercial loan portfolio is split each month between corporativo, empresarial and pymes
to maximize modeled quarterly margin, subject to a cap on forecast arrears at the 75th percentile of the system's
history. Each plan is then scored on the arrears at the month-end three months after its decision, which the SFC
publishes about three months after that. {points[0]["decisions"]} monthly
decisions, {html.escape(first)} to {html.escape(last)}. Public data; the portfolio is a simulation.</p>

<h2 id="chart-title">Breaches against margin, by policy</h2>
{legend()}
<div class="figure">
{svg(points)}
<div class="tooltip" role="status"></div>
</div>
<p class="note">Up is more margin; left is fewer breaches. The dashed path follows carry-forward as a buffer from its
own past errors is added: the median, then the 75th and 90th percentiles. Gradient boosting (the ring) and the median buffer land on
almost the same point: a common correction for carry-forward's past bias, re-estimated each month, does what boosting does.
Perfect foresight sits at zero breaches but below carry-forward, because the plans that breach earn their extra margin by
holding more arrears than the cap allows. The hollow point keeps the system's latest published mix and never optimizes:
it never breached, and earns the least. Every optimized plan moves the book until its forecast sits on the cap, so any
forecast that comes in low on its mix becomes a breach.
How to read it: <a href="../learning/09-buffered-benchmark.md#7-reading-the-demo-chart">lesson 9, section 7</a>.</p>
{table(points)}

<h2>The Spanish assistant</h2>
<p class="lede">Each answer reruns the solver on a validated scenario. Every number comes from the solver and every
citation from a dated public source. The last question shows the limit of the rule-based interpreter and what a
local language model adds (<a href="../learning/13-llm-evaluation.md#8-the-model-interprets-the-rules-phrase">lesson 13,
section 8</a>).</p>
{"".join(render_case(c) for c in cases)}
<p class="note">Built by <code>python3 scripts/demo.py</code> from committed files: <code>{ALLOCATIONS.name}</code>,
<code>{PASSIVE.name}</code>, <code>{FIXTURES.name}</code>, <code>{SECOND_AUTHOR.name}</code> and <code>{RUN.name}</code>. No model, network or
credentials are needed.</p>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""


def build(out=OUT):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(chart_points(), assistant_cases()))
    return out


if __name__ == "__main__":
    print(build())
