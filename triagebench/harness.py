"""Run harness — an offline runner plus an inspect-ai integration.

Two ways to drive a benchmark:

* :func:`run_suite` / :func:`run_model` — a dependency-light runner that loops an
  agent over a suite, scores every task, and returns a :class:`RunResult` you can
  save, reload and feed to the report generator. This needs no API key when used
  with the offline agents.
* :func:`triage_task` — a `UK AISI inspect-ai <https://inspect.aisi.org.uk/>`_
  ``Task`` so existing inspect users can adopt TriageBench with one import and
  ``inspect eval triagebench.harness:triage_task --model anthropic/claude-...``.
  inspect-ai is an optional dependency, imported lazily.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .agents import Agent, get_agent
from .agents.base import render_task_prompt
from .datasets import load_suite, load_task
from .schema import AgentDecision, ScoreCard, TriageTask
from .scoring import ModelSummary, RubricScorer, summarize


# ---------------------------------------------------------------------------
# Offline runner
# ---------------------------------------------------------------------------


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    model: str
    decision: AgentDecision
    scorecard: ScoreCard
    raw_response: str | None = None


class RunResult(BaseModel):
    """All per-task records for one model over one suite, plus its summary."""

    model_config = ConfigDict(extra="forbid")

    model: str
    suite: str
    records: list[RunRecord]
    summary: ModelSummary

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> RunResult:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))

    def card(self, task_id: str) -> ScoreCard:
        for r in self.records:
            if r.task_id == task_id:
                return r.scorecard
        raise KeyError(task_id)


def run_suite(
    agent: Agent,
    tasks: list[TriageTask],
    *,
    scorer: RubricScorer | None = None,
    keep_raw: bool = True,
    suite: str = "custom",
    on_task=None,
) -> RunResult:
    """Run an agent over a list of tasks and score each one."""
    scorer = scorer or RubricScorer()
    records: list[RunRecord] = []
    for task in tasks:
        decision, raw = agent.run_raw(task)
        card = scorer.score(task, decision, model=agent.name)
        records.append(
            RunRecord(
                task_id=task.task_id,
                model=agent.name,
                decision=decision,
                scorecard=card,
                raw_response=raw if keep_raw else None,
            )
        )
        if on_task is not None:
            on_task(task, decision, card)
    summary = summarize(agent.name, [r.scorecard for r in records])
    return RunResult(model=agent.name, suite=suite, records=records, summary=summary)


def run_model(
    model_spec: str,
    suite: str = "all",
    *,
    limit: int | None = None,
    scorer: RubricScorer | None = None,
    on_task=None,
    **agent_kwargs,
) -> RunResult:
    """Resolve an agent from a spec, run it over a named suite, and score it."""
    agent = get_agent(model_spec, **agent_kwargs)
    tasks = load_suite(suite)
    if limit is not None:
        tasks = tasks[:limit]
    return run_suite(agent, tasks, scorer=scorer, suite=suite, on_task=on_task)


def run_single(model_spec: str, task_id: str, *, scorer: RubricScorer | None = None,
               **agent_kwargs) -> RunRecord:
    """Run one model on one task — handy for notebooks/drill-downs."""
    agent = get_agent(model_spec, **agent_kwargs)
    task = load_task(task_id)
    scorer = scorer or RubricScorer()
    decision, raw = agent.run_raw(task)
    card = scorer.score(task, decision, model=agent.name)
    return RunRecord(task_id=task_id, model=agent.name, decision=decision,
                     scorecard=card, raw_response=raw)


# ---------------------------------------------------------------------------
# inspect-ai integration (optional dependency, lazy import)
# ---------------------------------------------------------------------------


def _require_inspect():
    try:
        import inspect_ai  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "The inspect-ai integration needs the 'inspect' extra. Install it with:\n"
            "  pip install 'triage-reasoning-bench[inspect]'"
        ) from exc


def triage_dataset(suite: str = "all"):
    """Build an inspect-ai ``MemoryDataset`` of triage samples for a suite.

    The model never sees the gold answer: the sample input is the public prompt,
    and only the ``task_id`` is carried in metadata so the scorer can reload the
    gold from the dataset package.
    """
    _require_inspect()
    from inspect_ai.dataset import MemoryDataset, Sample

    samples = []
    for task in load_suite(suite):
        samples.append(
            Sample(
                input=render_task_prompt(task),
                target=task.gold.decision.value,
                id=task.task_id,
                metadata={"task_id": task.task_id, "suite": task.suite, "title": task.title},
            )
        )
    return MemoryDataset(samples=samples, name=f"triagebench:{suite}")


def triage_scorer_inspect():
    """An inspect-ai scorer that grades the model's JSON with TriageBench's rubric."""
    _require_inspect()
    from inspect_ai.scorer import Score, Target, mean, scorer, stderr
    from inspect_ai.solver import TaskState

    from .agents.base import parse_decision

    rubric = RubricScorer()

    @scorer(metrics={"overall": [mean(), stderr()],
                     "decision_accuracy": [mean()],
                     "reasoning_rubric": [mean()],
                     "cliff_recall": [mean()],
                     "liability_recall": [mean()]})
    def _triage_scorer():
        async def score(state: "TaskState", target: Target) -> "Score":
            task_id = state.metadata.get("task_id")
            task = load_task(task_id)
            decision = parse_decision(state.output.completion, task)
            card = rubric.score(task, decision, model=str(state.model))
            return Score(
                value={
                    "overall": card.overall,
                    "decision_accuracy": 1.0 if card.decision_correct else 0.0,
                    "reasoning_rubric": card.reasoning_rubric_mean / 3.0,
                    "cliff_recall": card.cliff_awareness_recall,
                    "liability_recall": card.liability_recall,
                },
                answer=card.decision_pred.value,
                explanation="; ".join(card.notes) or "ok",
                metadata=card.model_dump(mode="json"),
            )

        return score

    return _triage_scorer()


def triage_task(suite: str = "all"):
    """An inspect-ai ``Task`` over a TriageBench suite (the bonus integration).

    Usage::

        inspect eval triagebench.harness:triage_task --model anthropic/claude-...
    """
    _require_inspect()
    from inspect_ai import Task
    from inspect_ai.solver import generate, system_message

    from .agents.base import SYSTEM_PROMPT

    return Task(
        dataset=triage_dataset(suite),
        solver=[system_message(SYSTEM_PROMPT), generate()],
        scorer=triage_scorer_inspect(),
        name=f"triagebench-{suite}",
    )


__all__ = [
    "RunRecord",
    "RunResult",
    "run_suite",
    "run_model",
    "run_single",
    "triage_dataset",
    "triage_scorer_inspect",
    "triage_task",
]
