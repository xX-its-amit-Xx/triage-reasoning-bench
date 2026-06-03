# triage-reasoning-bench

**Benchmark LLM agents on multi-step small-molecule hit-to-lead triage reasoning —
and grade the *reasoning*, not just the answer.**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![RDKit](https://img.shields.io/badge/ground--truth-RDKit-green)

`triage-reasoning-bench` (import name **`triagebench`**) gives an LLM agent a small
set of candidate drug molecules with their assay data and asks it to do what a
medicinal chemist does early in a drug-discovery project: **triage** the
compounds across four stages of reasoning and produce a structured *go / no-go*
decision **plus the reasoning trace that justifies it**. We then grade both — the
final decision **and** the quality of the reasoning — against expert-written,
**RDKit-verified** gold rationales.

The headline metric is the **reasoning-answer gap**: cases where the agent reached
the *right* call for the *wrong* (or missing) reasons. A model that drops a
compound because "it's less potent" when the real reason is a fatal hERG cardiac
liability got lucky, not smart — and TriageBench is built to catch exactly that.

---

## Table of contents

- [The idea in one picture](#the-idea-in-one-picture)
- [A plain-language primer (for non-chemists)](#a-plain-language-primer-for-non-chemists)
- [How scoring works](#how-scoring-works)
- [Install](#install)
- [Quickstart](#quickstart)
- [Pluggable agents (bring your own model)](#pluggable-agents-bring-your-own-model)
- [The inspect-ai integration](#the-inspect-ai-integration-one-import)
- [The dataset](#the-dataset)
- [The ground-truth feature layer](#the-ground-truth-feature-layer)
- [Output schema](#output-schema)
- [Cookbook](#cookbook)
- [Reproducibility](#reproducibility)
- [Limitations & honest caveats](#limitations--honest-caveats)
- [License & citation](#license--citation)

---

## The idea in one picture

```
                 ┌─────────────────────────── a triage task ───────────────────────────┐
                 │  4–6 candidate compounds (SMILES) + assay data + project context     │
                 └──────────────────────────────────┬───────────────────────────────────┘
                                                     │  (gold answer hidden)
                          ┌──────────────────────────▼──────────────────────────┐
                          │                    LLM agent                         │
                          │   stage 1  hit triage & bioactivity sanity-check     │
                          │   stage 2  SAR / activity-cliff awareness            │
                          │   stage 3  ADMET / DMPK liability flags              │
                          │   stage 4  final go / no-go with justification       │
                          └──────────────────────────┬──────────────────────────┘
                                                     │  structured AgentDecision
   ┌──────────────────── RDKit ground truth ────────▼──────────────── expert gold ─────────┐
   │  descriptors · PAINS/Brenk · SALI activity cliffs · CYP/PXR/hERG liability rules       │
   └────────────────────────────────────────┬───────────────────────────────────────────────┘
                                             ▼
       decision accuracy · per-stage reasoning rubric (0–3) · cliff-awareness recall
                · liability recall · REASONING-ANSWER GAP · overall composite
```

---

## A plain-language primer (for non-chemists)

The whole point of this benchmark is to make expert medicinal-chemistry reasoning
**legible**. Here is everything you need to follow it.

**Hit-to-lead triage.** Drug discovery starts by screening many molecules against
a *target* (usually a protein that drives a disease). The molecules that show
activity are called **hits**. You can't develop them all, so a team *triages*
them — keeps the promising ones, drops the doomed ones, and decides what to
optimize. Doing this well requires looking past raw potency at a dozen ways a
molecule can fail later. That judgement is what we benchmark.

**A molecule, as data.** Each compound is given as a **SMILES** string (a text
encoding of its 2-D structure, e.g. `CC(=O)Oc1ccccc1C(=O)O` is aspirin) plus
numbers from lab assays.

**Potency and IC50 / EC50 / Ki.** How strongly a molecule acts on a target is a
concentration: an **IC50** of 10 nM means it takes only 10 nanomolar to half-
inhibit the target — very potent. 10,000 nM (10 µM) is weak. **Lower is more
potent** for IC50/EC50/Ki. We often use **pIC50 = −log10(molar IC50)**, so 10 nM →
pIC50 8, and a "log unit" is a 10× change in potency.

**Activity cliff.** Two molecules that are *almost identical* in structure but
differ *enormously* in potency. Example: adding a single methyl group makes a
compound 1000× more potent (the famous "magic methyl"). Cliffs are gold for a
chemist — they reveal exactly which part of the molecule the target cares about —
but they also mean the structure-activity relationship (SAR) is treacherous:
small changes have big consequences. We detect cliffs objectively with the
**SALI** (Structure-Activity Landscape Index): *|Δpotency| ÷ (1 − similarity)*,
where Δpotency is the difference in log-activity (pIC50) between the two
compounds and similarity is the Tanimoto overlap of ECFP4 fingerprints. A pair
that is very similar (denominator near zero) but very different in potency
(large numerator) gets a high SALI — the signature of a cliff.

**ADMET / DMPK liabilities.** "Being potent" is necessary but nowhere near
sufficient. A drug also has to be **A**bsorbed, **D**istributed, **M**etabolized,
**E**xcreted, and not **T**oxic (ADMET; DMPK = drug metabolism & pharmacokinetics).
The common killers TriageBench scores for:

- **PXR activation → CYP3A4 induction (a drug-drug-interaction, or DDI, risk).**
  **PXR** (Pregnane X Receptor) is a sensor protein in your liver and gut. When a
  drug switches PXR on, the cell ramps up production of **CYP3A4** — the single
  enzyme that metabolizes more than half of all marketed drugs. The consequence:
  your drug (and any *other* drug the patient takes) gets chewed up faster, so
  doses stop working. A drug that strongly induces CYP3A4 is a clinical liability.
  *(Rifampicin, the TB antibiotic, is the textbook strong PXR agonist.)*
- **CYP3A4 inhibition (the mirror-image DDI).** Instead of speeding metabolism up,
  the drug *jams* CYP3A4, so co-administered drugs build up to toxic levels.
  Worse is **time-dependent / mechanism-based inhibition (TDI)**: the drug is
  turned into a reactive species that *permanently* destroys the enzyme — a
  serious, usually deal-breaking liability.
- **hERG block (cardiac safety).** **hERG** is a heart potassium-channel protein.
  Block it and you prolong the heart's electrical cycle (the QT interval), which
  can cause fatal arrhythmias. Several drugs (terfenadine, cisapride) were pulled
  from the market for this. Basic, greasy molecules are the usual offenders.
- **PAINS / frequent hitters / reactive groups.** Some molecules *look* active in
  assays but are lying: **PAINS** (Pan-Assay INterference compoundS) are
  substructures (catechols, quinones, rhodanines…) that produce false positives
  across many unrelated assays. **Reactive groups** (Michael acceptors, aldehydes,
  epoxides) stick to proteins non-specifically. A "hit" that is really a PAINS is
  a trap, not a lead.
- **Solubility & lipophilicity.** Too greasy (high **cLogP**) and a molecule won't
  dissolve, binds promiscuously, and is metabolized fast. The **Rule of Five**
  (MW < 500, cLogP < 5, H-bond donors < 5, acceptors < 10) is a rough
  drug-likeness sanity check.
- **Metabolic instability, permeability, plasma stability.** A drug cleared too
  fast (high microsomal **CLint**, short half-life), that can't cross membranes
  (low Caco-2 permeability), or that hydrolyses in blood won't reach its target.

A good triage weighs *all* of this. TriageBench's gold rationales are written in
these terms, and its scorer checks whether the agent surfaced them.

---

## How scoring works

For every task the agent returns a structured `AgentDecision` (a four-stage
`ReasoningTrace` + a `GO`/`NO_GO`/`HOLD` decision + which compounds to
advance/drop). The `RubricScorer` grades it against the gold rationale and the
RDKit ground truth, producing a `ScoreCard`:

| Metric | What it measures |
|---|---|
| **decision accuracy** | Did the agent reach the right `GO`/`NO_GO`/`HOLD`? |
| **decision score** | Decision correctness blended with *which* compounds it advanced/dropped. |
| **reasoning rubric (0–3 ×4 stages)** | Per stage, how well the agent covered the gold's expert key points. |
| **cliff-awareness recall** | Of the activity cliffs a competent analyst must notice, how many did the agent name (by compound pair)? |
| **liability recall** | Of the decision-critical ADMET liabilities, how many did the agent flag? |
| **reasoning-answer gap** | `True` when the decision is right but the reasoning is weak/incomplete (right answer, wrong reason). |
| **overall** | Weighted composite in [0,1]: `0.30·decision + 0.40·(rubric/3) + 0.15·cliff + 0.15·liability`. |

The default scorer is **deterministic and offline** — it matches the agent's text
against the gold key points and a controlled liability vocabulary, so runs are
fully reproducible with no API calls. You can pass an LLM judge for higher-fidelity
grading (see `RubricScorer(judge=...)`).

Crucially, the *liabilities* and *cliffs* the scorer expects are not hand-asserted
opinions — they are **computed by RDKit** (`triagebench/features.py`) and the gold
is verified to be a subset of them at dataset-build time. That's what keeps the
grade objective.

---

## Install

The project uses [`uv`](https://docs.astral.sh/uv/). The **core** install is
deliberately light (RDKit + numpy + pandas + pydantic) so the feature layer, the
scorer, and the offline workflow all run with a minimal, reproducible environment.

```bash
# core (offline agents, scoring, feature layer, CLI)
uv pip install -e .

# with model backends and the eval harness
uv pip install -e ".[anthropic,openai,inspect]"   # or ".[all]"
uv pip install -e ".[dev]"                          # tests
```

Plain `pip install -e .` works too. RDKit ships wheels for CPython 3.11/3.12; if
you're on a newer interpreter without an RDKit wheel, pin a 3.12 environment.

---

## Quickstart

Everything below runs **with no API key** using the built-in offline agents.

```bash
# what's in the dataset?
triagebench list                 # all tasks
triagebench list --suites        # thematic suites (pxr, herg, pains, tox21, ...)

# inspect the RDKit ground truth for one task
triagebench features pxr_rifamycin_antitb_ddi

# benchmark two offline baselines on the PXR suite and write a report
triagebench run --model heuristic --model naive --suite pxr --report report.html

# aggregate / re-score saved runs
triagebench score runs/heuristic__pxr.json runs/naive__pxr.json
```

`heuristic` is a strong reference agent that reads the RDKit ground truth and
writes a real four-stage trace; `naive` only looks at potency and ignores ADMET
and cliffs — it exists to *demonstrate the reasoning-answer gap*.

Same thing from Python:

```python
from triagebench.harness import run_model
from triagebench.report import write_report

results = [run_model(spec, suite="pxr") for spec in ("heuristic", "naive")]
write_report(results, "report.html")
for r in results:
    s = r.summary
    print(f"{r.model:>10}  decision={s.decision_accuracy:.0%}  "
          f"reasoning={s.mean_reasoning_rubric:.2f}/3  gap={s.reasoning_answer_gap_rate:.0%}")
```

Score a single task and read the drill-down:

```python
from triagebench import load_task, get_agent, score_task

task = load_task("pxr_rifamycin_antitb_ddi")
decision = get_agent("heuristic").run(task)
card = score_task(task, decision)
print(card.decision_correct, card.reasoning_rubric_mean, card.reasoning_answer_gap)
```

---

## Pluggable agents (bring your own model)

Resolve an agent from a string spec with `get_agent` (or `--model` on the CLI):

| spec | backend |
|---|---|
| `heuristic` | offline ground-truth reference agent |
| `naive` | offline potency-only agent (weak reasoning) |
| `replay:<dir>` | replays recorded responses from `<dir>` (ship real model runs reproducibly) |
| `anthropic:claude-...` | Claude via the Anthropic API (needs `ANTHROPIC_API_KEY`) |
| `openai:gpt-...` | GPT via the OpenAI API (needs `OPENAI_API_KEY`) |
| `ollama:llama3.2:1b` | a **local** model via [Ollama](https://ollama.com) — **no API key** |
| `claude-...` / `gpt-...` | provider inferred from the model name |
| `auto` / `auto:<ollama-model>` | Anthropic if keyed, else OpenAI if keyed, else local Ollama |

The `ollama` backend talks to a local Ollama server over its OpenAI-compatible
endpoint (set `OLLAMA_HOST` to point elsewhere), so you can benchmark a real model
with zero keys and zero cost:

```bash
ollama serve & ollama pull llama3.2:1b
triagebench run --model ollama:llama3.2:1b --suite pxr --report ollama.html
```

```bash
export ANTHROPIC_API_KEY=...   export OPENAI_API_KEY=...
triagebench run \
  --model anthropic:claude-opus-4-6 \
  --model openai:gpt-4o \
  --model heuristic \
  --suite pxr --report claude_vs_gpt.html
```

To benchmark a **completely custom agent**, subclass `triagebench.agents.Agent`,
implement `run(task) -> AgentDecision`, and hand it to `run_suite`:

```python
from triagebench.agents import Agent
from triagebench.harness import run_suite
from triagebench.datasets import load_suite

class MyAgent(Agent):
    name = "my-agent"
    def run(self, task):
        ...  # your logic; return an AgentDecision
        return decision

result = run_suite(MyAgent(), load_suite("pxr"))
```

API responses are **cached on disk** (keyed by model + prompt + seed) so a given
configuration is only ever paid for once and re-runs are instant and reproducible.

---

## The inspect-ai integration (one import)

Already using the UK AISI [`inspect-ai`](https://inspect.aisi.org.uk/) framework?
TriageBench ships as a ready-made inspect `Task`, so you can grade any inspect-
supported model with TriageBench's rubric:

```bash
inspect eval triagebench.harness:triage_task --model anthropic/claude-opus-4-6 -T suite=pxr
```

or in Python:

```python
from inspect_ai import eval
from triagebench.harness import triage_task

eval(triage_task(suite="pxr"), model="openai/gpt-4o")
```

The inspect scorer reports `overall`, `decision_accuracy`, `reasoning_rubric`,
`cliff_recall`, and `liability_recall` as metrics, and stashes the full
`ScoreCard` in each sample's metadata.

---

## The dataset

25+ hand-curated triage tasks across thematic suites, each with 4–6 compounds, an
expert gold decision, and a stage-by-stage gold rationale:

| suite | theme |
|---|---|
| `pxr` | PXR activation → CYP3A4 induction (drug-drug interactions) |
| `cyp` | CYP3A4 inhibition — reversible vs time-dependent (TDI) |
| `herg` | hERG / cardiac (QT) safety |
| `pains` | assay-interference / frequent-hitter triage |
| `tox21` | off-target nuclear-receptor / stress-pathway liabilities |
| `admet` | physicochemical / DMPK developability |
| `cliffs` | activity-cliff-centric SAR triage |

**Provenance & honesty.** Compound structures are real and sourced from
[ChEMBL](https://www.ebi.ac.uk/chembl/) (canonical SMILES, with ChEMBL IDs
recorded per compound). The pharmacology is real (rifampicin really is a PXR
agonist; terfenadine really blocks hERG). The *numeric assay values* are chosen to
be **representative of published ranges** and internally consistent — they are not
each a specific cited literature datapoint. The benchmark's objectivity does not
rest on those numbers being exact: the **structural** ground truth (PAINS/Brenk
alerts, activity cliffs, descriptors) is genuinely computed by RDKit from the real
structures, and every gold liability/cliff is verified against it
(`tools/build_dataset.py`).

---

## The ground-truth feature layer

`triagebench/features.py` computes, from SMILES + assay data, *what a competent
analyst should notice*:

- **descriptors**: MW, cLogP, TPSA, HBD/HBA, rotatable bonds, aromatic rings,
  Fsp3, QED, Lipinski violations, ESOL solubility estimate, ligand efficiency;
- **structural alerts**: PAINS, Brenk, and a focused reactive-electrophile screen;
- **activity cliffs**: ECFP4 Tanimoto + Δpotency, ranked by SALI;
- **assay-derived liabilities**: PXR activation, CYP3A4 inhibition / TDI, hERG
  block, genotoxicity, cytotoxicity, metabolic instability, permeability,
  solubility — inferred from the counter-screen data by **medchem rules kept in
  code**, never leaked into the data the agent sees.

That last point matters: the agent is shown only realistic assay metadata
(target, readout, units) and must apply the knowledge *itself* — which is exactly
what the scorer measures. Thresholds live in `FeatureParams` and are fully
transparent.

```python
from triagebench.features import featurize_smiles
f = featurize_smiles("O=C1CSC(=S)N1")     # a rhodanine
print(f.pains_alerts, [l.value for l in f.liabilities])
```

---

## Output schema

Agents must return an `AgentDecision` (see `triagebench/schema.py`):

```jsonc
{
  "task_id": "pxr_rifamycin_antitb_ddi",
  "decision": "NO_GO",                       // GO | NO_GO | HOLD
  "advance": [], "drop": ["C1", "C3"],
  "confidence": 0.8,
  "reasoning": { "stages": [
    {"stage": "hit_triage", "observations": [...], "flags": [...], "conclusion": "..."},
    {"stage": "sar_cliff",  "observations": [...], "flags": ["activity cliff C2 vs C3"], "conclusion": "..."},
    {"stage": "admet",      "observations": [...], "flags": ["PXR activation -> CYP3A4 induction"], "conclusion": "..."},
    {"stage": "decision",   "observations": [...], "flags": [], "conclusion": "..."}
  ]},
  "justification": "..."
}
```

Malformed model output never crashes a run: it is salvaged into a scoreable
(weak) decision so the suite always completes.

---

## Cookbook

End-to-end worked examples on real public data live in [`cookbook/`](cookbook/):

1. **`01_one_task_walkthrough.ipynb`** — one task from SMILES → features → agent →
   scored reasoning trace.
2. **`02_claude_vs_gpt_pxr.md`** — benchmark Claude vs GPT (vs offline baselines)
   on the PXR triage suite and render a leaderboard.
3. **`03_bring_your_own_agent.py`** — wrap an arbitrary model/agent and score it.
4. **`04_inspect_ai_integration.py`** — adopt TriageBench inside an inspect-ai
   eval pipeline with one import.

---

## Reproducibility

- **Deterministic scoring** — the default rubric is lexical, no API calls.
- **Cached responses** — model outputs are cached by `(model, prompt, seed)`.
- **Seeds & temperature 0** by default in `AgentConfig`.
- **Versioned dataset** — tasks are plain JSON, RDKit-verified at build time.

---

## Limitations & honest caveats

- The default reasoning scorer is **lexical** (controlled-vocabulary + key-point
  coverage). It is reproducible and surprisingly discriminating, but it can be
  fooled by keyword-stuffing and can miss correct paraphrases. Use the LLM-judge
  hook for high-stakes grading.
- Assay **values are representative**, not a specific literature reading (see
  [provenance](#the-dataset)). The structural ground truth is real and computed.
- The feature layer's property predictions (ESOL solubility, hERG pharmacophore,
  LE) are **heuristics**, intended to flag *risk*, not to replace measured data.
- This is a benchmark of *reasoning legibility*, **not** a substitute for
  wet-lab validation or a regulatory tool.

---

## License & citation

Licensed under the **GNU General Public License v3.0** — see [LICENSE](LICENSE).

```bibtex
@software{triage_reasoning_bench,
  title  = {triage-reasoning-bench: benchmarking LLM agents on small-molecule
            hit-to-lead triage reasoning},
  year   = {2026},
  note   = {https://github.com/triage-reasoning-bench/triage-reasoning-bench},
  license = {GPL-3.0-or-later}
}
```

Structures and bioactivity context are derived from public sources including
**ChEMBL** (EMBL-EBI), the **Tox21** program, and the medicinal-chemistry
literature. TriageBench is an independent project and is not affiliated with or
endorsed by those resources.
