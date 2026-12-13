# Colombian commercial credit-risk simulator

Can a three-month forecast of commercial arrears improve how a hypothetical Colombian loan portfolio is split between three company-size segments? The project solves the same linear program with a carry-forward forecast and with learned forecasts, and scores each plan on the arrears at the month-end three months after the decision, which the SFC publishes about three months after that. A Spanish assistant reruns scenarios and explains them, with checks that every number comes from the solver and every citation from a dated public source.

**What it found** ([one page](docs/findings.md)):

1. No learned model forecasts arrears reliably better than carry-forward, which assumes they stay where they are. Two variants picked or tested after the fact are slightly ahead on one error measure, and breach the cap more often.
2. Room under the cap matters more than forecast skill. At the 75th-percentile cap, carry-forward breached the cap on 29 of 45 decisions, because optimizing moves the book until the forecast sits on the cap. Carry-forward plus the 90th percentile of its own past errors breached on 2, for 0.058 points of quarterly margin. Simply keeping the current system mix breached on none, for 0.098 points less than carry-forward.
3. The rule-based assistant interprets its own 30 questions correctly. On a second author's 20 it gets 9 right, and 9 others it answers as a different question.
4. A local language model (Qwen4) interprets all 20 of the second author's questions correctly and answers 18 as asked, a significant gain over the rules. It also wrote a number or source the checks could not verify in 10 of its 30 explanations. Letting the model interpret and the rules explain answers all 20 as asked.

This is independent personal research on public Colombian data. The portfolio, margins, funding costs and risk limits are simulation assumptions. No customer records or internal bank materials belong here.

## See it

`python3 scripts/demo.py` builds [a static page](docs/demo/index.html) from committed files, offline: breaches against margin for each policy, and the Spanish assistant answering committee questions, including one where the rules misread the question and the language-model interpreter does not. Open it from a clone in a browser.

## Learn the methods

The [learning guide](docs/learning/README.md) orders thirteen lessons written for a computer scientist learning credit risk. Each lesson has definitions, derivations, a worked example and an exercise with its solution.

## Resume in any coding tool

Read [AGENTS.md](AGENTS.md) and [HANDOFF.md](HANDOFF.md), then take the task marked **Next**. Claude Code and Gemini CLI have entry files pointing to the same instructions.

## Run

Use Python 3.9+ with only the standard library, from the repository root. Each command reproduces a report in docs/ that its lesson explains.

```sh
python3 -m unittest discover -s tests -v
snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
python3 scripts/coverage.py --replay "$snapshot"
python3 scripts/compare_archives.py "$snapshot"
python3 scripts/modeling_table.py "$snapshot"
python3 scripts/baseline.py "$snapshot"
python3 scripts/ridge.py "$snapshot"
python3 scripts/components.py "$snapshot"
python3 scripts/boosting.py "$snapshot"   # several minutes; uses every core
python3 scripts/boosting.py "$snapshot" --primary-ablation --workers 10
python3 scripts/archives.py replay        # downloads 34 MB of SFC workbooks once
python3 scripts/realtime.py "$snapshot"   # about six minutes; uses every core
python3 scripts/calibration.py data/reference/calibration-17e9e8d16307.json.gz "$snapshot"   # add --products all_products for the sensitivity
python3 scripts/allocation.py "$snapshot"   # about five minutes; --calibration docs/calibration-2026-12-05.json for all products
python3 scripts/bridge.py data/reference/bridge-5f17716a9bbb.json.gz
python3 scripts/assistant_eval.py > docs/assistant-eval-2026-12-07.json
python3 scripts/macro_eval.py "$snapshot" > docs/macro-predictors-2026-12-07.json
python3 scripts/macro_eval.py "$snapshot" --allocation > docs/macro-allocation-2026-12-07.json
python3 scripts/llm_eval.py RUN.json docs/assistant-questions-2026-12-07.json docs/second-author/questions-2026-12-08.json   # scores a recorded model run
```

Everything runs offline from the committed SFC snapshot. Three kinds of command need the network:
- `archives.py replay` downloads 34 MB of SFC workbooks once, with SHA-256 checks.
- `macro_fetch.py` downloads DANE's ISE releases once.
- The `*_fetch.py` scripts refetch their sources.

How to fetch a later vintage is in [the data audit](docs/data.md#replay-from-a-clean-checkout). No model-provider account is needed. A language-model run is recorded once by the project owner, and lesson 13 explains how.
