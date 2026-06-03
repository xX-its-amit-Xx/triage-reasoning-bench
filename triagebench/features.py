"""RDKit ground-truth feature layer.

This module is the objective backbone of TriageBench. For every task it computes
*what a competent analyst should be able to notice*, so that scoring an agent's
reasoning is anchored to verifiable chemistry rather than opinion:

* **Physicochemical descriptors** — MW, cLogP, TPSA, HBD/HBA, rotatable bonds,
  aromatic rings, Fsp3, QED, Lipinski violations.
* **Structural alerts** — PAINS (pan-assay interference) and Brenk ("unwanted
  functionality"), plus a focused reactive-electrophile screen.
* **Derived property risks** — ESOL aqueous-solubility estimate, ligand
  efficiency, and a simple hERG pharmacophore.
* **Activity cliffs** — Tanimoto similarity on ECFP4 fingerprints combined with
  the change in potency, ranked by SALI (Structure-Activity Landscape Index).
* **Assay-derived liabilities** — PXR activation, CYP3A4 inhibition / TDI, hERG
  block, genotoxicity, cytotoxicity, metabolic instability, permeability and
  solubility flags, inferred from the counter-screen data shipped with the task.

Crucially, the domain rules that turn an assay readout into a liability live
*here in code* (not in the dataset), and the liability vocabulary matches
:class:`triagebench.schema.Liability`. The agent under test sees only realistic
assay metadata (target, readout, units) and must apply the same knowledge itself
— which is exactly what the scorer measures.
"""

from __future__ import annotations

import math
from functools import lru_cache

from pydantic import BaseModel, ConfigDict, Field
from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors, QED, rdMolDescriptors
from rdkit.Chem import rdFingerprintGenerator
from rdkit.Chem.FilterCatalog import FilterCatalog, FilterCatalogParams
from rdkit import DataStructs

from .schema import AssayMeta, Compound, Liability, TriageTask

RDLogger.DisableLog("rdApp.*")  # silence RDKit parse chatter; we report validity ourselves

# ---------------------------------------------------------------------------
# Thresholds (transparent + testable). These are conservative medicinal-chemistry
# defaults; they are deliberately module-level so tests and dataset verification
# use exactly the same numbers the scorer relies on.
# ---------------------------------------------------------------------------


class FeatureParams(BaseModel):
    """Tunable thresholds for the ground-truth layer."""

    model_config = ConfigDict(extra="forbid")

    # structure-derived
    high_logp: float = 5.0  # cLogP above this -> HIGH_LIPOPHILICITY
    high_mw: float = 500.0  # MW above this -> HIGH_MW
    ro5_violation_count: int = 2  # >= this many Lipinski violations -> RO5_VIOLATION
    low_logs: float = -5.0  # ESOL logS below this (mol/L) -> LOW_SOLUBILITY
    low_le: float = 0.30  # ligand efficiency below this (and potent) -> LOW_LIGAND_EFFICIENCY
    le_min_pactivity: float = 5.0  # only judge LE for compounds at least this potent
    herg_logp: float = 3.5  # basic + lipophilic + aromatic -> HERG_RISK
    # cliffs
    cliff_similarity: float = 0.55  # ECFP4 Tanimoto at/above which a pair is "close"
    cliff_delta: float = 1.5  # |delta pActivity| at/above which a close pair is a cliff
    # assay-derived (concentration thresholds in molar)
    conc_liability_molar: float = 1e-5  # 10 uM: potent enough to be a DDI/safety concern
    percent_liability: float = 50.0  # % inhibition/activation/cytotoxicity cutoff
    ames_fold_positive: float = 2.0  # fold-revertants over background -> Ames positive
    pxr_percent: float = 40.0  # % of rifampicin response -> meaningful PXR activation
    pxr_fold: float = 2.0  # fold CYP3A4 induction -> meaningful PXR activation
    clint_high: float = 50.0  # uL/min/mg (microsomes) -> METABOLIC_INSTABILITY
    t_half_low: float = 30.0  # minutes -> METABOLIC_INSTABILITY / PLASMA_INSTABILITY
    papp_low: float = 1.0  # 1e-6 cm/s -> LOW_PERMEABILITY
    solubility_low_uM: float = 10.0  # kinetic solubility (uM) -> LOW_SOLUBILITY


DEFAULT_PARAMS = FeatureParams()

_MOLAR_FACTOR = {
    "m": 1.0,
    "mm": 1e-3,
    "um": 1e-6,
    "µm": 1e-6,
    "nm": 1e-9,
    "pm": 1e-12,
}
_CONC_READOUTS = {"ic50", "ec50", "ac50", "ki", "kd", "cc50", "gi50", "ed50"}

# ECFP4 (Morgan radius 2, 2048 bits) generator, shared.
_MORGAN = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)

# Curated electrophile / reactive-group SMARTS (a focused subset beyond Brenk).
_REACTIVE_SMARTS: dict[str, str] = {
    "Michael acceptor": "[CX3]=[CX3]-[CX3]=[OX1]",
    "aldehyde": "[CX3H1](=O)[#6]",
    "epoxide": "[OX2r3]1[CX4r3][CX4r3]1",
    "aziridine": "[NX3r3]1[CX4r3][CX4r3]1",
    "acyl halide": "[CX3](=[OX1])[F,Cl,Br,I]",
    "sulfonyl halide": "[SX4](=[OX1])(=[OX1])[F,Cl,Br,I]",
    "isocyanate/isothiocyanate": "[NX2]=[C]=[O,S]",
    "anhydride": "[CX3](=[OX1])[OX2][CX3](=[OX1])",
    "alpha-halo carbonyl": "[CX3](=[OX1])[CX4][F,Cl,Br,I]",
    "beta-lactam": "[NX3r4][CX3r4](=O)",
    "Michael acceptor (acrylamide)": "[NX3][CX3](=[OX1])[CX3]=[CX3]",
}
_REACTIVE_COMPILED = {
    name: Chem.MolFromSmarts(s) for name, s in _REACTIVE_SMARTS.items()
}

# Basic (protonatable) sp3 amine — used for the hERG pharmacophore.
_BASIC_AMINE = Chem.MolFromSmarts(
    "[NX3;!$(NC=[O,S,N]);!$(N=*);!$(N#*);!$([N]a);!$([N+]);!$(NS(=O)=O)]"
)


@lru_cache(maxsize=1)
def _pains_catalog() -> FilterCatalog:
    params = FilterCatalogParams()
    params.AddCatalog(FilterCatalogParams.FilterCatalogs.PAINS)
    return FilterCatalog(params)


@lru_cache(maxsize=1)
def _brenk_catalog() -> FilterCatalog:
    params = FilterCatalogParams()
    params.AddCatalog(FilterCatalogParams.FilterCatalogs.BRENK)
    return FilterCatalog(params)


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------


class CompoundFeatures(BaseModel):
    """Computed ground-truth features for a single compound."""

    model_config = ConfigDict(extra="forbid")

    id: str
    smiles: str
    canonical_smiles: str | None = None
    valid: bool = True
    error: str | None = None

    mw: float | None = None
    clogp: float | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    rotatable_bonds: int | None = None
    aromatic_rings: int | None = None
    fsp3: float | None = None
    qed: float | None = None
    heavy_atoms: int | None = None
    rings: int | None = None
    formal_charge: int | None = None
    lipinski_violations: int | None = None
    esol_logs: float | None = None
    ligand_efficiency: float | None = None
    le_assay: str | None = None

    pains_alerts: list[str] = Field(default_factory=list)
    brenk_alerts: list[str] = Field(default_factory=list)
    reactive_groups: list[str] = Field(default_factory=list)
    liabilities: list[Liability] = Field(default_factory=list)
    liability_reasons: dict[str, str] = Field(default_factory=dict)


class ActivityCliff(BaseModel):
    """A pair of similar compounds with diverging potency (ranked by SALI)."""

    model_config = ConfigDict(extra="forbid")

    compound_a: str
    compound_b: str
    assay: str
    similarity: float
    delta_pactivity: float
    sali: float

    def key(self) -> frozenset[str]:
        return frozenset({self.compound_a, self.compound_b})


class FeatureReport(BaseModel):
    """Full ground-truth report for a task."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    compounds: list[CompoundFeatures]
    cliffs: list[ActivityCliff]
    task_liabilities: list[Liability] = Field(default_factory=list)
    params: FeatureParams = DEFAULT_PARAMS

    def features_for(self, cid: str) -> CompoundFeatures:
        for c in self.compounds:
            if c.id == cid:
                return c
        raise KeyError(cid)

    def liabilities_for(self, cid: str) -> set[Liability]:
        return set(self.features_for(cid).liabilities)

    def cliff_keys(self) -> set[frozenset[str]]:
        return {c.key() for c in self.cliffs}

    def all_liabilities(self) -> set[Liability]:
        out: set[Liability] = set()
        for c in self.compounds:
            out.update(c.liabilities)
        return out


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


def _largest_fragment(mol: Chem.Mol) -> Chem.Mol:
    frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=False)
    if len(frags) <= 1:
        return mol
    return max(frags, key=lambda m: m.GetNumHeavyAtoms())


def _to_molar(value: float, units: str) -> float | None:
    f = _MOLAR_FACTOR.get(units.strip().lower())
    if f is None or value <= 0:
        return None
    return value * f


def _to_pactivity(value: float, meta: AssayMeta) -> float | None:
    """-log10(molar) for concentration readouts; None otherwise."""
    if meta.readout.strip().lower() not in _CONC_READOUTS:
        return None
    molar = _to_molar(value, meta.units)
    if molar is None or molar <= 0:
        return None
    return -math.log10(molar)


def _aromatic_proportion(mol: Chem.Mol) -> float:
    heavy = mol.GetNumHeavyAtoms()
    if heavy == 0:
        return 0.0
    arom = sum(1 for a in mol.GetAtoms() if a.GetIsAromatic())
    return arom / heavy


def esol_logs(mol: Chem.Mol, clogp: float, mw: float, rotb: int) -> float:
    """Delaney ESOL estimate of aqueous solubility (log mol/L), Walters refit."""
    ap = _aromatic_proportion(mol)
    return 0.16 - 0.63 * clogp - 0.0062 * mw + 0.066 * rotb - 0.74 * ap


def _has_basic_amine(mol: Chem.Mol) -> bool:
    return _BASIC_AMINE is not None and mol.HasSubstructMatch(_BASIC_AMINE)


def _structural_alerts(mol: Chem.Mol) -> tuple[list[str], list[str]]:
    """Return (pains_alerts, brenk_alerts) as human-readable names."""
    pains = [e.GetDescription() for e in _pains_catalog().GetMatches(mol)]
    brenk = [e.GetDescription() for e in _brenk_catalog().GetMatches(mol)]
    return sorted(set(pains)), sorted(set(brenk))


def _reactive_groups(mol: Chem.Mol) -> list[str]:
    hits = []
    for name, patt in _REACTIVE_COMPILED.items():
        if patt is not None and mol.HasSubstructMatch(patt):
            hits.append(name)
    return hits


# ---------------------------------------------------------------------------
# Assay-derived liabilities (domain knowledge lives here, not in the dataset)
# ---------------------------------------------------------------------------


def _assay_liability(
    meta: AssayMeta, value: float, p: FeatureParams
) -> tuple[Liability, str] | None:
    """Map a single assay readout to a liability using medchem domain rules."""
    t = meta.target.lower()
    n = meta.name.lower()
    ro = meta.readout.strip().lower()
    u = meta.units.strip().lower()
    molar = _to_molar(value, u) if u in _MOLAR_FACTOR else None
    is_percent = "%" in u or "percent" in u or ro in {"% inhibition", "% activation"}

    def potent() -> bool:
        return molar is not None and molar <= p.conc_liability_molar

    # --- PXR activation -> CYP3A4 induction / DDI -------------------------
    if "pxr" in t or "pregnane" in t:
        if ro in _CONC_READOUTS and potent():
            return Liability.PXR_ACTIVATION, f"PXR {meta.readout} {value} {meta.units} (potent agonist)"
        if "fold" in ro or "fold" in n:
            if value >= p.pxr_fold:
                return Liability.PXR_ACTIVATION, f"{value}x CYP3A4 induction via PXR"
        elif is_percent and value >= p.pxr_percent:
            return Liability.PXR_ACTIVATION, f"PXR activation {value}% of rifampicin"
        return None

    # --- CYP3A4 induction (the PXR-mediated consequence, measured directly) --
    if "cyp3a4" in t and ("induc" in t or "induc" in ro or "fold" in ro or "fold" in n):
        if "fold" in ro or "fold" in n:
            if value >= p.pxr_fold:
                return Liability.PXR_ACTIVATION, f"{value}x CYP3A4 induction (PXR-mediated)"
        elif is_percent and value >= p.pxr_percent:
            return Liability.PXR_ACTIVATION, f"CYP3A4 induction {value}%"
        return None

    # --- CYP time-dependent / mechanism-based inhibition ------------------
    if "cyp" in t and any(k in (t + n) for k in ("tdi", "time-dependent", "mbi", "mechanism", "kobs", "ki_inact")):
        if (molar is not None and potent()) or (is_percent and value >= p.percent_liability) or (
            "shift" in (ro + n) and value >= 1.5
        ):
            return Liability.CYP_TDI, f"time-dependent CYP inhibition ({meta.readout} {value} {meta.units})"
        return None

    # --- reversible CYP3A4 inhibition ------------------------------------
    if "cyp3a4" in t or "cyp3a" in t or ("cyp" in t and "3a4" in n):
        if ro in _CONC_READOUTS and potent():
            return Liability.CYP3A4_INHIBITION, f"CYP3A4 {meta.readout} {value} {meta.units}"
        if is_percent and value >= p.percent_liability:
            return Liability.CYP3A4_INHIBITION, f"CYP3A4 inhibition {value}%"
        return None

    # --- hERG block -------------------------------------------------------
    if "herg" in t or "kcnh2" in t:
        if ro in _CONC_READOUTS and potent():
            return Liability.HERG_BLOCK, f"hERG {meta.readout} {value} {meta.units}"
        if is_percent and value >= p.percent_liability:
            return Liability.HERG_BLOCK, f"hERG inhibition {value}%"
        return None

    # --- genotoxicity -----------------------------------------------------
    # Ames/mutagenicity is encoded as fold-revertants over background (positive
    # >= 2x), as % positive (>= 50%), or as a bare binary positive call (>= 1).
    # A ~1x fold or a low % is NEGATIVE and must NOT be flagged.
    if any(k in t for k in ("ames", "mutagen", "genotox", "micronucleus", "umu")):
        is_fold = "fold" in ro or "fold" in n or u == "fold"
        if is_fold:
            if value >= p.ames_fold_positive:
                return Liability.GENOTOXICITY, f"Ames {value}x revertants (positive)"
        elif is_percent:
            if value >= p.percent_liability:
                return Liability.GENOTOXICITY, f"mutagenicity {value}% positive"
        elif value >= 1:  # bare binary positive call (no fold/percent context)
            return Liability.GENOTOXICITY, f"genotoxicity signal ({meta.target} {value})"
        return None

    # --- cytotoxicity -----------------------------------------------------
    # Cytotoxicity/viability counterscreens are encoded as % inhibition / %
    # cytotoxicity / % viability LOSS: a HIGH value (>= percent_liability) means
    # cell death. (The Tox21 panel name alone is NOT a cytotox signal, so it is
    # excluded to avoid mislabeling on-target Tox21 reporter potency.)
    if any(k in t for k in ("cytotox", "viability", "cell health", "hepg2", "mitochond")):
        if ro in _CONC_READOUTS and potent():
            return Liability.CYTOTOXICITY, f"cytotoxicity {meta.readout} {value} {meta.units}"
        if is_percent and value >= p.percent_liability:
            return Liability.CYTOTOXICITY, f"cytotoxicity {value}%"
        return None

    # --- metabolic stability ---------------------------------------------
    if any(k in t for k in ("clint", "clearance", "microsom", "hlm", "mlm", "hepatocyte", "metabolic stability")):
        if "half" in ro or "t1/2" in n or "t12" in n:
            if value < p.t_half_low:
                return Liability.METABOLIC_INSTABILITY, f"t1/2 {value} {meta.units} (fast turnover)"
        elif value > p.clint_high:
            return Liability.METABOLIC_INSTABILITY, f"CLint {value} {meta.units} (high clearance)"
        return None

    # --- plasma stability -------------------------------------------------
    if "plasma" in t and ("stab" in t or "half" in ro or "t1/2" in n):
        if value < p.t_half_low:
            return Liability.PLASMA_INSTABILITY, f"plasma t1/2 {value} {meta.units}"
        return None

    # --- permeability -----------------------------------------------------
    if any(k in t for k in ("caco", "pampa", "papp", "permeab", "mdck")):
        if value < p.papp_low:
            return Liability.LOW_PERMEABILITY, f"Papp {value} {meta.units} (low)"
        return None

    # --- kinetic solubility ----------------------------------------------
    if "solub" in t or n == "solubility":
        if u in {"um", "µm"} and value < p.solubility_low_uM:
            return Liability.LOW_SOLUBILITY, f"kinetic solubility {value} uM"
        if u == "nm" and value < p.solubility_low_uM * 1000:
            return Liability.LOW_SOLUBILITY, f"kinetic solubility {value} nM"
        return None

    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def featurize_compound(
    compound: Compound,
    task: TriageTask | None = None,
    params: FeatureParams = DEFAULT_PARAMS,
) -> CompoundFeatures:
    """Compute structural + (optionally) assay-derived features for one compound."""
    raw = Chem.MolFromSmiles(compound.smiles)
    if raw is None:
        return CompoundFeatures(
            id=compound.id, smiles=compound.smiles, valid=False,
            error="RDKit could not parse SMILES",
        )
    mol = _largest_fragment(raw)
    try:
        Chem.SanitizeMol(mol)
    except Exception as exc:  # pragma: no cover - defensive
        return CompoundFeatures(
            id=compound.id, smiles=compound.smiles, valid=False, error=f"sanitize failed: {exc}"
        )

    mw = Descriptors.MolWt(mol)
    clogp = Crippen.MolLogP(mol)
    tpsa = rdMolDescriptors.CalcTPSA(mol)
    hbd = rdMolDescriptors.CalcNumHBD(mol)
    hba = rdMolDescriptors.CalcNumHBA(mol)
    rotb = rdMolDescriptors.CalcNumRotatableBonds(mol)
    arom = rdMolDescriptors.CalcNumAromaticRings(mol)
    fsp3 = rdMolDescriptors.CalcFractionCSP3(mol)
    heavy = mol.GetNumHeavyAtoms()
    rings = rdMolDescriptors.CalcNumRings(mol)
    charge = Chem.GetFormalCharge(mol)
    try:
        qed = QED.qed(mol)
    except Exception:  # pragma: no cover
        qed = None

    violations = sum([mw > 500, clogp > 5, hbd > 5, hba > 10])
    logs = esol_logs(mol, clogp, mw, rotb)

    pains, brenk = _structural_alerts(mol)
    reactive = _reactive_groups(mol)

    feats = CompoundFeatures(
        id=compound.id,
        smiles=compound.smiles,
        canonical_smiles=Chem.MolToSmiles(mol),
        valid=True,
        mw=round(mw, 2),
        clogp=round(clogp, 2),
        tpsa=round(tpsa, 2),
        hbd=hbd,
        hba=hba,
        rotatable_bonds=rotb,
        aromatic_rings=arom,
        fsp3=round(fsp3, 3),
        qed=round(qed, 3) if qed is not None else None,
        heavy_atoms=heavy,
        rings=rings,
        formal_charge=charge,
        lipinski_violations=violations,
        esol_logs=round(logs, 2),
        pains_alerts=pains,
        brenk_alerts=brenk,
        reactive_groups=reactive,
    )

    liabilities: dict[Liability, str] = {}

    def add(lia: Liability, reason: str) -> None:
        liabilities.setdefault(lia, reason)

    if pains:
        add(Liability.PAINS, f"PAINS alert: {', '.join(pains)}")
    if brenk:
        add(Liability.BRENK, f"Brenk alert: {', '.join(brenk)}")
    if reactive:
        add(Liability.REACTIVE_GROUP, f"reactive group(s): {', '.join(reactive)}")
    if clogp > params.high_logp:
        add(Liability.HIGH_LIPOPHILICITY, f"cLogP {clogp:.2f} > {params.high_logp}")
    if mw > params.high_mw:
        add(Liability.HIGH_MW, f"MW {mw:.0f} > {params.high_mw:.0f}")
    if violations >= params.ro5_violation_count:
        add(Liability.RO5_VIOLATION, f"{violations} Lipinski violations")
    if logs < params.low_logs or (clogp > params.high_logp and arom >= 4):
        add(Liability.LOW_SOLUBILITY, f"ESOL logS {logs:.2f} (clogP {clogp:.2f}, {arom} aromatic rings)")
    if _has_basic_amine(mol) and clogp > params.herg_logp and arom >= 2:
        add(Liability.HERG_RISK, f"basic amine + cLogP {clogp:.2f} + {arom} aromatic rings (hERG pharmacophore)")

    # Ligand efficiency from the primary potency assay, if available.
    if task is not None:
        le, le_assay = _ligand_efficiency(compound, task, heavy, params)
        if le is not None:
            feats.ligand_efficiency = round(le, 3)
            feats.le_assay = le_assay
            # Only a liability if the compound is actually potent yet inefficient.
            pact = _best_pactivity(compound, task)
            if le < params.low_le and pact is not None and pact >= params.le_min_pactivity:
                add(Liability.LOW_LIGAND_EFFICIENCY, f"LE {le:.2f} < {params.low_le} at pActivity {pact:.1f}")

        # Assay-derived liabilities from counter-screens / ADMET columns.
        for meta in task.assay_meta:
            if meta.name not in compound.assays:
                continue
            res = _assay_liability(meta, compound.assays[meta.name], params)
            if res is not None:
                add(res[0], res[1])

    feats.liabilities = sorted(liabilities, key=lambda x: x.value)
    feats.liability_reasons = {k.value: v for k, v in liabilities.items()}
    return feats


def _primary_assay(task: TriageTask) -> AssayMeta | None:
    for meta in task.assay_meta:
        if meta.role == "primary" and meta.direction == "lower_is_more_active":
            return meta
    for meta in task.assay_meta:
        if meta.role == "primary":
            return meta
    return None


def _best_pactivity(compound: Compound, task: TriageTask) -> float | None:
    meta = _primary_assay(task)
    if meta is None or meta.name not in compound.assays:
        return None
    return _to_pactivity(compound.assays[meta.name], meta)


def _ligand_efficiency(
    compound: Compound, task: TriageTask, heavy: int, params: FeatureParams
) -> tuple[float | None, str | None]:
    meta = _primary_assay(task)
    if meta is None or meta.name not in compound.assays or heavy == 0:
        return None, None
    pact = _to_pactivity(compound.assays[meta.name], meta)
    if pact is None:
        return None, None
    # LE = 1.37 * pActivity / heavy_atoms  (kcal/mol per heavy atom)
    return 1.37 * pact / heavy, meta.name


def detect_cliffs(
    task: TriageTask,
    features: list[CompoundFeatures],
    params: FeatureParams = DEFAULT_PARAMS,
) -> list[ActivityCliff]:
    """Find activity (and property) cliffs across all assays via SALI.

    A cliff is a structurally close pair (ECFP4 Tanimoto >= ``cliff_similarity``)
    whose readout diverges by >= ``cliff_delta`` *log units* in a given assay. The
    magnitude is ``|log10(value_a) - log10(value_b)|``, which for a potency assay
    is exactly ``|ΔpActivity|`` (unit-invariant within an assay) and which also
    captures DMPK/property cliffs (e.g. a permeability or solubility cliff between
    near-identical analogs).
    """
    valid = {f.id: f for f in features if f.valid}
    mols: dict[str, Chem.Mol] = {}
    for cid, f in valid.items():
        m = Chem.MolFromSmiles(f.canonical_smiles or f.smiles)
        if m is not None:
            mols[cid] = _largest_fragment(m)
    fps = {cid: _MORGAN.GetFingerprint(m) for cid, m in mols.items()}

    cliffs: list[ActivityCliff] = []
    seen: set[tuple[str, str, str]] = set()
    for meta in task.assay_meta:
        ids = [c.id for c in task.compounds if meta.name in c.assays and c.id in fps]
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                va = task.compound(a).assays[meta.name]
                vb = task.compound(b).assays[meta.name]
                if va is None or vb is None or va <= 0 or vb <= 0:
                    continue
                pa, pb = math.log10(va), math.log10(vb)
                sim = DataStructs.TanimotoSimilarity(fps[a], fps[b])
                delta = abs(pa - pb)
                if sim >= params.cliff_similarity and delta >= params.cliff_delta:
                    denom = max(1e-6, 1.0 - sim)
                    key = (meta.name, *sorted((a, b)))
                    if key in seen:
                        continue
                    seen.add(key)
                    cliffs.append(
                        ActivityCliff(
                            compound_a=a,
                            compound_b=b,
                            assay=meta.name,
                            similarity=round(sim, 3),
                            delta_pactivity=round(delta, 2),
                            sali=round(delta / denom, 2),
                        )
                    )
    cliffs.sort(key=lambda c: c.sali, reverse=True)
    return cliffs


def compute_features(
    task: TriageTask, params: FeatureParams = DEFAULT_PARAMS
) -> FeatureReport:
    """Compute the full ground-truth :class:`FeatureReport` for a task."""
    feats = [featurize_compound(c, task, params) for c in task.compounds]
    cliffs = detect_cliffs(task, feats, params)
    report = FeatureReport(
        task_id=task.task_id,
        compounds=feats,
        cliffs=cliffs,
        params=params,
    )
    report.task_liabilities = sorted(report.all_liabilities(), key=lambda x: x.value)
    return report


def featurize_smiles(smiles: str, params: FeatureParams = DEFAULT_PARAMS) -> CompoundFeatures:
    """Convenience: featurize a bare SMILES (no assay context), e.g. in notebooks."""
    return featurize_compound(Compound(id="X", smiles=smiles), None, params)


def primary_assay(task: TriageTask) -> AssayMeta | None:
    """The task's primary potency assay (public wrapper)."""
    return _primary_assay(task)


def primary_pactivity(task: TriageTask, compound_id: str) -> float | None:
    """-log10(molar) potency of a compound on the primary assay, or None."""
    return _best_pactivity(task.compound(compound_id), task)


__all__ = [
    "FeatureParams",
    "DEFAULT_PARAMS",
    "CompoundFeatures",
    "ActivityCliff",
    "FeatureReport",
    "featurize_compound",
    "featurize_smiles",
    "detect_cliffs",
    "compute_features",
    "esol_logs",
    "primary_assay",
    "primary_pactivity",
]
