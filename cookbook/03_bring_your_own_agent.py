"""Cookbook 3 — bring your own agent.

TriageBench scores *any* object that implements the tiny ``Agent`` interface:
one method, ``run(task) -> AgentDecision``. This example wires up a completely
custom agent (a transparent rule-based one so it runs offline with no API key),
benchmarks it on the PXR suite alongside the built-in baselines, and prints a
leaderboard. Swap the body of ``MyAgent.run`` for a call to your own model.

Run:  uv run --no-sync python cookbook/03_bring_your_own_agent.py
"""

from __future__ import annotations

from triagebench.agents import Agent, HeuristicAgent, NaiveAgent
from triagebench.datasets import load_suite
from triagebench.features import compute_features, primary_pactivity
from triagebench.schema import (
    AgentDecision,
    Decision,
    ReasoningTrace,
    StageName,
    StageReasoning,
)
from triagebench.harness import run_suite
from triagebench.scoring import summarize


class MyAgent(Agent):
    """A minimal custom agent.

    It advances the most potent compound that the RDKit feature layer finds
    free of disqualifying liabilities, and writes a short four-stage trace. In a
    real integration you'd replace this with a prompt to your model and parse the
    response with ``triagebench.agents.base.parse_decision`` — see
    ``02_claude_vs_gpt_pxr.md``.
    """

    name = "my-rule-agent"

    DISQUALIFYING = {"PAINS", "REACTIVE_GROUP", "GENOTOXICITY", "HERG_BLOCK", "CYP_TDI"}

    def run(self, task) -> AgentDecision:
        rep = compute_features(task)
        pacts = {c.id: primary_pactivity(task, c.id) for c in task.compounds}

        def disq(cid: str) -> bool:
            return bool({l.value for l in rep.liabilities_for(cid)} & self.DISQUALIFYING)

        potent_clean = sorted(
            (c.id for c in task.compounds
             if pacts[c.id] is not None and pacts[c.id] >= 7.0 and not disq(c.id)),
            key=lambda cid: pacts[cid], reverse=True,
        )
        winner = potent_clean[0] if potent_clean else None

        # Build the four-stage trace, naming cliffs and liabilities (so the
        # cliff/liability recall metrics can credit them).
        cliffs = [f"activity cliff {c.compound_a}/{c.compound_b}" for c in rep.cliffs]
        liabs = sorted({l.value for cf in rep.compounds for l in cf.liabilities})
        stages = [
            StageReasoning(stage=StageName.HIT_TRIAGE,
                           observations=[f"{cid}: pIC50≈{pacts[cid]:.1f}" for cid in pacts if pacts[cid]],
                           conclusion=f"most potent clean hit: {winner}"),
            StageReasoning(stage=StageName.SAR_CLIFF, flags=cliffs,
                           conclusion="cliffs mark the SAR to respect" if cliffs else "flat SAR"),
            StageReasoning(stage=StageName.ADMET, flags=liabs,
                           conclusion="weigh liabilities before advancing"),
            StageReasoning(stage=StageName.DECISION,
                           conclusion=f"advance {winner}" if winner else "no clean potent hit"),
        ]
        return AgentDecision(
            task_id=task.task_id,
            decision=Decision.GO if winner else Decision.NO_GO,
            advance=[winner] if winner else [],
            drop=[c.id for c in task.compounds if c.id != winner],
            confidence=0.7,
            reasoning=ReasoningTrace(stages=stages),
            justification=f"Advance {winner}; cliffs={cliffs}; liabilities={liabs}.",
        )


def main() -> None:
    tasks = load_suite("pxr")
    results = [run_suite(a, tasks, suite="pxr")
               for a in (MyAgent(), HeuristicAgent(), NaiveAgent())]

    print(f"{'model':>14}  {'decision':>8}  {'reason/3':>8}  {'cliff':>6}  {'liab':>6}  {'gap':>5}  overall")
    for r in sorted(results, key=lambda r: r.summary.mean_overall, reverse=True):
        s = r.summary
        print(f"{r.model:>14}  {s.decision_accuracy:>7.0%}  {s.mean_reasoning_rubric:>8.2f}  "
              f"{s.mean_cliff_recall:>5.0%}  {s.mean_liability_recall:>5.0%}  "
              f"{s.reasoning_answer_gap_rate:>4.0%}  {s.mean_overall:.3f}")
    _ = summarize  # exported helper, shown for discoverability


if __name__ == "__main__":
    main()
