from __future__ import annotations

from triagebench.agents import HeuristicAgent, NaiveAgent
from triagebench.scoring import RubricScorer, score_task, summarize


def test_heuristic_scores_well(sample_task):
    dec = HeuristicAgent().run(sample_task)
    card = score_task(sample_task, dec, model="heuristic")
    assert card.decision_correct  # heuristic should reach the gold GO/advance-C1
    assert card.cliff_awareness_recall == 1.0
    assert card.liability_recall == 1.0
    assert card.reasoning_rubric_mean >= 1.5
    assert not card.reasoning_answer_gap


def test_naive_shows_reasoning_answer_gap(sample_task):
    """The headline behaviour: right call, but for the wrong reasons."""
    dec = NaiveAgent().run(sample_task)
    card = score_task(sample_task, dec, model="naive")
    assert card.decision_correct  # naive advances the most potent compound (C1) -> correct
    assert card.cliff_awareness_recall == 0.0  # never noticed the cliff
    assert card.liability_recall == 0.0  # never flagged hERG
    assert card.reasoning_answer_gap  # => flagged as a reasoning-answer gap


def test_heuristic_beats_naive_overall(sample_task):
    h = score_task(sample_task, HeuristicAgent().run(sample_task))
    n = score_task(sample_task, NaiveAgent().run(sample_task))
    assert h.overall > n.overall


def test_decision_component_partial_credit(sample_task):
    scorer = RubricScorer()
    assert scorer._decision_component(sample_task.gold.decision, sample_task.gold.decision) == 1.0
    from triagebench.schema import Decision
    # HOLD is "between" GO and NO_GO
    assert scorer._decision_component(Decision.HOLD, Decision.GO) == 0.4
    assert scorer._decision_component(Decision.NO_GO, Decision.GO) == 0.0


def test_summarize(sample_task):
    cards = [score_task(sample_task, HeuristicAgent().run(sample_task), model="heuristic")]
    s = summarize("heuristic", cards)
    assert s.n_tasks == 1
    assert 0.0 <= s.mean_overall <= 1.0
    assert s.decision_accuracy in (0.0, 1.0)
