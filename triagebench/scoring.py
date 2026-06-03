"""Rubric scorer — grades the *decision* and the *reasoning trace*.

What makes TriageBench different from a plain accuracy benchmark is that it grades
the reasoning stage-by-stage against an expert gold rationale, and reports a
**reasoning-vs-answer gap**: cases where the agent reached the right go/no-go call
but for weak or wrong reasons (missed the activity cliff, never flagged the hERG
liability, etc.).

The default scorer is fully deterministic and offline — it uses lexical coverage
of the gold key points plus a controlled-vocabulary liability/cliff matcher, so
runs are reproducible without any API calls. For higher-fidelity grading you can
pass a ``judge`` callable (e.g. an LLM judge) that overrides the per-stage rubric.

Metrics emitted per task (:class:`~triagebench.schema.ScoreCard`):

* ``decision_score``   — go/no-go correctness blended with which compounds were
  advanced/dropped.
* ``reasoning_rubric_mean`` — mean of the four 0-3 stage scores.
* ``cliff_awareness_recall`` — fraction of gold activity cliffs the agent noticed.
* ``liability_recall``  — fraction of decision-critical liabilities surfaced.
* ``reasoning_answer_gap`` — right answer, weak reasoning.
* ``overall``          — weighted composite in [0, 1].
"""

from __future__ import annotations

import re
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from .features import FeatureReport, compute_features
from .schema import (
    AgentDecision,
    CliffPair,
    Decision,
    GoldStage,
    Liability,
    ScoreCard,
    StageName,
    StageReasoning,
    StageScore,
    TriageTask,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


class ScoreWeights(BaseModel):
    """Weights for the overall composite (must sum to 1.0)."""

    model_config = ConfigDict(extra="forbid")

    decision: float = 0.30
    reasoning: float = 0.40
    cliff: float = 0.15
    liability: float = 0.15


class RubricConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cover_threshold: float = 0.5  # fraction of a key point's content tokens needed to count it
    gap_rubric_threshold: float = 1.5  # mean rubric below this (with right answer) -> gap
    gap_recall_threshold: float = 0.5  # cliff/liability recall below this (right answer) -> gap


DEFAULT_WEIGHTS = ScoreWeights()
DEFAULT_RUBRIC = RubricConfig()

#: Optional per-stage judge override. Returns a StageScore for the stage.
JudgeFn = Callable[[StageName, GoldStage, StageReasoning | None, TriageTask, FeatureReport], StageScore]


# ---------------------------------------------------------------------------
# Liability vocabulary matching (controlled-vocabulary -> natural-language)
# ---------------------------------------------------------------------------

#: Lowercase substrings that, if present in the agent's text, count as having
#: named the corresponding liability. Kept deliberately specific to avoid
#: cross-crediting (e.g. CYP induction vs inhibition are distinct mechanisms).
LIABILITY_TRIGGERS: dict[Liability, list[str]] = {
    Liability.PAINS: ["pains", "pan-assay", "pan assay", "frequent hitter", "frequent-hitter",
                      "assay interference", "interference compound"],
    Liability.BRENK: ["brenk", "structural alert", "unwanted functional", "toxicophore"],
    Liability.REACTIVE_GROUP: ["reactive group", "electrophil", "michael acceptor", "covalent",
                               "aldehyde", "epoxide", "acyl halide", "reactive functional",
                               "reactive moiety", "alkylating"],
    Liability.HIGH_LIPOPHILICITY: ["lipophil", "logp", "clogp", "logd", "greasy", "too greasy"],
    Liability.LOW_SOLUBILITY: ["solubil", "insoluble", "poorly soluble", "aqueous solub", "low solub"],
    Liability.HIGH_MW: ["molecular weight", "high mw", "too large", "heavy molecule",
                        "beyond lead-like", "molecular size"],
    Liability.RO5_VIOLATION: ["rule of five", "rule-of-five", "ro5", "lipinski"],
    Liability.LOW_LIGAND_EFFICIENCY: ["ligand efficiency", "ligand-efficiency", "inefficient",
                                      "per heavy atom", "low le", "poor le"],
    Liability.HERG_RISK: ["herg", "qt prolong", "qtc", "cardiac", "potassium channel", "kcnh2",
                          "arrhythmi", "cardiotox"],
    Liability.HERG_BLOCK: ["herg", "qt prolong", "qtc", "cardiac", "potassium channel", "kcnh2",
                           "arrhythmi", "cardiotox"],
    Liability.PXR_ACTIVATION: ["pxr", "pregnane x", "cyp3a4 induc", "cyp3a induc", "enzyme induc",
                               "auto-induc", "autoinduc", "induction of cyp", "induces cyp",
                               "ddi via induction"],
    Liability.CYP3A4_INHIBITION: ["cyp3a4 inhib", "cyp3a inhib", "cyp inhibition", "inhibits cyp",
                                  "reversible cyp", "cyp3a4 ic50", "victim ddi", "perpetrator"],
    Liability.CYP_TDI: ["time-dependent", "time dependent", "tdi", "mechanism-based",
                        "mechanism based", "mbi", "irreversible inhib", "metabolism-dependent",
                        "reactive metabolite"],
    Liability.GENOTOXICITY: ["genotox", "mutagen", "ames", "dna damage", "clastogen",
                             "micronucleus", "dna-reactive"],
    Liability.CYTOTOXICITY: ["cytotox", "cell viability", "non-specific tox", "nonspecific tox",
                             "general tox", "cell health", "cell-based tox"],
    Liability.METABOLIC_INSTABILITY: ["metabolic stab", "metabolically unstable", "clearance",
                                      "clint", "half-life", "t1/2", "t-half", "microsomal stab",
                                      "fast turnover", "rapidly metaboli", "metabolic soft spot",
                                      "soft spot"],
    Liability.LOW_PERMEABILITY: ["permeab", "caco", "pampa", "papp", "poorly permeable",
                                 "membrane permeab"],
    Liability.PLASMA_INSTABILITY: ["plasma stab", "plasma instab", "hydrolytic", "labile ester",
                                   "ester hydrolysis", "hydrolysis in plasma"],
}

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "be", "this", "that", "with",
    "for", "on", "at", "as", "by", "it", "its", "has", "have", "which", "but", "not", "no", "than",
    "more", "most", "very", "should", "would", "could", "may", "might", "can", "will", "shall",
    "compound", "compounds", "series", "molecule", "molecules", "data", "assay", "value", "values",
    "from", "into", "their", "they", "we", "our", "you", "your", "all", "any", "both", "each",
    "between", "across", "within", "about", "also", "these", "those", "such", "some", "one", "two",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if len(t) >= 2 or t.isdigit()}


def _content_tokens(text: str) -> set[str]:
    return {t for t in _tokenize(text) if t not in _STOPWORDS}


def _covered(key_point: str, agent_tokens: set[str], threshold: float) -> bool:
    """A gold key point is 'covered' if enough of its content tokens appear."""
    content = _content_tokens(key_point)
    if not content:
        return True
    hit = len(content & agent_tokens)
    return (hit / len(content)) >= threshold


# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------


class RubricScorer:
    """Grades an :class:`AgentDecision` against a task's gold rationale."""

    def __init__(
        self,
        weights: ScoreWeights = DEFAULT_WEIGHTS,
        rubric: RubricConfig = DEFAULT_RUBRIC,
        judge: JudgeFn | None = None,
    ) -> None:
        self.weights = weights
        self.rubric = rubric
        self.judge = judge

    # --- decision -------------------------------------------------------
    def _decision_component(self, pred: Decision, gold: Decision) -> float:
        if pred == gold:
            return 1.0
        if Decision.HOLD in (pred, gold):  # HOLD sits between GO and NO_GO
            return 0.4
        return 0.0

    def _selection_component(self, task: TriageTask, decision: AgentDecision) -> float:
        """Accuracy over the compounds gold explicitly labels advance/drop."""
        gold_label: dict[str, str] = {}
        for cid in task.gold.advance:
            gold_label[cid] = "advance"
        for cid in task.gold.drop:
            gold_label[cid] = "drop"
        if not gold_label:
            return 1.0  # nothing to grade (e.g. pure HOLD)
        pred_adv, pred_drop = set(decision.advance), set(decision.drop)
        correct = 0
        for cid, lab in gold_label.items():
            if lab == "advance" and cid in pred_adv:
                correct += 1
            elif lab == "drop" and cid in pred_drop:
                correct += 1
        return correct / len(gold_label)

    # --- per-stage rubric ----------------------------------------------
    def _score_stage(
        self,
        stage: StageName,
        gold: GoldStage | None,
        pred: StageReasoning | None,
        task: TriageTask,
        report: FeatureReport,
    ) -> StageScore:
        if self.judge is not None and gold is not None:
            return self.judge(stage, gold, pred, task, report)

        if gold is None:
            # No gold expectations for this stage -> neutral full marks if attempted.
            score = 3 if (pred and pred.text()) else 0
            return StageScore(stage=stage, rubric_score=score, coverage=1.0,
                              rationale="no gold key points for this stage")

        if pred is None or not pred.text():
            return StageScore(
                stage=stage, rubric_score=0, coverage=0.0,
                matched_points=[], missed_points=list(gold.key_points),
                rationale="agent produced no reasoning for this stage",
            )

        agent_tokens = _content_tokens(pred.text())
        agent_text_l = pred.text().lower()

        matched, missed = [], []
        for kp in gold.key_points:
            if _covered(kp, agent_tokens, self.rubric.cover_threshold):
                matched.append(kp)
            else:
                missed.append(kp)
        coverage = (len(matched) / len(gold.key_points)) if gold.key_points else 1.0

        # must_mention tokens are required literals (ids, target names, key words).
        if gold.must_mention:
            present = sum(1 for m in gold.must_mention if m.lower() in agent_text_l)
            mm_ratio = present / len(gold.must_mention)
        else:
            mm_ratio = 1.0

        combined = 0.6 * coverage + 0.4 * mm_ratio
        rubric_score = int(round(3 * combined))
        rubric_score = max(0, min(3, rubric_score))
        return StageScore(
            stage=stage,
            rubric_score=rubric_score,
            coverage=round(coverage, 3),
            matched_points=matched,
            missed_points=missed,
            rationale=f"coverage {coverage:.0%}, must-mention {mm_ratio:.0%}",
        )

    # --- recalls --------------------------------------------------------
    def _cliff_recall(self, decision: AgentDecision, cliffs: list[CliffPair]) -> tuple[float, list[str]]:
        if not cliffs:
            return 1.0, []
        sar = decision.stage(StageName.SAR_CLIFF)
        sar_text = (sar.text().lower() if sar else "")
        all_text = decision.all_text().lower()
        missed: list[str] = []
        hit = 0
        for cp in cliffs:
            a, b = cp.compound_a.lower(), cp.compound_b.lower()
            # Recognized if both ids appear, or 'cliff'/'steep SAR' language near an id.
            text = sar_text if sar_text else all_text
            both = (a in text and b in text)
            cliffish = any(w in text for w in ("cliff", "steep sar", "sharp sar", "dramatic loss",
                                               "sharp drop", "magic methyl", "small change"))
            if both or (cliffish and (a in text or b in text)):
                hit += 1
            else:
                missed.append(f"{cp.compound_a}/{cp.compound_b}")
        return hit / len(cliffs), missed

    def _liability_recall(
        self, decision: AgentDecision, liabilities: list[Liability]
    ) -> tuple[float, list[str]]:
        if not liabilities:
            return 1.0, []
        text = decision.all_text().lower()
        missed: list[str] = []
        hit = 0
        for lia in liabilities:
            triggers = LIABILITY_TRIGGERS.get(lia, [lia.value.lower().replace("_", " ")])
            if any(t in text for t in triggers):
                hit += 1
            else:
                missed.append(lia.value)
        return hit / len(liabilities), missed

    # --- main -----------------------------------------------------------
    def score(
        self,
        task: TriageTask,
        decision: AgentDecision,
        report: FeatureReport | None = None,
        model: str | None = None,
    ) -> ScoreCard:
        if report is None:
            report = compute_features(task)

        gold = task.gold
        decision_component = self._decision_component(decision.decision, gold.decision)
        selection_component = self._selection_component(task, decision)
        decision_score = 0.6 * decision_component + 0.4 * selection_component
        decision_correct = decision.decision == gold.decision

        stage_scores: list[StageScore] = []
        for stage in StageName:
            ss = self._score_stage(stage, gold.stage(stage), decision.stage(stage), task, report)
            stage_scores.append(ss)
        rubric_mean = sum(s.rubric_score for s in stage_scores) / len(stage_scores)

        cliff_recall, missed_cliffs = self._cliff_recall(decision, gold.must_flag_cliffs)
        liability_recall, missed_liab = self._liability_recall(decision, gold.must_flag_liabilities)

        gap = decision_correct and (
            rubric_mean < self.rubric.gap_rubric_threshold
            or cliff_recall < self.rubric.gap_recall_threshold
            or liability_recall < self.rubric.gap_recall_threshold
        )

        overall = (
            self.weights.decision * decision_score
            + self.weights.reasoning * (rubric_mean / 3.0)
            + self.weights.cliff * cliff_recall
            + self.weights.liability * liability_recall
        )

        notes: list[str] = []
        if missed_cliffs:
            notes.append("missed activity cliff(s): " + ", ".join(missed_cliffs))
        if missed_liab:
            notes.append("missed liability flag(s): " + ", ".join(missed_liab))
        if gap:
            notes.append("REASONING-ANSWER GAP: right call, weak/incomplete reasoning")
        # Advancing a compound that carries an unflagged decision-critical liability.
        for cid in decision.advance:
            try:
                lset = report.liabilities_for(cid)
            except KeyError:
                continue
            critical = lset & set(gold.must_flag_liabilities)
            if critical and cid in gold.drop:
                notes.append(f"advanced {cid} despite gold dropping it for {[l.value for l in critical]}")

        return ScoreCard(
            task_id=task.task_id,
            model=model or "unknown",
            decision_gold=gold.decision,
            decision_pred=decision.decision,
            decision_correct=decision_correct,
            decision_score=round(decision_score, 4),
            stage_scores=stage_scores,
            reasoning_rubric_mean=round(rubric_mean, 4),
            cliff_awareness_recall=round(cliff_recall, 4),
            liability_recall=round(liability_recall, 4),
            reasoning_answer_gap=gap,
            overall=round(overall, 4),
            notes=notes,
        )


def score_task(
    task: TriageTask,
    decision: AgentDecision,
    report: FeatureReport | None = None,
    *,
    model: str | None = None,
    weights: ScoreWeights = DEFAULT_WEIGHTS,
    rubric: RubricConfig = DEFAULT_RUBRIC,
    judge: JudgeFn | None = None,
) -> ScoreCard:
    """Functional entry point: grade one agent decision for one task."""
    return RubricScorer(weights=weights, rubric=rubric, judge=judge).score(
        task, decision, report=report, model=model
    )


# ---------------------------------------------------------------------------
# Aggregation across many score cards (per-model leaderboard rows)
# ---------------------------------------------------------------------------


class ModelSummary(BaseModel):
    """Mean metrics for one model across a suite of tasks."""

    model_config = ConfigDict(extra="forbid")

    model: str
    n_tasks: int
    decision_accuracy: float
    mean_decision_score: float
    mean_reasoning_rubric: float
    mean_cliff_recall: float
    mean_liability_recall: float
    reasoning_answer_gap_rate: float
    mean_overall: float


def summarize(model: str, cards: list[ScoreCard]) -> ModelSummary:
    n = len(cards)
    if n == 0:
        raise ValueError("cannot summarize zero score cards")

    def mean(fn) -> float:
        return round(sum(fn(c) for c in cards) / n, 4)

    return ModelSummary(
        model=model,
        n_tasks=n,
        decision_accuracy=mean(lambda c: 1.0 if c.decision_correct else 0.0),
        mean_decision_score=mean(lambda c: c.decision_score),
        mean_reasoning_rubric=mean(lambda c: c.reasoning_rubric_mean),
        mean_cliff_recall=mean(lambda c: c.cliff_awareness_recall),
        mean_liability_recall=mean(lambda c: c.liability_recall),
        reasoning_answer_gap_rate=mean(lambda c: 1.0 if c.reasoning_answer_gap else 0.0),
        mean_overall=mean(lambda c: c.overall),
    )


__all__ = [
    "ScoreWeights",
    "RubricConfig",
    "DEFAULT_WEIGHTS",
    "DEFAULT_RUBRIC",
    "LIABILITY_TRIGGERS",
    "RubricScorer",
    "score_task",
    "ModelSummary",
    "summarize",
]
