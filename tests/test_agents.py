from __future__ import annotations

import json

import pytest

from triagebench.agents import HeuristicAgent, NaiveAgent, get_agent
from triagebench.agents.base import parse_decision, render_task_prompt
from triagebench.agents.mock import ReplayAgent
from triagebench.schema import AgentDecision, Decision, StageName


def test_registry_offline():
    assert isinstance(get_agent("heuristic"), HeuristicAgent)
    assert isinstance(get_agent("naive"), NaiveAgent)


def test_ollama_and_fallback_specs(monkeypatch):
    from triagebench.agents import fallback_spec
    a = get_agent("ollama:llama3.2:1b")
    assert a.provider == "ollama" and a.name == "ollama:llama3.2:1b"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert fallback_spec("qwen2.5:1.5b") == "ollama:qwen2.5:1.5b"
    assert get_agent("auto:qwen2.5:1.5b").provider == "ollama"  # no keys -> ollama
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert fallback_spec().startswith("openai:")  # a key -> prefer that provider


def test_registry_infers_provider_without_key(monkeypatch):
    # We can construct the agent object without a key; it only fails when run.
    a = get_agent("claude-sonnet-4-6")
    assert a.provider == "anthropic"
    b = get_agent("gpt-4o")
    assert b.provider == "openai"


def test_prompt_excludes_gold(sample_task):
    prompt = render_task_prompt(sample_task)
    assert "C1" in prompt and "JAK2" in prompt
    assert sample_task.gold.summary not in prompt  # gold never leaks into the prompt


def test_heuristic_returns_valid_decision(sample_task):
    dec = HeuristicAgent().run(sample_task)
    assert isinstance(dec, AgentDecision)
    assert dec.reasoning.completeness == 1.0  # all four stages present
    assert dec.stage(StageName.ADMET) is not None


def test_parse_decision_good_json(sample_task):
    payload = {
        "task_id": sample_task.task_id, "decision": "NO_GO", "advance": [], "drop": ["C1"],
        "confidence": 0.9,
        "reasoning": {"stages": [{"stage": "hit_triage", "observations": ["o"], "flags": [], "conclusion": "c"}]},
        "justification": "j",
    }
    text = "Here is my answer:\n```json\n" + json.dumps(payload) + "\n```\nDone."
    dec = parse_decision(text, sample_task)
    assert dec.decision == Decision.NO_GO
    assert dec.drop == ["C1"]


def test_parse_decision_garbage_is_hold(sample_task):
    dec = parse_decision("I refuse to answer in JSON.", sample_task)
    assert dec.decision == Decision.HOLD  # never raises; degrades to a scoreable HOLD
    assert dec.task_id == sample_task.task_id


@pytest.mark.parametrize("conf,expected", [(95, 1.0), (1.5, 1.0), ("high", 0.5), (-2, 0.0)])
def test_parse_decision_tolerates_bad_confidence(sample_task, conf, expected):
    """The salvage path must never raise on an out-of-range/non-numeric confidence."""
    payload = {"task_id": sample_task.task_id, "decision": "GO", "advance": ["C1"],
               "confidence": conf, "reasoning": {"stages": [
                   {"stage": "hit_triage", "observations": ["o"]}]}}
    dec = parse_decision(json.dumps(payload), sample_task)  # must not raise
    assert dec.decision == Decision.GO
    assert dec.confidence == expected


@pytest.mark.parametrize("payload", [
    {"decision": "GO", "reasoning": {"stages": [{"stage": ["decision"], "conclusion": "x"}]}},
    {"decision": ["GO"], "reasoning": {"stages": []}},
    {"decision": "GO", "advance": "C1", "reasoning": ["not", "a", "dict"]},
    {"decision": "GO", "reasoning": {"stages": "nope"}},
    {"decision": "WAT", "confidence": [1, 2], "reasoning": {"stages": [{"stage": "admet"}]}},
])
def test_parse_decision_never_raises_on_malformed(sample_task, payload):
    """Real small models emit list-valued fields, bad enums, non-dict reasoning, etc."""
    payload = dict(payload, task_id=sample_task.task_id)
    dec = parse_decision(json.dumps(payload), sample_task)  # must not raise
    assert dec.task_id == sample_task.task_id
    assert isinstance(dec.confidence, float)


def test_parse_decision_dedupes_duplicate_stages(sample_task):
    """A real small model emitted two 'decision' stages; salvage must dedupe, not crash."""
    payload = {"task_id": sample_task.task_id, "decision": "NO_GO",
               "reasoning": {"stages": [
                   {"stage": "decision", "conclusion": "a"},
                   {"stage": "decision", "conclusion": "b"},  # duplicate stage
                   {"stage": "hit_triage", "observations": ["x"]}]}}
    dec = parse_decision(json.dumps(payload), sample_task)  # must not raise
    assert [s.stage for s in dec.reasoning.stages].count(StageName.DECISION) == 1
    assert dec.decision == Decision.NO_GO


def test_cache_key_includes_system_prompt_and_max_tokens(sample_task):
    from triagebench.agents.anthropic import AnthropicAgent
    from triagebench.agents.base import AgentConfig

    a = AnthropicAgent(config=AgentConfig(model="claude-x", system_prompt="prompt A"))
    b = AnthropicAgent(config=AgentConfig(model="claude-x", system_prompt="prompt B"))
    c = AnthropicAgent(config=AgentConfig(model="claude-x", system_prompt="prompt A", max_tokens=1234))
    user = "same user prompt"
    pa = a._cache_path(sample_task, "prompt A", user)
    pb = b._cache_path(sample_task, "prompt B", user)
    pc = c._cache_path(sample_task, "prompt A", user)
    assert pa != pb  # different system prompts -> different cache key
    assert pa != pc  # same system but different max_tokens -> different cache key


def test_replay_agent(tmp_path, sample_task):
    rec = {"task_id": sample_task.task_id, "decision": "GO", "advance": ["C1"], "drop": ["C2", "C3"],
           "reasoning": {"stages": []}, "justification": "replayed"}
    (tmp_path / f"{sample_task.task_id}.json").write_text(json.dumps(rec), encoding="utf-8")
    agent = ReplayAgent(tmp_path, model_name="replay-test")
    dec = agent.run(sample_task)
    assert dec.decision == Decision.GO
    assert agent.name == "replay-test"


def test_replay_missing_fixture_raises(tmp_path, sample_task):
    with pytest.raises(FileNotFoundError):
        ReplayAgent(tmp_path).run(sample_task)
