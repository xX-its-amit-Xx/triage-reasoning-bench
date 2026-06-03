# TriageBench leaderboard

Suite: **all** · Tasks: **29** · Models: **2**

| Rank | Model | Decision acc. | Reasoning /3 | Cliff recall | Liability recall | Reason-gap | Overall |
|---|---|---|---|---|---|---|---|
| 1 | `heuristic` | 55% | 1.14 | 100% | 100% | 45% | **0.671** |
| 2 | `naive` | 45% | 0.05 | 28% | 7% | 45% | **0.251** |

## Per-task drill-downs

### admet_at1_sartan_lipophilicity_go — Angiotensin AT1 sartan series: choosing the developable analog

**Gold decision:** `GO` · advance C1 / drop C2, C3, C4

> C1 (irbesartan) is a potent AT1 antagonist (9 nM) that is fully Rule-of-Five compliant: MW 429, cLogP ~4.8, no RO5 violations, kinetic solubility 60 uM, stable in microsomes (CLint 18) and permeable (Papp 11). It carries no structural or DMPK liabilities and is the clean GO candidate. The more potent C2 (telmisartan, 4 nM) is blocked by HIGH_LIPOPHILICITY (cLogP 7.3), HIGH_MW (515) and poor solubility (5 uM, LOW_SOLUBILITY), and the prodrug ester C3 (candesartan cilexetil) is also high-MW, lipophilic and poorly soluble. C4 is an inactive statin counter-control confirming assay specificity. We GO with C1 because it delivers sub-10 nM potency without the soft physicochemical liabilities that compromise C2 and C3.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.643 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 100% | 0% | 0.390 | ⚠️ |

### admet_h1_antihistamine_perm_cliff_hold — H1 antihistamine series: potent but permeability- and lipophilicity-limited

**Gold decision:** `HOLD` · advance — / drop C3, C4

> C1 (terfenadine) and C2 (fexofenadine) are the two potent H1 antagonists (8 and 12 nM) and are near-identical analogs (ECFP4 Tanimoto ~0.80) differing only by oxidation of a tert-butyl group to a carboxylic acid; despite their structural closeness they diverge sharply on DMPK. C1 is permeable (Papp 15) but lipophilic (cLogP ~6.5, HIGH_LIPOPHILICITY), poorly soluble (6 uM, LOW_SOLUBILITY) and metabolically unstable (CLint 70, METABOLIC_INSTABILITY); the polar acid C2 fixes lipophilicity, solubility and stability but collapses to Papp 0.4 (LOW_PERMEABILITY), a >1.5 log permeability cliff. Both potent analogs also satisfy the basic-amine plus lipophilic-aromatic HERG_RISK structural alert. C3 (tamoxifen) and C4 (amiodarone) are inactive at H1 and serve as lipophilic counter-controls. No analog is simultaneously potent, soluble and permeable, so we HOLD on C2: it is blocked only by the optimizable LOW_PERMEABILITY liability, pending a fraction-absorbed/efflux assessment to decide whether the polar acid is orally viable.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.25 | 100% | 100% | 0.659 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.192 |  |

### admet_lipophilic_cyp_tdi_undevelopable_nogo — Lipophilic legacy cluster: potent compounds undevelopable and CYP3A4 time-dependent inhibitors

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4

> The only potent members of this cluster are also disqualified on a hard drug-drug-interaction liability. C2 (itraconazole, 18 nM) and C3 (amiodarone, 75 nM) are the sole sub-100 nM compounds, but both are mechanism-based CYP3A4 time-dependent inhibitors (CYP3A4 TDI 85% and 70%, >= 50%), which is the disqualifying CYP_TDI liability, and both are physicochemically poor (HIGH_MW, HIGH_LIPOPHILICITY, LOW_SOLUBILITY, RO5 violations; C3 additionally METABOLIC_INSTABILITY and a HERG_RISK alert). C1 (probucol) is physicochemically extreme (cLogP ~9.9, MW 517, 1 uM soluble) and only weakly active at the target (6000 nM). The physicochemically least bad molecule, C4 (atorvastatin), is inactive (4500 nM). Because every potent compound carries the disqualifying CYP_TDI liability on top of poor developability and no clean potent chemical matter exists, the chemotype is dropped: NO_GO.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ NO_GO | 1.00 | 100% | 100% | 0.733 | ⚠️ |
| `naive` | ❌ GO | 0.00 | 100% | 0% | 0.240 |  |

### admet_statin_lactone_metabolic_hold — HMG-CoA reductase statin lactone series: potent but metabolically fragile

**Gold decision:** `HOLD` · advance — / drop —

> The lactone prodrugs C1 (lovastatin) and C2 (simvastatin) are the potent members of the series, and C2 is the most potent at 6 nM HMGCR IC50, a >1.5 log activity cliff versus its near-identical gem-dimethyl analog C1 at 250 nM. However, both lactones are metabolically fragile in human liver microsomes (C2 CLint 95, C1 CLint 78 uL/min/mg, both >50), the dominant developability risk for this chemotype. The acid-form analogs C3 (pravastatin) and C4 (rosuvastatin) are metabolically stable and potent but have Caco-2 Papp < 1.0, signalling permeability/transporter dependence rather than a true block. No single analog is simultaneously potent, stable and permeable, so we HOLD: the most actionable compound is C2, blocked only by the optimizable METABOLIC_INSTABILITY liability, pending hepatocyte clearance and metabolite-ID data to confirm whether ring-opening to the active acid rescues the molecule.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.75 | 100% | 100% | 0.725 |  |
| `naive` | ❌ GO | 0.25 | 0% | 0% | 0.225 |  |

### cliffs_abl_dasatinib_dual_cliff — BCR-ABL aminothiazole series: two cliffs on one anilide ring

**Gold decision:** `GO` · advance C1 / drop C2, C3

> Two clean activity cliffs sit on a single anilide ring. Removing the ortho-chloro (C1 -> C2) drops ABL1 potency from 0.6 nM to 95 nM (delta pIC50 ~2.2), and removing the ortho-methyl (C1 -> C3) drops it to 180 nM (delta pIC50 ~2.5); both substituents enforce the productive non-planar conformation of the anilide. In contrast, swapping the piperazine hydroxyethyl for methyl (C4, 3.5 nM) barely moves potency, showing that the solubilizing tail is a tolerant vector. C1 is exquisitely potent (0.6 nM), shows no cytotoxicity flag (6% at counterscreen), is drug-like (MW 488, cLogP 3.3, 0 Ro5 violations) and carries no disqualifying alert, so it is advanced. The decision is GO on C1 with the two ortho substituents marked as non-negotiable.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.653 | ⚠️ |
| `naive` | ✅ GO | 0.25 | 0% | 100% | 0.483 | ⚠️ |

### cliffs_abl_imatinib_flag_methyl — BCR-ABL aminopyrimidine series: the 'flag methyl' cliff and a hERG hold

**Gold decision:** `HOLD` · advance — / drop C2

> This series reproduces the canonical imatinib 'flag methyl' cliff: deleting the single ortho methyl on the anilino ring (C1 -> C2) crashes ABL1 potency from 25 nM to 4200 nM (delta pIC50 ~2.2) because the methyl enforces the bioactive non-coplanar conformation. The piperazine tail edits are flat SAR: the morpholine swap (C3, 60 nM) and free-NH piperazine (C4, 110 nM) stay within ~4-fold, marking the solubilizing tail as the tolerant vector. C1 is potent (25 nM) and cytotoxicity-clean, but its basic piperazine, cLogP ~4.6 and four aromatic rings trip the HERG_RISK structural filter. With the only blocker a soft, optimizable cardiac-safety flag, the decision is HOLD: secure a hERG patch-clamp readout (and, if needed, attenuate the basic tail using the tolerant vector C3/C4 reveal) before advancing C1.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.25 | 100% | 100% | 0.659 |  |
| `naive` | ❌ GO | 0.25 | 0% | 0% | 0.225 |  |

### cliffs_cox2_celecoxib_desmethyl — COX-2 diaryl-pyrazole series: a single tolyl methyl drives potency

**Gold decision:** `GO` · advance C1 / drop C2

> The series shows a sharp, interpretable activity cliff: removing the para-methyl of the 4-methylphenyl ring (C1 -> C2) collapses COX-2 potency from 22 nM to 1800 nM (delta pIC50 ~1.9), proving that small lipophilic occupancy of the methyl pocket is load-bearing. The larger 4-Cl (C3, 140 nM) and 4-ethyl (C4, 310 nM) analogs are intermediate, confirming a tight steric optimum at that position. C1 is potent (22 nM), >300-fold COX-2 selective, drug-like (MW 381, cLogP 3.5, 0 Ro5 violations) and carries no disqualifying structural alerts, so it is advanced; the cliff defines the para-position as the key vector to respect and not erode during optimization.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.733 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 0% | 100% | 0.450 | ⚠️ |

### cliffs_egfr_gefitinib_aniline_halogen — EGFR quinazoline series: aniline halogen pattern and a hERG-risk hold

**Gold decision:** `HOLD` · advance — / drop C2

> The aniline halogen pattern controls EGFR potency. Deleting the meta-chloro (C1 -> C2) collapses potency from 3 nM to 520 nM (delta pIC50 ~2.2), a clean cliff that pins binding to the 3-chloro substituent; the 3,4-dichloro analog (C3, 12 nM) and the shortened ethyl-morpholine linker (C4, 40 nM) are tolerated, marking the solvent-exposed tail as flexible. C1 is potent (3 nM) and cytotoxicity-clean, but it pairs a basic morpholine tail with cLogP ~4.3 and three aromatic rings (tripping HERG_RISK) plus a 3-carbon propyl linker that raises a BRENK aliphatic-long-chain alert. Because both blockers are soft, optimizable flags, the decision is HOLD: generate a hERG patch-clamp readout and shorten/de-basify the tail (a vector C4 shows is tolerant and that clears the BRENK alert) before advancing C1.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.00 | 100% | 100% | 0.505 |  |
| `naive` | ❌ GO | 0.25 | 0% | 0% | 0.225 |  |

### cyp_antihypertensive_tdi_triage_go — Antihypertensive series: drop the TDI offenders, advance the reversible-only analog

**Gold decision:** `GO` · advance C4 / drop C1, C2, C3

> Three of the four candidates are potent on the cardiovascular target (C1 diltiazem 35 nM, C2 mibefradil 60 nM, C3 verapamil 45 nM), but C1, C2 and C3 are all strong time-dependent CYP3A4 inhibitors (70%, 85% and 78% after NADPH preincubation), the exact mechanism-based liability that forced mibefradil's market withdrawal. TDI is disqualifying, so C1/C2/C3 are dropped despite their potency; C2 additionally carries a hERG IC50 of 1.2 uM. The fourth compound, fluconazole (C4), is potent enough (80 nM <=100 nM), shows only reversible CYP3A4 inhibition (IC50 35 uM, TDI 10% well below the 50% mechanism-based threshold), and has a clean hERG (90 uM). Because C4 is potent and free of any disqualifying liability while the only blocker on the rest is mechanism-based CYP3A4 inactivation, this is a GO advancing C4.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.733 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 100% | 0% | 0.390 | ⚠️ |

### cyp_azole_reversible_hold — Azole antifungal with manageable reversible CYP3A4 but a structural solubility flag

**Gold decision:** `HOLD` · advance — / drop —

> Voriconazole (C2) is the developable lead: potent on CYP51 (40 nM), with CYP3A4 inhibition that is purely reversible (IC50 4 uM, TDI only 14% so no mechanism-based component) and acceptable solubility (90 uM). Reversible CYP3A4 inhibition is an expected, label-manageable DDI for this antifungal class and is not disqualifying. Ketoconazole (C3) and itraconazole (C4) are even more potent on CYP51 (25 and 8 nM) and also TDI-clean, but their reversible CYP3A4 is extreme (sub-uM IC50) and, critically, itraconazole has a kinetic solubility of only 1.5 uM (LOW_SOLUBILITY: cLogP 5.58 with 5 aromatic rings, MW 706, 2 Lipinski violations). The chemotype is clearly potent and free of disqualifying liabilities, so this is not a NO_GO; but the most potent members are gated by an optimizable developability liability (solubility/exposure) and the team should generate a solubility-improved or salt/formulation follow-up before locking the candidate. That makes the disposition a HOLD, with voriconazole (C2) as the fallback advanceable compound if the solubility fix on the more potent analogs fails.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.75 | 100% | 100% | 0.725 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.192 |  |

### cyp_macrolide_tdi_nogo — Macrolide antibacterial series killed by mechanism-based CYP3A4 inhibition

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4

> Every antibacterially useful member of this 14-membered macrolide series is a strong time-dependent (mechanism-based) CYP3A4 inhibitor. The most potent antibacterial, clarithromycin (C1, MIC 20 nM), shows 72% time-dependent CYP3A4 inhibition after NADPH preincubation, and the next-most-potent, troleandomycin (C3, MIC 80 nM), is even worse at 88% TDI with a 3 uM reversible IC50. The clean analog azithromycin (C4, TDI 12%) is the only one without mechanism-based inhibition, but it is not potent (MIC 500 nM, >100 nM). TDI is a disqualifying liability because covalent/quasi-irreversible CYP3A4 inactivation produces durable, dose-unmanageable DDIs in this polypharmacy population. Because the only potent compounds all carry the disqualifying CYP_TDI flag and the lone TDI-clean compound is not potent, the chemotype is a NO_GO.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.75 | 100% | 100% | 0.623 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.090 |  |

### cyp_pi_booster_reversible_vs_tdi_go — Antiviral series: separate a reversible-only candidate from a time-dependent CYP3A4 inactivator

**Gold decision:** `GO` · advance C3 / drop C1, C2

> Ritonavir (C1) is the most potent antiviral (protease IC50 22 nM) and the strongest CYP3A4 inhibitor (0.1 uM reversible), but it is a classic mechanism-based inactivator: 82% time-dependent CYP3A4 inhibition after NADPH preincubation crosses the 50% disqualifying threshold, and it also has LOW_SOLUBILITY (8 uM) plus HIGH_LIPOPHILICITY/HIGH_MW/RO5_VIOLATION (cLogP 5.9, MW 721, 2 Lipinski violations). C1 is therefore dropped for CYP_TDI. Itraconazole (C2) is potent (70 nM) and TDI-clean (20%) but is gated by severe LOW_SOLUBILITY (1.5 uM) and the same structural liabilities (cLogP 5.58, 5 aromatic rings, MW 706, RO5_VIOLATION). Voriconazole (C3) is potent (45 nM), shows reversible-only CYP3A4 (IC50 6 uM, TDI 16%), good solubility (95 uM), and carries no disqualifying or structural liability (0 Lipinski violations). Because C3 is potent and free of any disqualifying liability while the most potent compound (C1) is killed by mechanism-based CYP3A4 inactivation, this is a GO advancing C3 (with C2 a soluble-analog follow-up).

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.75 | 100% | 100% | 0.833 |  |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.220 | ⚠️ |

### herg_antipsychotic_qt_nogo — Tricyclic/diphenyl antipsychotic series: every potent D2 antagonist blocks hERG

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4

> All four compounds are potent D2 antagonists (Ki 2-14 nM), and every one is a frank hERG blocker: sertindole (C3, 0.0031 uM, 95%), pimozide (C4, 0.018 uM, 93%), thioridazine (C1, 0.13 uM, 90%) and mesoridazine (C2, 0.24 uM, 84%) all sit far below the 10 uM disqualifying threshold. There is no hERG-clean potent member to advance, and the lipophilic basic-amine scaffolds reinforce the hERG pharmacophore. Because the only potent compounds all carry the disqualifying HERG_BLOCK liability, the chemotype is killed.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ NO_GO | 0.75 | 100% | 100% | 0.700 | ⚠️ |
| `naive` | ❌ GO | 0.00 | 100% | 0% | 0.240 |  |

### herg_astemizole_norastemizole_cliff_go — Benzimidazole antihistamine: trimming lipophilicity converts a hERG blocker into a clean lead

**Gold decision:** `GO` · advance C2, C4 / drop C1, C3

> Astemizole (C1) is sub-nanomolar at H1 (Ki 1 nM) but an extreme hERG blocker (IC50 0.001 uM, 96% inhibition) with a lipophilic basic-amine pharmacophore - disqualifying. Removing the 4-methoxyphenethyl arm to give norastemizole (C2) drops cLogP from ~5.4 to ~3.4 and abolishes hERG block (IC50 27 uM, 11%) while keeping H1 potency (Ki 8 nM): a >4 log-unit hERG cliff on a single-modification analog (ECFP4 Tanimoto ~0.61). C2 carries no disqualifying liability, and desloratadine (C4) is an independent clean potent control. Ebastine (C3) remains a hERG blocker and is dropped. We advance C2 (and C4) - GO.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.25 | 100% | 100% | 0.737 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.210 | ⚠️ |

### herg_ebastine_lipophilicity_hold — H1 lead is hERG-clean but too lipophilic and poorly soluble to advance

**Gold decision:** `HOLD` · advance — / drop C4

> Ebastine (C1) is the most attractive lead on target and cardiac axes - potent H1 (Ki 9 nM) and hERG-clean (IC50 28 uM) - but it is undermineable on physicochemistry: cLogP > 7 (HIGH_LIPOPHILICITY), kinetic solubility 3 uM (LOW_SOLUBILITY), and microsomal CLint 71 uL/min/mg (METABOLIC_INSTABILITY). These are all soft, optimizable liabilities rather than disqualifying ones, so the chemotype is not dead, but C1 cannot be nominated as-is. Astemizole (C4) is potent but a frank hERG blocker (0.001 uM, disqualifying). The cleaner polar analog desloratadine (C2, Ki 4 nM, hERG 30 uM, solubility 41 uM, CLint 18) shows the fix is achievable. We HOLD: generate the parallel solubility/clearance package on a more polar ebastine analog (or formally advance C2) before committing.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.00 | 100% | 100% | 0.625 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.072 |  |

### herg_terfenadine_metabolite_fix — Second-generation antihistamine: rescuing a potent hERG blocker via its acid metabolite

**Gold decision:** `GO` · advance C2, C5 / drop C1, C3

> All five compounds are potent H1 antagonists (Ki <= 80 nM), so potency is not differentiating; the gate is hERG. Terfenadine (C1, hERG IC50 0.056 uM, 92% inhibition) and ebastine (C3, hERG IC50 0.6 uM, 78%) are frank hERG blockers and carry the basic-amine/high-lipophilicity hERG pharmacophore (cLogP > 6), so they are disqualified. Fexofenadine (C2) is the zwitterionic carboxylic-acid metabolite of terfenadine: a single COOH for tert-butyl swap removes hERG block (IC50 32 uM, 8%) while retaining H1 potency, and desloratadine (C5, hERG IC50 30 uM, Ki 4 nM) is an independent clean chemotype. We advance C2 and C5 and drop the hERG blockers C1 and C3.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.50 | 100% | 100% | 0.770 |  |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.270 | ⚠️ |

### pains_aldose_reductase_rhodanine_vs_clean — Aldose reductase inhibitors: rhodanine frequent-hitter vs clean chemotypes

**Gold decision:** `GO` · advance C2, C3 / drop C1, C4, C5

> AR inhibition is real for multiple chemotypes, but the single most potent apparent hit, epalrestat (C1, 35 nM), is a rhodanine: an ene-rhodanine/Michael-acceptor PAINS and reactive-group frequent hitter whose activity is mechanistically suspect and not optimizable without leaving the alert behind. The flavonoid hits quercetin (C4, 80 nM) and luteolin (C5) carry catechol PAINS alerts and behave as redox/aggregation-prone frequent hitters; the >1.5 log AR potency gap between the near-identical quercetin and luteolin (single 3-OH change) is a classic flat-SAR cliff symptomatic of non-specific behavior rather than defined binding. Two chemotypes give clean, structure-driven, comparably potent inhibition free of disqualifying alerts: zopolrestat (C2, 25 nM) and fidarestat (C3, 50 nM). Advance C2 and C3; deprioritize the rhodanine and the catechol flavonoids.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.709 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.276 | ⚠️ |

### pains_antibacterial_nitroaromatic_vs_clean_go — Antibacterial hits: nitroaromatic frequent hitters vs clean oxazolidinone

**Gold decision:** `GO` · advance C3 / drop C1, C2, C4

> Three chemotypes are potent against the pathogen, but two are nitroaromatic frequent hitters with disqualifying genotoxicity. Nitrofurantoin (C1, MIC 80 nM) is a nitrofuran carrying a BRENK nitro alert and is strongly Ames-positive (85%), flagging genotoxicity. Niclosamide (C2, MIC 95 nM) is a nitroaromatic salicylanilide protonophore/aggregator, also Ames-positive (58%) with a BRENK nitro alert and poor solubility. Both nitro scaffolds are classic redox-active screening artifacts whose antibacterial readout is confounded and whose mutagenicity is disqualifying. Linezolid (C3, MIC 70 nM) is an equally potent oxazolidinone with a defined ribosomal mechanism, no nitro/PAINS alert, a clean Ames result, and good solubility. Quercetin (C4) is a catechol PAINS but is not potent (5000 nM). Advance C3; drop the nitroaromatic genotoxic frequent hitters C1 and C2 and the inactive catechol C4. GO on the clean oxazolidinone.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ NO_GO | 0.75 | 100% | 100% | 0.490 |  |
| `naive` | ✅ GO | 0.25 | 100% | 0% | 0.483 | ⚠️ |

### pains_nfkb_all_frequent_hitters_nogo — NF-kB / anti-inflammatory screen where every potent hit is a frequent hitter

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4, C5

> Every potent hit in this cluster is a documented pan-assay frequent hitter. Curcumin (C1, 60 nM) carries a beta-diketone/Michael-acceptor PAINS motif and is one of the most notorious interference compounds in the literature; quercetin (C2, 90 nM) and nordihydroguaiaretic acid (C3, 75 nM) both contain catechol PAINS alerts and are redox-active. All three show large attenuation in the reducing-agent counterscreen, consistent with redox/covalent interference rather than specific NF-kB engagement. The only structurally cleaner compounds, genistein (C4) and resveratrol (C5), are not potent (4200 nM and 6000 nM, both well above the 100 nM bar). With no potent compound free of a disqualifying PAINS/reactive liability, the cluster cannot anchor a program. NO_GO: do not invest chemistry in this chemotype set; if NF-kB remains the target, restart hit-finding with a clean library and interference filters in place.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ NO_GO | 0.75 | 100% | 100% | 0.700 | ⚠️ |
| `naive` | ❌ GO | 0.00 | 100% | 0% | 0.246 |  |

### pains_stilbene_nrf2_methylation_cliff_hold — Stilbene Nrf2 activators: resveratrol frequent hitter vs clean methylated analog

**Gold decision:** `HOLD` · advance C2 / drop C1, C3

> Resveratrol (C1) is a textbook frequent hitter: its weak ARE EC50 (2500 nM) collapses in the detergent counterscreen (75% attenuation), pointing to colloidal-aggregation-based promiscuity rather than specific Nrf2 activation. Replacing its two free phenols on one ring with methyl ethers gives pterostilbene (C2), a near-identical analog (single dimethylation) that is genuinely potent (45 nM) and clean in the detergent counterscreen: a >1.5 log activity cliff (2500 nM vs 45 nM) that, crucially, tracks with loss of the aggregation artifact rather than a binding feature. Quercetin (C3) is a catechol PAINS frequent hitter and weak; genistein (C4) is clean but only the backup. C2 is the genuine, structure-driven, alert-free lead, but it carries high human microsomal clearance (CLint 110 uL/min/mg), an optimizable metabolic-stability liability that should be characterized before full commitment. HOLD on C2 pending a metabolic-soft-spot / CLint follow-up; drop the frequent hitters C1 and C3.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.50 | 100% | 100% | 0.692 |  |
| `naive` | ❌ GO | 0.25 | 0% | 0% | 0.225 |  |

### pxr_hmgcoa_statin_autoinduction — HMG-CoA reductase statin lead: a potency cliff colliding with PXR auto-induction

**Gold decision:** `HOLD` · advance — / drop C3, C4

> Simvastatin (C1) is a potent HMG-CoA reductase inhibitor (IC50 11 nM) and its des-methyl analog lovastatin (C2) is ~36-fold weaker (IC50 400 nM) - a clean activity cliff on a single methyl. The blocker is that the lactone statin scaffold activates PXR (C1 52%, C2 47%) and induces CYP3A4 ~2.2-2.6x; because statins are themselves CYP3A4 substrates, this is auto-induction that would erode the lead's own exposure and that of co-medications. The PXR/CYP3A4 signal is real but soft and optimizable rather than disqualifying, and the central question - whether modest in-vitro induction translates to clinically meaningful auto-induction at therapeutic exposure - cannot be answered from these data. We HOLD on C1 pending an in-vivo DDI/auto-induction readout (e.g., a midazolam interaction or repeat-dose exposure study); ketoconazole (C3) is an inactive azole control and phenobarbital (C4) an inactive inducer control.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 0.75 | 100% | 100% | 0.592 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.192 |  |

### pxr_nnrti_antiviral_induction — NNRTI antiviral lead: weighing PXR-driven CYP3A4 auto-induction against a cleaner analog

**Gold decision:** `HOLD` · advance — / drop C3, C4

> Efavirenz (C1) is the most potent NNRTI lead (RT IC50 3 nM) but it activates PXR to 56% of rifampicin and induces CYP3A4 3.1x; because NNRTIs are CYP3A4 substrates, this is auto-induction that would erode its own and partner protease-inhibitor exposure. Nevirapine (C2) is a structurally distinct analog that is ~30-fold less potent (IC50 90 nM) but cleaner on the induction axis (PXR 18%, CYP3A4 1.4x). The decision is genuinely poised: C1's induction is a soft, optimizable liability rather than a disqualifying one, and whether 3.1x in-vitro induction produces clinically problematic auto-induction at therapeutic exposure cannot be resolved from these data. We HOLD on C1 pending an in-vivo DDI/auto-induction readout, keeping the less potent but cleaner C2 in reserve as a backup if C1's induction proves clinically material. Mifepristone (C3) is an RT-inactive PXR-active control and phenobarbital (C4) an inactive inducer control.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 0.75 | 100% | 100% | 0.592 |  |
| `naive` | ❌ GO | 0.00 | 100% | 0% | 0.342 |  |

### pxr_pparg_glitazone_induction — PPAR-gamma thiazolidinedione triage: a clean insulin sensitizer versus a PXR-inducing hepatotoxic analog

**Gold decision:** `GO` · advance C1, C2 / drop C3, C4

> Rosiglitazone (C1) and pioglitazone (C2) are potent PPAR-gamma agonists (EC50 40 and 60 nM) that are clean on the PXR/CYP3A4 axis: PXR activation 12-22% and CYP3A4 induction 1.2-1.5x both sit below the induction thresholds, and microsomal clearance is low. Troglitazone (C3) matches them on PPAR-gamma potency (EC50 55 nM) but is the cautionary analog - it activates PXR to 64% of rifampicin, induces CYP3A4 3.6x, and is metabolically unstable (CLint 92 uL/min/mg), consistent with the metabolic activation that drove its real-world hepatotoxic withdrawal. We GO, advancing C1 and C2 and dropping C3 for its DDI plus metabolic-instability liabilities; phenobarbital (C4) is an inactive control that nonetheless illustrates baseline weak induction.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 0.75 | 100% | 100% | 0.640 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 100% | 0% | 0.420 | ⚠️ |

### pxr_raf_kinase_tdi_nogo — RAF kinase oncology series: PXR induction stacked on time-dependent CYP3A4 inhibition

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4

> Both potent RAF inhibitors in the diaryl-urea series, sorafenib (C1, IC50 25 nM) and its mono-fluoro analog regorafenib (C2, IC50 20 nM), carry a disqualifying double-hit DDI profile: they activate PXR (58% and 71% of rifampicin, inducing CYP3A4) AND they are potent time-dependent (mechanism-based) inhibitors of CYP3A4 (KI 0.06 and 0.09 uM, well below the 10 uM flag). This simultaneous induction-plus-irreversible-inhibition makes systemic CYP3A4 exposure unpredictable and is unacceptable for a combination-oncology agent. Because the only potent compounds both carry the disqualifying CYP_TDI liability, the series is a NO_GO; clotrimazole (C3) is an inactive azole RAF-control that mirrors the TDI alert, and carbamazepine (C4) is an inactive inducer control. The high lipophilicity and low solubility of the diaryl-ureas compound the case.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ NO_GO | 1.00 | 100% | 100% | 0.733 | ⚠️ |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.090 |  |

### pxr_rifamycin_antitb_ddi — Rifamycin antitubercular series: PXR-driven CYP3A4 induction and the gut-restricted escape

**Gold decision:** `GO` · advance C3 / drop C1, C2, C4

> All three rifamycins clear M. tuberculosis RpoB at submicromolar MIC, but rifampicin (C1) and rifapentine (C2) are flagrant systemic PXR agonists (88% and 72% of rifampicin's own maximal activation) that drive CYP3A4 6.8-9.5x, which would gut the partner antiretroviral and contraceptive levels via DDI. The decisive pharmacology nuance is rifaximin (C3): structurally a rifamycin with full anti-mycobacterial potency, but it is gut-restricted with negligible systemic exposure, so its PXR signal (14%) and CYP3A4 induction (1.3x) sit below the induction thresholds. We advance C3 as the low-systemic-DDI option and drop the strong inducers C1/C2 for this co-medication-heavy regimen; phenobarbital (C4) is an inactive scaffold control. Rifaximin still carries optimizable physicochemical burden (high MW, high cLogP, low solubility, Ro5) that formulation must manage, but none of these is disqualifying.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ NO_GO | 1.00 | 100% | 100% | 0.523 |  |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.240 | ⚠️ |

### tox21_ar_antagonist_nitroaromatic_genotox — Androgen-receptor antagonists: deselect the genotoxic nitroaromatics, advance the clean amide

**Gold decision:** `GO` · advance C1, C2 / drop C3, C4, C5

> Bicalutamide (C1, IC50 60 nM) and enzalutamide (C2, IC50 22 nM) are potent AR antagonists, confirmed on the Tox21 AR-LUC reporter (78% and 85% inhibition), and both are Ames-negative (1.2x and 1.3x revertants, below the 2x threshold). Bicalutamide is structurally clean; enzalutamide carries only a soft BRENK thiocarbonyl alert and is LOW_SOLUBILITY (8 uM). Because at least one potent compound (bicalutamide, and also enzalutamide) is free of disqualifying liabilities, this is a GO advancing C1 and C2. The nitroaromatic members - flutamide (C3), its potent active metabolite hydroxyflutamide (C4, IC50 19 nM) and nilutamide (C5) - all fire the Ames assay (3.9-4.6x) because the para-nitroaromatic is bioreduced to mutagenic species (GENOTOXICITY, plus a BRENK nitro alert), so all three are dropped regardless of potency.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.25 | 100% | 100% | 0.743 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.228 | ⚠️ |

### tox21_isoflavone_erbeta_selectivity — ER-beta-selective isoflavone agonists with a Tox21 ER-alpha / cytotox off-target signal

**Gold decision:** `HOLD` · advance — / drop C4

> Genistein (C1) is the intended lead: it is potent on ER-beta (EC50 12 nM) and a structurally clean isoflavone, but it lights up the Tox21 ER-alpha reporter at 71% of the estradiol maximum and shows 62% HepG2 viability loss (a nonspecific cytotoxicity signal) - both above the 50% counterscreen threshold. These are not disqualifying chemotype-killers (CYTOTOXICITY and an off-target selectivity issue are optimizable), so the chemotype is not dead, but the lead cannot advance until ER-alpha selectivity and the source of the cytotox signal are characterized. Formononetin (C3) is a promising clean, selective, potent backup but needs orthogonal confirmation. Raloxifene (C4) is potent but is a different, highly lipophilic SERM chemotype carrying HIGH_LIPOPHILICITY/LOW_SOLUBILITY/HERG_RISK and is not the isoflavone series. The verdict is HOLD: generate ER-alpha/ER-beta selectivity ratios and a clean-vs-tox cytotoxicity orthogonal assay on C1/C3 before a GO.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ❌ GO | 1.00 | 100% | 100% | 0.505 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.072 |  |

### tox21_ppar_tzd_mito_hepatotox — PPAR-gamma thiazolidinediones: drop the mitochondrial/hepatotox member, advance the clean TZD

**Gold decision:** `GO` · advance C1, C2 / drop C3, C4

> Rosiglitazone (C2, EC50 18 nM) and pioglitazone (C1, EC50 35 nM) are both potent PPAR-gamma agonists and both are clean on the Tox21 mitochondrial-membrane-potential and HepG2 viability counterscreens (11-14% mito loss, 9-12% viability loss, all well under 50%). They share only the soft, class-wide BRENK thiazolidinedione (thioester) structural alert, which is optimizable and not disqualifying, so at least one potent clean compound exists - this is a GO advancing C1 and C2. Troglitazone (C3) is the cautionary member: it is itself potent on PPAR-gamma (55 nM) but drops mitochondrial membrane potential by 72% and HepG2 viability by 68% (both >=50%), a clear CYTOTOXICITY/mito liability matching its real-world fatal hepatotoxicity, and it is also LOW_SOLUBILITY (5 uM, ESOL logS < -5); it is dropped despite its potency. Ciglitazone (C4) is clean on tox but is essentially inactive (2400 nM) and is dropped on potency.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ GO | 1.00 | 100% | 100% | 0.673 | ⚠️ |
| `naive` | ✅ GO | 0.00 | 0% | 0% | 0.270 | ⚠️ |

### tox21_serm_triphenylethylene_genotox — Triphenylethylene SERMs: potent ER antagonists undone by genotoxicity and physchem

**Gold decision:** `NO_GO` · advance — / drop C1, C2, C3, C4

> Every potent member of this triphenylethylene series carries a disqualifying genotoxicity flag. Tamoxifen (C1, IC50 9 nM) and clomifene (C3, IC50 35 nM) are the potent antagonists, and both are Ames-positive (4.2x and 5.1x revertants, well above the 2x threshold) - consistent with the known DNA-adduct chemistry of this scaffold. Toremifene (C2) is also Ames-positive (3.8x) but not even potent (350 nM). On top of the GENOTOXICITY, the whole stilbene chemotype is HIGH_LIPOPHILICITY (cLogP ~6), LOW_SOLUBILITY (3-4 uM, ESOL logS < -5), HERG_RISK, and BRENK-flagged (stilbene; C2 also alkyl_halide). The only Ames-clean compound, raloxifene (C4), is a different benzothiophene SERM that is not potent here (480 nM) and is itself lipophilic and hERG-risk, so it cannot rescue the series. Because the only potent compounds are all genotoxic, the chemotype is dropped: NO_GO.

| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |
|---|---|---|---|---|---|---|
| `heuristic` | ✅ NO_GO | 1.50 | 100% | 100% | 0.800 |  |
| `naive` | ❌ GO | 0.00 | 0% | 0% | 0.090 |  |
