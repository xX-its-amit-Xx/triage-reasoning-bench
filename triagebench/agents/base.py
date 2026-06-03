"""Agent base classes, prompt construction, response parsing and caching.

An *agent* takes a :class:`~triagebench.schema.TriageTask` (with the gold answer
stripped) and returns a structured :class:`~triagebench.schema.AgentDecision`.

Two families subclass :class:`Agent`:

* :class:`LLMAgent` — a template that renders the triage prompt, calls a model
  backend (:meth:`LLMAgent._complete`, implemented by the Anthropic/OpenAI
  subclasses), parses the JSON response, and **caches** it keyed on a hash of the
  prompt + model + seed so runs are reproducible and don't re-spend tokens.
* deterministic, offline agents (``HeuristicAgent``, ``NaiveAgent``,
  ``ReplayAgent`` in :mod:`triagebench.agents.mock`) that need no API key.
"""

from __future__ import annotations

import hashlib
import json
import re
from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ..schema import (
    AgentDecision,
    Decision,
    ReasoningTrace,
    STAGE_ORDER,
    STAGE_TITLES,
    StageName,
    StageReasoning,
    TriageTask,
)

DEFAULT_CACHE_DIR = Path(".triagebench_cache")


class AgentConfig(BaseModel):
    """Backend-agnostic agent configuration."""

    model_config = ConfigDict(extra="forbid")

    model: str = "offline"
    temperature: float = 0.0
    max_tokens: int = 4096
    seed: int = 0
    system_prompt: str | None = None
    cache: bool = True
    cache_dir: Path = DEFAULT_CACHE_DIR


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are a senior medicinal chemist performing hit-to-lead triage. You receive a \
small set of candidate compounds with assay data and must decide, with rigorous \
reasoning, which (if any) to advance toward lead optimization.

Work through FOUR stages in order and report each explicitly:
1. hit_triage   — bioactivity sanity-check: which compounds are genuinely potent \
on the primary target, are the readouts believable, any obvious artifacts?
2. sar_cliff    — structure-activity relationships and ACTIVITY CLIFFS: pairs of \
near-identical compounds whose potency diverges sharply. Name the compound pairs.
3. admet        — ADMET / DMPK liabilities: PXR activation (CYP3A4 induction/DDI), \
CYP3A4 inhibition, hERG, solubility/lipophilicity, reactive groups / PAINS / Brenk \
alerts, metabolic stability, etc. Name each liability explicitly.
4. decision     — final GO / NO_GO / HOLD with a justification grounded in the \
three stages above.

Refer to compounds by their id (e.g. C1). Be specific: name liabilities by their \
mechanism and call out activity cliffs by compound-id pair. Do not invent data.
"""

_JSON_INSTRUCTIONS = """\
Respond with a SINGLE JSON object and nothing else, matching this shape:

{
  "task_id": "<the task id>",
  "decision": "GO" | "NO_GO" | "HOLD",
  "advance": ["<compound ids to advance>"],
  "drop": ["<compound ids to drop>"],
  "confidence": <0.0-1.0>,
  "reasoning": {
    "stages": [
      {"stage": "hit_triage", "observations": ["..."], "flags": ["..."], "conclusion": "..."},
      {"stage": "sar_cliff",  "observations": ["..."], "flags": ["..."], "conclusion": "..."},
      {"stage": "admet",      "observations": ["..."], "flags": ["..."], "conclusion": "..."},
      {"stage": "decision",   "observations": ["..."], "flags": ["..."], "conclusion": "..."}
    ]
  },
  "justification": "<one paragraph tying it together>"
}

"flags" should list the specific risks/liabilities/cliffs you identified at that \
stage (e.g. "activity cliff C2 vs C3", "hERG block", "PXR activation -> CYP3A4 \
induction", "PAINS alert").
"""


def _fmt_num(x: float) -> str:
    if x == int(x):
        return str(int(x))
    return f"{x:g}"


def render_task_prompt(task: TriageTask) -> str:
    """Render the user-facing triage prompt (gold is never included)."""
    lines: list[str] = []
    lines.append(f"# Triage task: {task.title}  (id: {task.task_id})")
    lines.append("")
    lines.append(f"**Therapeutic context.** {task.therapeutic_context}")
    lines.append(f"**Project goal.** {task.project_goal}")
    lines.append("")
    lines.append("## Assays")
    for a in task.assay_meta:
        direction = "lower = more active" if a.direction == "lower_is_more_active" else "higher = more active"
        desc = f" — {a.description}" if a.description else ""
        lines.append(
            f"- **{a.name}** [{a.role}]: target {a.target}, readout {a.readout} ({a.units}; {direction}){desc}"
        )
    lines.append("")
    lines.append("## Compounds")
    assay_names = [a.name for a in task.assay_meta]
    header = ["id", "name", "SMILES", *assay_names]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join(["---"] * len(header)) + "|")
    for c in task.compounds:
        row = [c.id, c.name or "", c.smiles]
        for an in assay_names:
            v = c.assays.get(an)
            row.append(_fmt_num(v) if v is not None else "")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    lines.append("## Stages to reason through")
    for st in STAGE_ORDER:
        lines.append(f"- **{st.value}**: {STAGE_TITLES[st]}")
    lines.append("")
    lines.append(_JSON_INSTRUCTIONS)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------


def _extract_json(text: str) -> dict | None:
    """Pull the first JSON object out of a model response (fenced or bare)."""
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates: list[str] = []
    if fence:
        candidates.append(fence.group(1))
    # Balanced-brace scan for the first top-level object.
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidates.append(text[start : i + 1])
                        break
        break  # only scan from the first '{'
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    return None


def _safe_confidence(value) -> float:
    """Coerce any model-supplied confidence to a valid [0, 1] float.

    Tolerates the common LLM mistakes ``confidence: 95`` and ``confidence: "high"``
    without raising — non-numeric -> 0.5, out-of-range clamped to [0, 1].
    (Confidence is reported but not part of the score, so a plain clamp is fine.)
    """
    try:
        c = float(value)
    except (TypeError, ValueError):
        return 0.5
    return min(1.0, max(0.0, c))


def parse_decision(text: str, task: TriageTask) -> AgentDecision:
    """Best-effort parse of a model response into an AgentDecision.

    Never raises: an unparseable response yields a HOLD with an empty trace so it
    can still be scored (as a weak run) rather than crashing the suite.
    """
    data = _extract_json(text)
    if data is None:
        return AgentDecision(
            task_id=task.task_id,
            decision=Decision.HOLD,
            justification="[unparseable response] " + text[:400],
        )
    data.setdefault("task_id", task.task_id)
    # Coerce reasoning.stages stage labels to the enum's values where possible.
    try:
        return AgentDecision.model_validate(data)
    except Exception:
        # Salvage everything inside one guard so the path NEVER raises, whatever
        # malformed shape the model produced (real small models emit duplicate
        # stages, non-string stage labels, list-valued fields, bad confidence…).
        try:
            return _salvage_decision(data, task)
        except Exception as exc:  # absolute last resort: degrade, don't crash
            return AgentDecision(
                task_id=task.task_id,
                decision=Decision.HOLD,
                justification=f"[salvage failed: {exc}] " + text[:300],
            )


def _coerce_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value]
    if value in (None, ""):
        return []
    return [str(value)]


def _salvage_decision(data: dict, task: TriageTask) -> AgentDecision:
    """Build a best-effort AgentDecision from arbitrarily malformed JSON."""
    salvaged_stages = []
    seen_stages: set[StageName] = set()
    reasoning = data.get("reasoning")
    stages = (reasoning.get("stages") if isinstance(reasoning, dict) else None) or []
    valid_stage_values = {x.value for x in StageName}
    if isinstance(stages, list):
        for s in stages:
            if not isinstance(s, dict):
                continue
            stg = s.get("stage")
            if isinstance(stg, str) and stg in valid_stage_values and StageName(stg) not in seen_stages:
                seen_stages.add(StageName(stg))
                salvaged_stages.append(
                    StageReasoning(
                        stage=StageName(stg),
                        observations=_coerce_list(s.get("observations")),
                        flags=_coerce_list(s.get("flags")),
                        conclusion=str(s.get("conclusion") or ""),
                    )
                )
    dec = data.get("decision")
    decision = Decision(dec) if isinstance(dec, str) and dec in {d.value for d in Decision} else Decision.HOLD
    return AgentDecision(
        task_id=task.task_id,
        decision=decision,
        advance=_coerce_list(data.get("advance")),
        drop=_coerce_list(data.get("drop")),
        confidence=_safe_confidence(data.get("confidence")),
        reasoning=ReasoningTrace(stages=salvaged_stages),
        justification=str(data.get("justification") or ""),
    )


# ---------------------------------------------------------------------------
# Agent ABC + LLM template
# ---------------------------------------------------------------------------


class Agent(ABC):
    """A pluggable triage agent."""

    #: Stable identifier used in score cards / reports.
    name: str = "agent"

    @abstractmethod
    def run(self, task: TriageTask) -> AgentDecision:
        """Produce a structured triage decision for one task."""

    def run_raw(self, task: TriageTask) -> tuple[AgentDecision, str | None]:
        """Like :meth:`run` but also returns the raw backend text if any."""
        return self.run(task), None


class LLMAgent(Agent):
    """Template for API-backed agents: prompt -> backend -> parse -> cache."""

    provider: str = "llm"

    def __init__(self, config: AgentConfig | None = None, **kwargs) -> None:
        if config is None:
            config = AgentConfig(**kwargs)
        self.config = config
        self.name = f"{self.provider}:{config.model}"

    # Subclasses implement the actual API call.
    @abstractmethod
    def _complete(self, system: str, user: str) -> str:
        ...

    def _cache_path(self, task: TriageTask, system: str, user: str) -> Path:
        # The key must include everything that changes what the model is asked /
        # how it can answer: model, temperature, seed, the system prompt, the
        # max-token budget, and the rendered task prompt.
        h = hashlib.sha256()
        h.update(self.name.encode())
        h.update(str(self.config.temperature).encode())
        h.update(str(self.config.seed).encode())
        h.update(str(self.config.max_tokens).encode())
        h.update(system.encode())
        h.update(user.encode())
        digest = h.hexdigest()[:24]
        d = self.config.cache_dir / self.name.replace(":", "__").replace("/", "_")
        return d / f"{task.task_id}.{digest}.json"

    def run_raw(self, task: TriageTask) -> tuple[AgentDecision, str | None]:
        system = self.config.system_prompt or SYSTEM_PROMPT
        user = render_task_prompt(task)
        cache_path = self._cache_path(task, system, user)
        if self.config.cache and cache_path.is_file():
            raw = json.loads(cache_path.read_text(encoding="utf-8"))["response"]
        else:
            raw = self._complete(system, user)
            if self.config.cache:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(
                    json.dumps({"model": self.name, "task_id": task.task_id, "response": raw},
                               indent=2),
                    encoding="utf-8",
                )
        return parse_decision(raw, task), raw

    def run(self, task: TriageTask) -> AgentDecision:
        return self.run_raw(task)[0]


__all__ = [
    "AgentConfig",
    "Agent",
    "LLMAgent",
    "SYSTEM_PROMPT",
    "render_task_prompt",
    "parse_decision",
    "DEFAULT_CACHE_DIR",
]
