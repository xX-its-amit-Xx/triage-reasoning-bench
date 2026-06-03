from __future__ import annotations

import pytest
from pydantic import ValidationError

from triagebench.schema import (
    AgentDecision,
    Decision,
    ReasoningTrace,
    StageName,
    StageReasoning,
    TriageTask,
)


def test_sample_task_validates(sample_task: TriageTask):
    assert sample_task.task_id == "unit_sample"
    assert sample_task.compound("C1").name == "anilide-OMe"
    assert {a.name for a in sample_task.assay_meta} == {"jak2_IC50", "hERG_IC50", "CYP3A4_IC50"}


def test_public_dict_strips_gold(sample_task: TriageTask):
    pub = sample_task.public_dict()
    assert "gold" not in pub
    assert pub["task_id"] == "unit_sample"
    assert sample_task.gold.decision == Decision.GO  # original untouched


def test_task_rejects_undeclared_assay(sample_task: TriageTask):
    data = sample_task.model_dump(mode="json")
    data["compounds"][0]["assays"]["mystery_assay"] = 1.0
    with pytest.raises(ValidationError):
        TriageTask.model_validate(data)


def test_task_rejects_unknown_gold_compound(sample_task: TriageTask):
    data = sample_task.model_dump(mode="json")
    data["gold"]["advance"] = ["C99"]
    with pytest.raises(ValidationError):
        TriageTask.model_validate(data)


def test_agent_decision_is_lenient_to_extra_keys():
    dec = AgentDecision.model_validate(
        {"task_id": "t", "decision": "GO", "surprise": 1,
         "reasoning": {"stages": [{"stage": "hit_triage", "observations": ["x"], "extra": 9}]}}
    )
    assert dec.decision == Decision.GO
    assert dec.reasoning.stages[0].stage == StageName.HIT_TRIAGE


def test_reasoning_trace_rejects_duplicate_stage():
    with pytest.raises(ValidationError):
        ReasoningTrace(stages=[StageReasoning(stage=StageName.ADMET),
                               StageReasoning(stage=StageName.ADMET)])


def test_reasoning_completeness():
    tr = ReasoningTrace(stages=[StageReasoning(stage=s) for s in StageName])
    assert tr.completeness == 1.0
    tr2 = ReasoningTrace(stages=[StageReasoning(stage=StageName.HIT_TRIAGE)])
    assert tr2.completeness == 0.25


def test_confidence_bounds():
    with pytest.raises(ValidationError):
        AgentDecision(task_id="t", decision=Decision.GO, confidence=1.5)
