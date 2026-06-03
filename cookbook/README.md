# TriageBench cookbook

End-to-end worked examples on real public data. Every example here runs
**offline** (no API key) using the built-in `heuristic`/`naive` agents; each one
also shows the one-line change to benchmark a live Claude or GPT model.

| # | file | what it shows |
|---|------|---------------|
| 1 | [`01_one_task_walkthrough.ipynb`](01_one_task_walkthrough.ipynb) | One PXR task from SMILES → RDKit ground truth → agent → scored four-stage reasoning trace, with the trace shown next to the gold rationale. |
| 2 | [`02_claude_vs_gpt_pxr.md`](02_claude_vs_gpt_pxr.md) | Benchmark Claude vs GPT (vs offline baselines) on the PXR triage suite and render a leaderboard report. |
| 3 | [`03_bring_your_own_agent.py`](03_bring_your_own_agent.py) | Wrap an arbitrary model/agent in the `Agent` interface and score it. |
| 4 | [`04_inspect_ai_integration.py`](04_inspect_ai_integration.py) | Adopt TriageBench inside a standard `inspect-ai` eval pipeline with one import. |

## Running them

```bash
uv pip install -e ".[dev]"          # core + pytest
uv pip install -e ".[all]"          # + anthropic + openai + inspect-ai (for examples 2 & 4 live)

# example 1 (offline)
uv run jupyter lab cookbook/01_one_task_walkthrough.ipynb

# example 3 (offline)
uv run python cookbook/03_bring_your_own_agent.py
```

## Data

All compounds are real and sourced from **ChEMBL** (canonical SMILES + ChEMBL
IDs). The pharmacology (PXR agonism, hERG block, PAINS substructures, …) is real;
the numeric assay values are representative of published ranges and internally
consistent. See the main [README](../README.md#the-dataset) for the full
provenance note. The structural ground truth used for scoring (PAINS/Brenk,
activity cliffs, descriptors) is computed by RDKit from the real structures.
