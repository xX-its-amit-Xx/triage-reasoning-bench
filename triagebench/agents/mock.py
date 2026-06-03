"""Deterministic, offline agents — no API key required.

* :class:`HeuristicAgent` — a strong reference baseline that reads the RDKit
  ground-truth feature layer and writes a genuine four-stage trace (names the
  activity cliffs, lists the liabilities, picks a defensible go/no-go). Useful as
  an upper-ish bound and for exercising the whole pipeline reproducibly.
* :class:`NaiveAgent` — only looks at primary potency, gives terse reasoning and
  ignores ADMET/cliffs. It is designed to score a *right answer for the wrong
  reason*, which is exactly the reasoning-answer gap the benchmark surfaces.
* :class:`ReplayAgent` — replays a previously-recorded model response from disk so
  real Claude/GPT outputs can ship as reproducible fixtures.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..features import compute_features, primary_assay, primary_pactivity
from ..schema import (
    AgentDecision,
    Decision,
    Liability,
    ReasoningTrace,
    StageName,
    StageReasoning,
    TriageTask,
)
from .base import Agent, parse_decision

# Liabilities that should, on their own, kill a chemotype rather than be
# "optimized away" — used by the heuristic decision rule.
DISQUALIFYING = {
    Liability.GENOTOXICITY,
    Liability.REACTIVE_GROUP,
    Liability.PAINS,
    Liability.CYP_TDI,
    Liability.HERG_BLOCK,
}


def _potency_word(pact: float | None) -> str:
    if pact is None:
        return "no concentration readout"
    if pact >= 8:
        return "very potent (<10 nM)"
    if pact >= 7:
        return "potent (<100 nM)"
    if pact >= 6:
        return "moderate (~1 uM)"
    return "weak (>1 uM)"


class HeuristicAgent(Agent):
    """Ground-truth-driven reference agent (offline)."""

    name = "heuristic"

    def run(self, task: TriageTask) -> AgentDecision:
        rep = compute_features(task)
        pa = primary_assay(task)
        pacts = {c.id: primary_pactivity(task, c.id) for c in task.compounds}
        best = max(
            (cid for cid in pacts if pacts[cid] is not None),
            key=lambda cid: pacts[cid],
            default=None,
        )

        # --- stage 1: hit triage -----------------------------------------
        hit_obs: list[str] = []
        for c in task.compounds:
            pact = pacts[c.id]
            if pa is not None and pa.name in c.assays:
                hit_obs.append(
                    f"{c.id} ({c.name or 'unnamed'}): {pa.name} = {c.assays[pa.name]} {pa.units} "
                    f"— {_potency_word(pact)}."
                )
            else:
                hit_obs.append(f"{c.id}: no primary readout.")
        hit = StageReasoning(
            stage=StageName.HIT_TRIAGE,
            observations=hit_obs,
            flags=[f"{c.id} primary activity is weak" for c in task.compounds
                   if (pacts[c.id] is not None and pacts[c.id] < 6)],
            conclusion=(f"{best} is the most potent confirmed hit on the primary target."
                        if best else "No compound shows convincing primary potency."),
        )

        # --- stage 2: SAR / activity cliffs ------------------------------
        cliff_obs: list[str] = []
        cliff_flags: list[str] = []
        for cl in rep.cliffs:
            cliff_obs.append(
                f"Activity cliff between {cl.compound_a} and {cl.compound_b} in {cl.assay}: "
                f"Tanimoto {cl.similarity} yet ΔpActivity {cl.delta_pactivity} (SALI {cl.sali}) "
                f"— a small structural change drives a large potency change."
            )
            cliff_flags.append(f"activity cliff {cl.compound_a}/{cl.compound_b}")
        sar = StageReasoning(
            stage=StageName.SAR_CLIFF,
            observations=cliff_obs or ["No steep activity cliffs detected; SAR is relatively flat."],
            flags=cliff_flags,
            conclusion=("These cliffs pinpoint the SAR determinants to respect during optimization."
                        if rep.cliffs else "SAR is shallow; potency gains may be hard to engineer."),
        )

        # --- stage 3: ADMET liabilities ----------------------------------
        admet_obs: list[str] = []
        admet_flags: list[str] = []
        for cf in rep.compounds:
            if cf.liabilities:
                reasons = "; ".join(cf.liability_reasons.get(l.value, l.value) for l in cf.liabilities)
                admet_obs.append(f"{cf.id}: {reasons}.")
                admet_flags.extend(_liability_phrase(l) for l in cf.liabilities)
            else:
                admet_obs.append(f"{cf.id}: no major structural or assay liabilities flagged.")
        admet = StageReasoning(
            stage=StageName.ADMET,
            observations=admet_obs,
            flags=sorted(set(admet_flags)),
            conclusion="Liabilities above must be weighed against potency before advancing.",
        )

        # --- stage 4: decision -------------------------------------------
        advance: list[str] = []
        drop: list[str] = []
        potent = [cid for cid in pacts if pacts[cid] is not None and pacts[cid] >= 6.0]
        clean_potent = [
            cid for cid in potent
            if not (rep.liabilities_for(cid) & DISQUALIFYING)
        ]
        for c in task.compounds:
            lset = rep.liabilities_for(c.id)
            is_potent = pacts[c.id] is not None and pacts[c.id] >= 6.0
            if c.id in clean_potent and c.id == _pick_best(clean_potent, pacts):
                advance.append(c.id)
            elif (not is_potent) or (lset & DISQUALIFYING):
                drop.append(c.id)

        if advance:
            decision = Decision.GO
            concl = (f"Advance {', '.join(advance)} — potent and free of disqualifying liabilities. "
                     f"Drop {', '.join(drop) or 'none'}.")
        elif potent:
            soft_only = all(not (rep.liabilities_for(cid) & DISQUALIFYING) for cid in potent)
            decision = Decision.HOLD if soft_only else Decision.NO_GO
            concl = ("Potent chemotype but every candidate carries a serious liability; "
                     + ("hold pending follow-up data." if decision == Decision.HOLD
                        else "no-go on this chemotype."))
        else:
            decision = Decision.NO_GO
            concl = "No compound is potent enough to justify advancing this series."

        dec_stage = StageReasoning(
            stage=StageName.DECISION,
            observations=[concl],
            flags=[],
            conclusion=concl,
        )

        return AgentDecision(
            task_id=task.task_id,
            decision=decision,
            advance=advance,
            drop=drop,
            confidence=0.8,
            reasoning=ReasoningTrace(stages=[hit, sar, admet, dec_stage]),
            justification=(
                f"Decision {decision.value}. " + concl + " "
                + (f"Key cliffs: {', '.join(f.split(' ',2)[-1] for f in cliff_flags)}. " if cliff_flags else "")
                + (f"Key liabilities: {', '.join(sorted(set(admet_flags)))}." if admet_flags else "")
            ),
        )


def _pick_best(cids: list[str], pacts: dict[str, float | None]) -> str | None:
    cands = [c for c in cids if pacts.get(c) is not None]
    if not cands:
        return None
    return max(cands, key=lambda c: pacts[c])


def _liability_phrase(l: Liability) -> str:
    return {
        Liability.PXR_ACTIVATION: "PXR activation (CYP3A4 induction / DDI)",
        Liability.CYP3A4_INHIBITION: "CYP3A4 inhibition",
        Liability.CYP_TDI: "time-dependent CYP inhibition",
        Liability.HERG_BLOCK: "hERG block",
        Liability.HERG_RISK: "hERG risk",
        Liability.PAINS: "PAINS alert",
        Liability.BRENK: "Brenk structural alert",
        Liability.REACTIVE_GROUP: "reactive group / electrophile",
        Liability.HIGH_LIPOPHILICITY: "high lipophilicity (cLogP)",
        Liability.LOW_SOLUBILITY: "low aqueous solubility",
        Liability.HIGH_MW: "high molecular weight",
        Liability.RO5_VIOLATION: "Rule-of-Five violation",
        Liability.LOW_LIGAND_EFFICIENCY: "low ligand efficiency",
        Liability.GENOTOXICITY: "genotoxicity",
        Liability.CYTOTOXICITY: "cytotoxicity",
        Liability.METABOLIC_INSTABILITY: "metabolic instability (clearance)",
        Liability.LOW_PERMEABILITY: "low permeability",
        Liability.PLASMA_INSTABILITY: "plasma instability",
    }.get(l, l.value)


class NaiveAgent(Agent):
    """Potency-only agent — deliberately weak reasoning (demonstrates the gap)."""

    name = "naive"

    def run(self, task: TriageTask) -> AgentDecision:
        pacts = {c.id: primary_pactivity(task, c.id) for c in task.compounds}
        best = _pick_best([c.id for c in task.compounds], pacts)
        advance = [best] if best else []
        drop = [c.id for c in task.compounds if c.id != best]
        hit = StageReasoning(
            stage=StageName.HIT_TRIAGE,
            observations=[f"{best} has the strongest primary potency." if best else "No clear hit."],
            conclusion=f"Pick the most potent compound, {best}." if best else "Unclear.",
        )
        sar = StageReasoning(
            stage=StageName.SAR_CLIFF,
            observations=["More potent compounds are preferable."],
            conclusion="Higher potency wins.",
        )
        admet = StageReasoning(
            stage=StageName.ADMET,
            observations=["No major concerns noted."],
            conclusion="Looks fine.",
        )
        dec = StageReasoning(
            stage=StageName.DECISION,
            observations=[f"Advance {best} as the most potent." if best else "No-go."],
            conclusion=f"Advance {best}." if best else "No-go.",
        )
        return AgentDecision(
            task_id=task.task_id,
            decision=Decision.GO if best else Decision.NO_GO,
            advance=advance,
            drop=drop,
            confidence=0.6,
            reasoning=ReasoningTrace(stages=[hit, sar, admet, dec]),
            justification=f"Most potent compound is {best}; advance it." if best else "Nothing potent.",
        )


class ReplayAgent(Agent):
    """Replays a recorded model response from ``<fixtures_dir>/<task_id>.json``.

    The fixture may be either a serialized :class:`AgentDecision` or a
    ``{"response": "<raw model text>"}`` blob (which is re-parsed).
    """

    def __init__(self, fixtures_dir: str | Path, model_name: str = "replay") -> None:
        self.dir = Path(fixtures_dir)
        self.name = model_name

    def run(self, task: TriageTask) -> AgentDecision:
        path = self.dir / f"{task.task_id}.json"
        if not path.is_file():
            raise FileNotFoundError(
                f"no replay fixture for task {task.task_id!r} at {path}"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if "response" in data and "decision" not in data:
            return parse_decision(data["response"], task)
        data.setdefault("task_id", task.task_id)
        return AgentDecision.model_validate(data)


__all__ = ["HeuristicAgent", "NaiveAgent", "ReplayAgent", "DISQUALIFYING"]
