# Working on this repository

1. Read README.md for the research question, HANDOFF.md for current state, and the evidence linked by the active task. Run `git status --short --branch` and inspect recent commits and any existing edits before continuing.
2. Pick the single **Next** task in HANDOFF.md unless the user requests a different priority. Its acceptance criteria describe what must be demonstrated. If the next session starts mid-task, inspect the saved changes and resume from the recorded checkpoint.
3. Keep analyses reproducible with public sources, reporting cutoffs, units and exact commands. Keep assumptions for the hypothetical portfolio explicit. Use calendar splits, respect publication delays, and avoid training on labels that had not matured by the forecast origin.
4. Use real public data wherever it exists, and cite the source and retrieval date. Never introduce an arbitrary or dummy number in a reported result. A value that must be simulated is calibrated from public data or set by a documented analytical decision, with a sensitivity check. Synthetic rows are acceptable only in unit tests that check logic. HANDOFF.md lists the sources already checked under "Real-data principle".
5. Keep fetching, forecasting and solving callable independently of the LLM. The assistant reads solver output and public reports. No subscription credentials, local transcripts or proprietary bank materials are project dependencies.
6. Before handing off, run the relevant checks. Update HANDOFF.md in the same change with completed work, the commands and results, any partial work or blockers, and one actionable next task with acceptance criteria. If you cannot finish, document a reproducible resume point. Preserve other contributors' edits. When using a remote, make completed handoffs available on the agreed branch.

README.md holds the project overview. HANDOFF.md is the only live task queue. Keep the two provider entry files as imports of this file.

## Teaching standard for every milestone

Write for a computer scientist learning finance and credit risk. Teach each new concept from its prerequisites in the same change that introduces it. Use the [learning guide](docs/learning/README.md). Define financial terms in plain language and in notation. Give the unit, time horizon, aggregation level, and public source or explicit hypothetical assumption. Map symbols to fields, functions, and outputs as these become available.

Explain how and why a model or algorithm works. State assumptions and failure cases. Derive formulas used to make decisions. For mathematical claims the project relies on, give a proof or a precise theorem reference and verify its hypotheses. For empirical claims, give the evaluation design and evidence. Include a hand-solvable example, a check with a solution, and a link from the handoff to the relevant lesson. Apply this standard to baselines, optimization and GenAI evaluation as well as to the financial quantities.
