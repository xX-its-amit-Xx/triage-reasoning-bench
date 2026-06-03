"""Cookbook 4 — adopt TriageBench inside an inspect-ai eval pipeline.

If you already run evals with the UK AISI `inspect-ai` framework, TriageBench
plugs in as a single ready-made `Task`. The whole integration is one import:

    from triagebench.harness import triage_task

This file shows both the Python entry point and the equivalent CLI command.

Run (needs the inspect extra + a model key):
    uv pip install -e ".[inspect,anthropic]"
    uv run --no-sync python cookbook/04_inspect_ai_integration.py

Or straight from the inspect CLI (no Python needed):
    inspect eval triagebench.harness:triage_task --model anthropic/claude-opus-4-6 -T suite=pxr
"""

from __future__ import annotations


def main() -> None:
    try:
        from inspect_ai import eval as inspect_eval
    except ImportError:
        print("inspect-ai is not installed. Install it with:\n"
              "  uv pip install -e \".[inspect]\"\n"
              "Then re-run, or use the CLI:\n"
              "  inspect eval triagebench.harness:triage_task --model <provider/model> -T suite=pxr")
        return

    from triagebench.harness import triage_task

    # `triage_task(suite=...)` builds an inspect Task whose dataset is the
    # TriageBench suite (gold hidden), whose solver asks the model for the
    # structured triage JSON, and whose scorer is TriageBench's rubric — reporting
    # overall / decision_accuracy / reasoning_rubric / cliff_recall / liability_recall.
    task = triage_task(suite="pxr")

    # Choose any inspect-supported model. Requires the matching API key.
    model = "anthropic/claude-opus-4-6"  # or "openai/gpt-4o", "google/gemini-...", etc.
    print(f"Running inspect-ai eval on {len(task.dataset)} PXR tasks with {model} ...")
    logs = inspect_eval(task, model=model)
    print("Done. Inspect view the results with:  inspect view")
    _ = logs


if __name__ == "__main__":
    main()
