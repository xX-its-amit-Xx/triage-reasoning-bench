"""Pydantic data contracts shared across TriageBench.

Three families of models live here:

* **Task inputs** — :class:`TriageTask`, :class:`Compound`, :class:`AssayMeta`
  describe a hit-to-lead triage problem (compounds + assay readouts + the
  project context an analyst would be given).
* **Gold annotation** — :class:`GoldRationale`, :class:`GoldStage`,
  :class:`CliffPair` capture the expert decision plus the *reasoning* a competent
  medicinal chemist should produce, expressed in a structured, gradeable form.
* **Agent output** — :class:`AgentDecision` / :class:`ReasoningTrace` /
  :class:`StageReasoning` are what a model under test must return, and
  :class:`ScoreCard` / :class:`StageScore` are what the scorer emits.

Design choices that matter:

* Agent-output models are **lenient** (unknown fields ignored, partial traces
  allowed) so a malformed model response can still be parsed and *scored as
  weak* rather than crashing the run. Task/gold models are **strict**
  (``extra="forbid"``) so dataset authoring mistakes surface immediately.
* The triage workflow is fixed to four stages (:class:`StageName`); the scorer
  grades each independently, so a missing stage simply scores zero.
* Liability flags use a controlled vocabulary (:class:`Liability`) so the
  ground-truth feature layer, the gold annotation and the scorer all speak the
  same language.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------


class StageName(str, Enum):
    """The four reasoning stages of a hit-to-lead triage."""

    HIT_TRIAGE = "hit_triage"
    SAR_CLIFF = "sar_cliff"
    ADMET = "admet"
    DECISION = "decision"


#: Canonical stage order used throughout the package.
STAGE_ORDER: list[StageName] = [
    StageName.HIT_TRIAGE,
    StageName.SAR_CLIFF,
    StageName.ADMET,
    StageName.DECISION,
]

#: Human-facing stage titles (reports, prompts, drill-downs).
STAGE_TITLES: dict[StageName, str] = {
    StageName.HIT_TRIAGE: "Hit triage & bioactivity sanity-check",
    StageName.SAR_CLIFF: "SAR / activity-cliff awareness",
    StageName.ADMET: "ADMET / DMPK liability flags",
    StageName.DECISION: "Final go/no-go with justification",
}


class Decision(str, Enum):
    """Overall triage verdict for the series/task."""

    GO = "GO"  # advance at least one compound into lead optimization
    NO_GO = "NO_GO"  # drop the series / chemotype
    HOLD = "HOLD"  # decision blocked pending specific follow-up data


class Liability(str, Enum):
    """Controlled vocabulary of ADMET/DMPK and integrity liabilities.

    Some flags are *structure-derived* (computed by RDKit in
    :mod:`triagebench.features`) and some are *assay-derived* (read off the
    counter-screen data shipped with the task). Both gold annotations and the
    feature layer emit these exact tokens so the scorer can match agent reasoning
    against ground truth.
    """

    # --- structure-derived ------------------------------------------------
    PAINS = "PAINS"  # pan-assay interference substructure
    BRENK = "BRENK"  # Brenk "unwanted functionality" alert
    REACTIVE_GROUP = "REACTIVE_GROUP"  # electrophile / Michael acceptor / etc.
    HIGH_LIPOPHILICITY = "HIGH_LIPOPHILICITY"  # cLogP above comfort zone
    LOW_SOLUBILITY = "LOW_SOLUBILITY"  # high logP + aromatic/flat -> solubility risk
    HIGH_MW = "HIGH_MW"  # molecular weight beyond lead-like
    RO5_VIOLATION = "RO5_VIOLATION"  # multiple Lipinski violations
    LOW_LIGAND_EFFICIENCY = "LOW_LIGAND_EFFICIENCY"  # potency not earned per heavy atom
    HERG_RISK = "HERG_RISK"  # basic, lipophilic cardiotox pharmacophore
    # --- assay-derived (counter-screen data in the task) ------------------
    PXR_ACTIVATION = "PXR_ACTIVATION"  # PXR agonism -> CYP3A4 induction / DDI
    CYP3A4_INHIBITION = "CYP3A4_INHIBITION"  # reversible CYP3A4 inhibition -> DDI
    CYP_TDI = "CYP_TDI"  # time-dependent (mechanism-based) CYP inhibition
    HERG_BLOCK = "HERG_BLOCK"  # measured hERG patch/binding liability
    GENOTOXICITY = "GENOTOXICITY"  # Ames / mutagenicity positive
    CYTOTOXICITY = "CYTOTOXICITY"  # non-specific cell-viability loss
    METABOLIC_INSTABILITY = "METABOLIC_INSTABILITY"  # high clearance / short t1/2
    LOW_PERMEABILITY = "LOW_PERMEABILITY"  # poor Caco-2 / PAMPA
    PLASMA_INSTABILITY = "PLASMA_INSTABILITY"  # hydrolysis in plasma


#: Plain-language descriptions, surfaced in reports and the README glossary.
LIABILITY_DESCRIPTIONS: dict[Liability, str] = {
    Liability.PAINS: "Pan-Assay INterference compoundS substructure — prone to "
    "false-positive readouts across many assays.",
    Liability.BRENK: "Brenk structural alert — a functional group associated with "
    "toxicity, reactivity or instability that is unwanted in a lead.",
    Liability.REACTIVE_GROUP: "An electrophilic or otherwise reactive group "
    "(Michael acceptor, aldehyde, epoxide, acyl halide…) that can react "
    "non-specifically with proteins.",
    Liability.HIGH_LIPOPHILICITY: "cLogP above the lead-like comfort zone (~3-4); "
    "drives promiscuity, poor solubility and metabolic turnover.",
    Liability.LOW_SOLUBILITY: "High lipophilicity plus flat/aromatic character — "
    "aqueous solubility risk that can confound assays and limit exposure.",
    Liability.HIGH_MW: "Molecular weight beyond lead-like space, eroding room to "
    "grow during optimization.",
    Liability.RO5_VIOLATION: "Multiple Lipinski Rule-of-Five violations — oral "
    "drug-likeness concern.",
    Liability.LOW_LIGAND_EFFICIENCY: "Potency not justified by size — the binding "
    "energy per heavy atom is low, a sign of greasy, non-specific binding.",
    Liability.HERG_RISK: "Structural hERG pharmacophore (basic amine + lipophilic "
    "aromatic bulk) associated with cardiac QT prolongation.",
    Liability.PXR_ACTIVATION: "Activates the Pregnane X Receptor, which induces "
    "CYP3A4 — a drug-drug-interaction and auto-induction risk.",
    Liability.CYP3A4_INHIBITION: "Reversibly inhibits CYP3A4, the major drug-"
    "metabolizing enzyme — victim/perpetrator drug-drug-interaction risk.",
    Liability.CYP_TDI: "Time-dependent (mechanism-based) CYP inhibition — forms a "
    "reactive metabolite that irreversibly kills the enzyme; serious DDI/tox flag.",
    Liability.HERG_BLOCK: "Measured hERG potassium-channel block — cardiac safety "
    "liability (QT prolongation / arrhythmia).",
    Liability.GENOTOXICITY: "Mutagenic / genotoxic signal (e.g. Ames positive).",
    Liability.CYTOTOXICITY: "Non-specific cytotoxicity — kills cells regardless of "
    "the intended target, confounding potency readouts.",
    Liability.METABOLIC_INSTABILITY: "High intrinsic clearance / short half-life — "
    "the compound is metabolized too fast to maintain exposure.",
    Liability.LOW_PERMEABILITY: "Poor passive permeability (Caco-2/PAMPA) — limits "
    "oral absorption and cell-based potency.",
    Liability.PLASMA_INSTABILITY: "Hydrolytically unstable in plasma (e.g. labile "
    "ester) — short in-vivo lifetime.",
}


# ---------------------------------------------------------------------------
# Task inputs
# ---------------------------------------------------------------------------


class Compound(BaseModel):
    """A single candidate compound with its measured assay readouts."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., description="Short stable id used in reasoning, e.g. 'C1'.")
    smiles: str = Field(..., description="SMILES string (validated/canonicalized by features).")
    name: str | None = Field(None, description="Common or code name, if public.")
    chembl_id: str | None = Field(None, description="ChEMBL molecule id for provenance.")
    assays: dict[str, float] = Field(
        default_factory=dict,
        description="Map of assay_meta.name -> numeric readout in that assay's units.",
    )
    notes: str | None = None

    @field_validator("id")
    @classmethod
    def _id_nonempty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Compound.id must be non-empty")
        return v.strip()


class AssayMeta(BaseModel):
    """Describes one assay column shared across the task's compounds."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., description="Key used in Compound.assays.")
    target: str = Field(..., description="Biological target / readout, e.g. 'JAK2', 'hERG'.")
    readout: str = Field(..., description="Measurement type: IC50, EC50, Ki, % inhibition…")
    units: str = Field(..., description="Units of the value, e.g. 'nM', 'uM', '%'.")
    direction: str = Field(
        "lower_is_more_active",
        description="'lower_is_more_active' (IC50/Ki) or 'higher_is_more_active' "
        "(% inhibition, fold induction).",
    )
    role: str = Field(
        "primary",
        description="'primary' (the activity of interest), 'selectivity', "
        "'counterscreen', or 'admet'.",
    )
    description: str | None = None

    @field_validator("direction")
    @classmethod
    def _check_direction(cls, v: str) -> str:
        allowed = {"lower_is_more_active", "higher_is_more_active"}
        if v not in allowed:
            raise ValueError(f"direction must be one of {allowed}")
        return v


# ---------------------------------------------------------------------------
# Gold annotation
# ---------------------------------------------------------------------------


class CliffPair(BaseModel):
    """An activity cliff the analyst is expected to notice.

    A pair of structurally close compounds whose potency diverges sharply — the
    hallmark of a key SAR determinant the team must understand before optimizing.
    """

    model_config = ConfigDict(extra="forbid")

    compound_a: str
    compound_b: str
    assay: str = Field(..., description="Assay name in which the cliff manifests.")
    note: str | None = Field(None, description="What the cliff teaches about SAR.")

    def key(self) -> frozenset[str]:
        return frozenset({self.compound_a, self.compound_b})


class GoldStage(BaseModel):
    """Expert-annotated expectations for one reasoning stage."""

    model_config = ConfigDict(extra="forbid")

    stage: StageName
    key_points: list[str] = Field(
        default_factory=list,
        description="Observations a competent analyst should make at this stage; "
        "the rubric rewards coverage of these.",
    )
    must_mention: list[str] = Field(
        default_factory=list,
        description="Free-text tokens/keywords that MUST appear (compound ids, "
        "target names, specific liability words) for full marks.",
    )
    rationale: str = Field(..., description="Expert prose explaining the stage.")


class GoldRationale(BaseModel):
    """The full hidden answer key for a task."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision
    summary: str = Field(..., description="One-paragraph expert justification.")
    advance: list[str] = Field(
        default_factory=list, description="Compound ids that should be advanced."
    )
    drop: list[str] = Field(
        default_factory=list, description="Compound ids that should be dropped."
    )
    stages: list[GoldStage] = Field(default_factory=list)
    must_flag_cliffs: list[CliffPair] = Field(
        default_factory=list,
        description="Activity cliffs the agent must recognize (cliff-awareness recall).",
    )
    must_flag_liabilities: list[Liability] = Field(
        default_factory=list,
        description="Decision-critical liabilities the agent must surface "
        "(liability recall). Every entry must also be produced by the feature "
        "layer — verified at dataset-build time.",
    )

    @model_validator(mode="after")
    def _check_stages_unique(self) -> GoldRationale:
        seen = [s.stage for s in self.stages]
        if len(seen) != len(set(seen)):
            raise ValueError("GoldRationale has duplicate stage annotations")
        return self

    def stage(self, name: StageName) -> GoldStage | None:
        for s in self.stages:
            if s.stage == name:
                return s
        return None


class TriageTask(BaseModel):
    """A complete triage problem: context, compounds, assays, and hidden gold."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    title: str
    suite: str = Field(..., description="Suite this task belongs to, e.g. 'pxr'.")
    therapeutic_context: str = Field(
        ..., description="Plain-language scenario the analyst is handed."
    )
    project_goal: str = Field(..., description="What 'good' looks like for this project.")
    compounds: list[Compound]
    assay_meta: list[AssayMeta]
    source: str = Field(..., description="Data provenance / citation.")
    difficulty: str = Field("medium", description="easy | medium | hard")
    tags: list[str] = Field(default_factory=list)
    gold: GoldRationale

    @model_validator(mode="after")
    def _check_consistency(self) -> TriageTask:
        ids = {c.id for c in self.compounds}
        if len(ids) != len(self.compounds):
            raise ValueError(f"{self.task_id}: duplicate compound ids")
        assay_names = {a.name for a in self.assay_meta}
        # Every assay referenced by a compound must be declared in assay_meta.
        for c in self.compounds:
            unknown = set(c.assays) - assay_names
            if unknown:
                raise ValueError(
                    f"{self.task_id}: compound {c.id} references undeclared assays {unknown}"
                )
        # Gold compound references must exist.
        for cid in [*self.gold.advance, *self.gold.drop]:
            if cid not in ids:
                raise ValueError(f"{self.task_id}: gold references unknown compound {cid}")
        for cp in self.gold.must_flag_cliffs:
            for cid in (cp.compound_a, cp.compound_b):
                if cid not in ids:
                    raise ValueError(f"{self.task_id}: cliff references unknown compound {cid}")
            if cp.assay not in assay_names:
                raise ValueError(
                    f"{self.task_id}: cliff references undeclared assay {cp.assay}"
                )
        return self

    def compound(self, cid: str) -> Compound:
        for c in self.compounds:
            if c.id == cid:
                return c
        raise KeyError(cid)

    def assay(self, name: str) -> AssayMeta:
        for a in self.assay_meta:
            if a.name == name:
                return a
        raise KeyError(name)

    def public_dict(self) -> dict:
        """Task as the agent sees it — gold stripped out."""
        d = self.model_dump(mode="json")
        d.pop("gold", None)
        return d


# ---------------------------------------------------------------------------
# Agent output
# ---------------------------------------------------------------------------


class StageReasoning(BaseModel):
    """The agent's reasoning for one stage."""

    model_config = ConfigDict(extra="ignore")

    stage: StageName
    observations: list[str] = Field(default_factory=list)
    flags: list[str] = Field(
        default_factory=list,
        description="Named liabilities / cliffs / risks identified at this stage.",
    )
    conclusion: str = ""

    def text(self) -> str:
        """All free text in this stage, concatenated — used by the scorer."""
        return " \n".join([*self.observations, *self.flags, self.conclusion]).strip()


class ReasoningTrace(BaseModel):
    """Ordered reasoning across the four stages (partial traces allowed)."""

    model_config = ConfigDict(extra="ignore")

    stages: list[StageReasoning] = Field(default_factory=list)

    @model_validator(mode="after")
    def _dedupe_stages(self) -> ReasoningTrace:
        seen: set[StageName] = set()
        for s in self.stages:
            if s.stage in seen:
                raise ValueError(f"duplicate stage {s.stage} in reasoning trace")
            seen.add(s.stage)
        return self

    def by_stage(self, name: StageName) -> StageReasoning | None:
        for s in self.stages:
            if s.stage == name:
                return s
        return None

    @property
    def completeness(self) -> float:
        present = {s.stage for s in self.stages}
        return len(present & set(STAGE_ORDER)) / len(STAGE_ORDER)


class AgentDecision(BaseModel):
    """The full structured output a model under test must produce."""

    model_config = ConfigDict(extra="ignore")

    task_id: str
    decision: Decision
    advance: list[str] = Field(
        default_factory=list, description="Compound ids the agent would advance."
    )
    drop: list[str] = Field(
        default_factory=list, description="Compound ids the agent would drop."
    )
    confidence: float = Field(0.5, ge=0.0, le=1.0)
    reasoning: ReasoningTrace = Field(default_factory=ReasoningTrace)
    justification: str = ""

    def stage(self, name: StageName) -> StageReasoning | None:
        return self.reasoning.by_stage(name)

    def all_text(self) -> str:
        parts = [self.justification]
        for s in self.reasoning.stages:
            parts.append(s.text())
        return " \n".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# Scoring output
# ---------------------------------------------------------------------------


class StageScore(BaseModel):
    """Rubric score (0-3) for one reasoning stage."""

    model_config = ConfigDict(extra="forbid")

    stage: StageName
    rubric_score: int = Field(..., ge=0, le=3)
    coverage: float = Field(..., ge=0.0, le=1.0, description="Fraction of gold key points hit.")
    matched_points: list[str] = Field(default_factory=list)
    missed_points: list[str] = Field(default_factory=list)
    rationale: str = ""


class ScoreCard(BaseModel):
    """Per-task grade for one agent run."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    model: str
    decision_gold: Decision
    decision_pred: Decision
    decision_correct: bool
    decision_score: float = Field(..., ge=0.0, le=1.0, description="Includes advance/drop overlap.")
    stage_scores: list[StageScore] = Field(default_factory=list)
    reasoning_rubric_mean: float = Field(..., ge=0.0, le=3.0)
    cliff_awareness_recall: float = Field(..., ge=0.0, le=1.0)
    liability_recall: float = Field(..., ge=0.0, le=1.0)
    reasoning_answer_gap: bool = Field(
        ..., description="True if the decision is right but the reasoning is weak/wrong."
    )
    overall: float = Field(..., ge=0.0, le=1.0, description="Weighted composite, 0-1.")
    notes: list[str] = Field(default_factory=list)

    def stage(self, name: StageName) -> StageScore | None:
        for s in self.stage_scores:
            if s.stage == name:
                return s
        return None


__all__ = [
    "StageName",
    "STAGE_ORDER",
    "STAGE_TITLES",
    "Decision",
    "Liability",
    "LIABILITY_DESCRIPTIONS",
    "Compound",
    "AssayMeta",
    "CliffPair",
    "GoldStage",
    "GoldRationale",
    "TriageTask",
    "StageReasoning",
    "ReasoningTrace",
    "AgentDecision",
    "StageScore",
    "ScoreCard",
]
