# Colombian commercial credit-risk simulator

Can a three-month delinquency forecast improve the allocation of a hypothetical Colombian commercial loan portfolio? Compare the same linear program under a carry-forward forecast and a learned forecast. Evaluate both decisions against subsequently observed portfolio-level arrears. A Spanish-language assistant will run scenarios and explain the solver's results.

This is independent personal research using public Colombian data. The portfolio, margins, funding costs and risk limits are simulation assumptions. No customer records or internal bank materials belong here.

## Learn the methods

Start with the [worked lesson](docs/learning/01-balances-to-decisions.md) and the [learning guide](docs/learning/README.md). Each milestone couples implementation with financial definitions, derivations, assumptions and exercises for a computer scientist.

## Resume in any coding tool

Open this checkout, read [AGENTS.md](AGENTS.md) and [HANDOFF.md](HANDOFF.md), then take the task marked **Next**. Claude Code and Gemini CLI have entry files pointing to the same instructions. For a web chat, give the session access to this private repository or attach the current checkout.

Suggested prompt: “Read AGENTS.md and HANDOFF.md. Complete the Next task, run its checks, and update the handoff with the evidence and next step.”

## Run the current code

From the repository root, using Python 3.9+ and Git:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/coverage.py
```

To freeze and replay the data or compare the published Excel figures, follow the [snapshot commands](docs/data.md#check-against-dated-sfc-releases). The tests run offline. The second command queries the public SFC endpoint, prints a JSON summary for January 2015 through September 2026 and requires internet access. The historical comparison and exact selection rules are in [docs/data.md](docs/data.md). The model, optimizer and assistant are planned milestones.

The intended development machine is an Apple Silicon Mac with 64 GB of memory. The bootstrap uses the Python standard library. The numerical pipeline should remain runnable without a model-provider account.
