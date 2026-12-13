"""Record one run of a local language model on the assistant's questions.

The model takes the place of lesson 11's interpreter and phraser. For each question:

1. interpreter prompt -> the model returns {"status", "reason", "scenario"};
2. the scenario goes through scenario.normalize and scenario.validate, and the solver runs,
   exactly as scripts/llm_eval.py will redo it;
3. phraser prompt with the solver output -> {"text", "claims", "citations"}.

Everything the model returned is written to one JSON file, with the prompts, the raw
responses, the server's model list and the settings, for scripts/llm_eval.py to score.
The server must be local (localhost, 127.0.0.1 or ::1) and speak the OpenAI-compatible
chat API, as llama-server, mlx_lm.server, LM Studio and oMLX do. A server that asks for its
own local key gets it from the environment variable named by --api-key-env; the key is sent
only to that local server and is never written to the run file.
Follow-ups get the expected scenario of their context question (the fixtures' context rule).

Usage, with a server already running:
    python3 scripts/llm_record.py --model NAME --revision REPO@COMMIT --out docs/llm-run-YYYY-MM-DD.json \
        docs/assistant-questions-2026-12-07.json [docs/second-author/questions-....json]
See docs/learning/13-llm-evaluation.md.
"""

import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from . import explain as ex
    from . import llm_eval as le
    from . import scenario as sc
else:
    import explain as ex
    import llm_eval as le
    import scenario as sc

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
REFUSALS = {
    "fecha_fuera_de_rango": "the date or year lies outside the calibrated decisions",
    "resultado_no_publicado": "an outcome is asked for a decision whose arrears three months later are not published",
    "banco_no_calculado": "a bank other than Bancolombia",
    "configuracion_no_disponible_por_banco": "Bancolombia with a mapping, funding or loss other than the defaults",
    "limite_fuera_de_rango": "a cap value outside the recorded range, or a cap percentile other than 50, 75 or 90",
    "modelo_no_disponible": "a forecasting model with no recorded forecast (for example ARIMA), or a buffer "
                            "quantile other than the median, 75 or 90",
    "opcion_no_disponible": "a mapping, funding or loss basis that was not computed",
    "fuera_de_alcance": "not a question about the simulated allocations (for example investment advice)",
}
CLARIFICATIONS = {
    "falta_fecha": "no date, or only a year, even in a follow-up",
    "fecha_no_es_cierre": "a date that is not a month-end",
    "varias_fechas": "more than one date",
    "limite_ambiguo": "two caps, or a percentage that is not clearly the arrears cap",
}


def interpreter_prompt(inputs):
    d = sc.DEFAULTS
    lo, hi = inputs.cap_range
    return f"""You map a Spanish question from a credit committee to a scenario for a portfolio allocation solver.
Answer with one JSON object and nothing else: {{"status": "ok" | "clarify" | "refuse", "reason": code or null, "scenario": object or null}}.

Scenario fields (omit a field, or set it to null, to take its default):
- "decision": the month-end of the decision, "YYYY-MM-DD". Calibrated month-ends run from {inputs.decisions[0]} to {inputs.decisions[-1]}. No default.
- "intent": "allocation" (which allocation each model suggested), "outcome" (what happened: realized arrears three months later, known for decisions up to {inputs.last_outcome}), or "why_changed" (why the allocation changed when overdrafts and business credit cards are excluded from the lending rates). Default "{d['intent']}".
- "scope": "system" (all banks) or "bank_7" (Bancolombia). Default "{d['scope']}".
- "cap_quantile": the arrears cap as a historical percentile, "0.5", "0.75" or "0.9". Default "{d['cap_quantile']}".
- "cap_value_pct": the arrears cap as a number in percent, from {lo} to {hi}. Set it only when the question states a value, and then set "cap_quantile" to null.
- "models": a list from {json.dumps(list(sc.MODELS + sc.EXTRA_MODELS))}. The buffer models are carry-forward plus the median ("q0.5") or the 75th or 90th percentile of its past errors, over all history ("expanding") or recent history ("recent"). Default: {json.dumps(d['models'])}.
- "product_scope": "matched" (rates without overdrafts and business credit cards) or "all_products". Default "{d['product_scope']}".
- "mapping": "by_size" or "by_credit_type". Default "{d['mapping']}".
- "funding": "average_cuif" (average funding cost) or "marginal_cdt" (marginal cost, CDT rates). Default "{d['funding']}".
- "loss": "performing", "performing_arrears_scaled" or "all_allowance". Default "{d['loss']}".

Rules:
- A field the question does not mention takes its default, or, in a follow-up, the previous scenario's value.
- A choice the question states is used exactly, or the question is refused or sent back for clarification. Never replace a stated choice with a default.
- Refuse (status "refuse") with one of these reasons: {json.dumps(REFUSALS, ensure_ascii=False)}.
- Ask for clarification (status "clarify") with one of these reasons: {json.dumps(CLARIFICATIONS, ensure_ascii=False)}.
- A refusal takes precedence over a clarification.
- With status "ok", give the full scenario, with "reason" null. Otherwise "scenario" is null."""


def interpreter_message(question, context):
    previous = ("Previous scenario (this is a follow-up): " + json.dumps(context, ensure_ascii=False) + "\n"
                if context else "")
    return f"{previous}Question: {question}"


def phraser_prompt():
    sources = json.loads(ex.SOURCES.read_text())
    listed = {k: {"publisher": sources[k]["publisher"], "title": sources[k]["title"],
                  "description": sources[k]["description"], "used_for": sources[k].get("role", "")}
              for k in ex.PASSAGES}
    return f"""You explain a solved portfolio allocation to a Colombian credit committee, in Spanish.
You receive the solver output as JSON. Answer with one JSON object and nothing else:
{{"text": "...", "claims": [...], "citations": [...]}}

- "text": a short explanation in Spanish for the committee: the decision, the cap, each model's allocation by segment and its estimated margin, whether the cap binds and its shadow price, and, if present, the realized arrears and the excess over the cap. Write numbers with a decimal comma and no thousands separator. Segments: "19" corporativo, "20" empresarial, "21" pymes. Do not put source names, URLs or dates of retrieval in the text.
- "claims": one record for every number written in the text, except the day and year of the decision and a percentile: {{"version": the key under "versions", "model": a plan's "model" or null for a version-level field, "segment": a segment key, a margin-gap key such as "21-20", or null, "field": the field name in the output, "value": the number as written, with a decimal point, "decimals": the number of decimals written}}. Version-level fields: cap_pct, margins_pp (by segment), realized_pct (by segment), margin_gaps_pp (by gap). Plan fields: shares_pct and forecast_pct (by segment), margin_pp, shadow_price_pp_per_pp, forecast_arrears_pct, realized_arrears_pct, excess_pp, breach_pp. Every number in the text must be a value of the output at the key you claim, rounded to the decimals you write.
- "citations": the public sources the numbers rest on, each {{"source": id, "field": "title" or "description", "passage": an exact substring of that field}}. Sources: {json.dumps(listed, ensure_ascii=False)}."""


def phraser_message(result):
    return "Solver output: " + json.dumps(result, ensure_ascii=False)


def parse_json(text):
    """The first JSON object in a reply, after removing any <think>...</think> block. None if absent."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


class Server:
    """An OpenAI-compatible chat server on this machine."""

    def __init__(self, base_url, model, temperature=0.0, seed=0, max_tokens=4096, timeout=600, api_key=None,
                 reasoning_effort=None):
        host = urlparse(base_url).hostname
        if host not in LOCAL_HOSTS:
            raise ValueError(f"{base_url} is not a local server; only {', '.join(LOCAL_HOSTS)} are allowed")
        self.base_url, self.model = base_url.rstrip("/"), model
        self.settings = {"temperature": temperature, "seed": seed, "max_tokens": max_tokens}
        if reasoning_effort:  # sent the way oMLX and other Qwen chat templates read it, and recorded
            self.settings["chat_template_kwargs"] = {"reasoning_effort": reasoning_effort}
        self.timeout = timeout
        # No proxy, even if HTTP_PROXY is set: the requests, and the local key, stay on this machine.
        self._open = build_opener(ProxyHandler({})).open
        self._headers = {"Content-Type": "application/json"}
        if api_key:
            self._headers["Authorization"] = f"Bearer {api_key}"

    def models(self):
        with self._open(Request(self.base_url + "/models", headers=self._headers), timeout=30) as r:
            return json.load(r)

    def __call__(self, system, user):
        body = json.dumps({"model": self.model, "messages": [{"role": "system", "content": system},
                                                             {"role": "user", "content": user}],
                           **self.settings}).encode()
        request = Request(self.base_url + "/chat/completions", data=body, headers=self._headers)
        with self._open(request, timeout=self.timeout) as r:
            reply = json.load(r)
        return reply["choices"][0]["message"]["content"], reply.get("model")


def record(questions, complete, inputs=None):
    """Run every question through `complete(system, user) -> (text, model)`; return the outputs."""
    inputs = inputs or sc.Inputs()
    by_id = {q["id"]: q for q in questions}
    system_i, system_p = interpreter_prompt(inputs), phraser_prompt()
    outputs = []
    for q in questions:
        context = by_id[q["context"]]["scenario"] if q.get("context") else None
        started = time.time()
        raw_i, served = complete(system_i, interpreter_message(q["question"], context))
        out = {"id": q["id"], "served_model": served, "raw_interpretation": raw_i,
               "interpretation": parse_json(raw_i), "phrasing": None, "raw_phrasing": None}
        status, _, scenario = le.pipeline(out["interpretation"], inputs)
        if status == "ok":
            raw_p, _ = complete(system_p, phraser_message(sc.run(scenario, inputs)))
            out["raw_phrasing"], out["phrasing"] = raw_p, parse_json(raw_p)
        out["seconds"] = round(time.time() - started, 1)
        outputs.append(out)
    return {"interpreter": system_i, "phraser": system_p}, outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("questions", type=Path, nargs="+")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--model", required=True, help="the model name the server expects")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revision", required=True,
                        help="where the weights come from, e.g. a Hugging Face repo and commit, or a file's SHA-256")
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--api-key-env", help="environment variable holding the local server's own key, if any")
    parser.add_argument("--reasoning-effort", help="reasoning effort for models that have one (e.g. low, high)")
    args = parser.parse_args()
    questions = [q for path in args.questions for q in json.loads(path.read_text())["questions"]]
    key = os.environ.get(args.api_key_env) if args.api_key_env else None
    if args.api_key_env and not key:
        raise SystemExit(f"{args.api_key_env} is not set")
    server = Server(args.base_url, args.model, max_tokens=args.max_tokens, api_key=key,
                    reasoning_effort=args.reasoning_effort)
    listed = server.models()
    recorded = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prompts, outputs = record(questions, server)
    run = {"provider": "local", "model": args.model, "weights": args.revision, "recorded_utc": recorded, "server": args.base_url,
           "server_models": listed, "settings": server.settings, "questions_files": [p.name for p in args.questions],
           "prompts": prompts, "outputs": outputs}
    args.out.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(le.summarize(le.evaluate(run, questions)), indent=1))


if __name__ == "__main__":
    main()
