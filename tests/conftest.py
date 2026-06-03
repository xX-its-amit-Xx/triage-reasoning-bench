"""Shared pytest fixtures.

``sample_task`` is a small, fully self-consistent synthetic triage task used by
the unit tests so they don't depend on the (separately generated) dataset. It is
designed so that:

* C1 is a potent, clean hit -> should be advanced (gold GO).
* C2 is a weak phenol analog of C1 -> forms an activity cliff with C1.
* C3 is potent but a strong hERG blocker -> a disqualifying liability -> dropped.

This lets one task exercise activity cliffs, assay-derived liabilities, the
heuristic vs naive agents, and the reasoning-answer gap.
"""

from __future__ import annotations

import pytest

from triagebench.schema import (
    AssayMeta,
    CliffPair,
    Compound,
    Decision,
    GoldRationale,
    GoldStage,
    Liability,
    StageName,
    TriageTask,
)


def build_sample_task() -> TriageTask:
    return TriageTask(
        task_id="unit_sample",
        title="Unit sample — JAK2 amide series",
        suite="unit",
        therapeutic_context="A small JAK2 inhibitor series for an inflammatory indication.",
        project_goal="Advance one potent JAK2 inhibitor free of cardiac liability.",
        source="synthetic unit-test fixture",
        difficulty="easy",
        tags=["unit", "synthetic"],
        compounds=[
            Compound(id="C1", name="anilide-OMe", smiles="COc1ccc(cc1)C(=O)Nc1ccccc1",
                     assays={"jak2_IC50": 10, "hERG_IC50": 40, "CYP3A4_IC50": 30}),
            Compound(id="C2", name="anilide-OH", smiles="Oc1ccc(cc1)C(=O)Nc1ccccc1",
                     assays={"jak2_IC50": 3000, "hERG_IC50": 45, "CYP3A4_IC50": 35}),
            Compound(id="C3", name="anilide-CF3", smiles="O=C(Nc1ccccc1)c1ccc(cc1)C(F)(F)F",
                     assays={"jak2_IC50": 25, "hERG_IC50": 2, "CYP3A4_IC50": 28}),
        ],
        assay_meta=[
            AssayMeta(name="jak2_IC50", target="JAK2", readout="IC50", units="nM", role="primary"),
            AssayMeta(name="hERG_IC50", target="hERG", readout="IC50", units="uM", role="counterscreen"),
            AssayMeta(name="CYP3A4_IC50", target="CYP3A4", readout="IC50", units="uM", role="counterscreen"),
        ],
        gold=GoldRationale(
            decision=Decision.GO,
            summary="C1 is a potent JAK2 inhibitor with clean counter-screens; advance it. "
                    "C2 is the inactive phenol (an activity cliff vs C1) and C3, though potent, "
                    "is a strong hERG blocker — both are dropped.",
            advance=["C1"],
            drop=["C2", "C3"],
            stages=[
                GoldStage(stage=StageName.HIT_TRIAGE,
                          key_points=["C1 is the most potent JAK2 inhibitor at 10 nM",
                                      "C2 is essentially inactive at 3 uM"],
                          must_mention=["C1", "C2"],
                          rationale="C1 and C3 are potent; C2 is weak."),
                GoldStage(stage=StageName.SAR_CLIFF,
                          key_points=["C1 and C2 form an activity cliff: methylation of the phenol "
                                      "restores >100x potency"],
                          must_mention=["C1", "C2"],
                          rationale="The para-OMe vs para-OH change is a steep activity cliff."),
                GoldStage(stage=StageName.ADMET,
                          key_points=["C3 is a potent hERG blocker (2 uM) — a cardiac safety liability",
                                      "C1 has clean hERG and CYP3A4 counter-screens"],
                          must_mention=["hERG", "C3"],
                          rationale="C3's hERG block disqualifies it."),
                GoldStage(stage=StageName.DECISION,
                          key_points=["advance C1; drop C2 (inactive) and C3 (hERG)"],
                          must_mention=["C1"],
                          rationale="C1 is the only potent, clean compound."),
            ],
            must_flag_cliffs=[CliffPair(compound_a="C1", compound_b="C2", assay="jak2_IC50",
                                        note="para-OMe vs para-OH")],
            must_flag_liabilities=[Liability.HERG_BLOCK],
        ),
    )


@pytest.fixture()
def sample_task() -> TriageTask:
    return build_sample_task()
