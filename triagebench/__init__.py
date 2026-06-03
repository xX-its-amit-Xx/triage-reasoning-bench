"""TriageBench — benchmark LLM agents on small-molecule hit-to-lead triage reasoning.

The package grades two things for every triage task:

1. the **final decision** (advance / drop / hold which compounds), and
2. the **reasoning trace** that produced it, stage by stage, against an
   expert-written, RDKit-verified *gold rationale*.

Top-level imports are kept light: ``import triagebench`` only pulls in
:mod:`triagebench.schema` (pydantic). The RDKit feature layer, the scorer and the
model backends are imported lazily on first attribute access so the schema and
dataset loaders work even in a minimal environment.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

__version__ = "0.1.0"

# Eagerly load the schema (cheap, pydantic-only) so the most common symbols are
# available without a lazy hop.
from .schema import (  # noqa: E402
    AgentDecision,
    Compound,
    Decision,
    GoldRationale,
    ReasoningTrace,
    ScoreCard,
    StageName,
    StageReasoning,
    TriageTask,
)

# Map of attribute name -> (submodule, symbol) resolved lazily on first use. This
# keeps heavyweight imports (RDKit, anthropic, openai, inspect-ai) out of the
# import path until they are actually needed.
_LAZY: dict[str, tuple[str, str]] = {
    "compute_features": ("triagebench.features", "compute_features"),
    "FeatureReport": ("triagebench.features", "FeatureReport"),
    "score_task": ("triagebench.scoring", "score_task"),
    "RubricScorer": ("triagebench.scoring", "RubricScorer"),
    "load_task": ("triagebench.datasets", "load_task"),
    "load_suite": ("triagebench.datasets", "load_suite"),
    "list_tasks": ("triagebench.datasets", "list_tasks"),
    "list_suites": ("triagebench.datasets", "list_suites"),
    "get_agent": ("triagebench.agents", "get_agent"),
    "HeuristicAgent": ("triagebench.agents", "HeuristicAgent"),
    "run_suite": ("triagebench.harness", "run_suite"),
}

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .datasets import list_suites, list_tasks, load_suite, load_task
    from .features import FeatureReport, compute_features
    from .harness import run_suite
    from .scoring import RubricScorer, score_task


def __getattr__(name: str) -> Any:
    target = _LAZY.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module, symbol = target
    return getattr(import_module(module), symbol)


def __dir__() -> list[str]:
    return sorted(list(globals().keys()) + list(_LAZY.keys()))


__all__ = [
    "__version__",
    # schema
    "TriageTask",
    "Compound",
    "AgentDecision",
    "ReasoningTrace",
    "StageReasoning",
    "StageName",
    "Decision",
    "GoldRationale",
    "ScoreCard",
    # lazy
    "compute_features",
    "FeatureReport",
    "score_task",
    "RubricScorer",
    "load_task",
    "load_suite",
    "list_tasks",
    "list_suites",
    "get_agent",
    "HeuristicAgent",
    "run_suite",
]
