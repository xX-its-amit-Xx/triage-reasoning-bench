"""Verify staged triage tasks against the RDKit ground truth and promote the
passing ones into the dataset.

Reads every ``triagebench/datasets/_staging/*.json`` (each a ``{"tasks":[...]}``
blob produced by the dataset-authoring workflow), then for each task checks the
invariants that make scoring objective:

* schema validity (pydantic ``TriageTask``);
* every SMILES parses in RDKit;
* ``gold.must_flag_liabilities`` is a subset of what ``features`` actually
  computes from the data (no claiming a liability the data doesn't trigger);
* every ``gold.must_flag_cliff`` is actually detected by the SALI cliff finder;
* advance/drop reference real ids and are internally consistent;
* (warning only) the gold decision agrees with the heuristic decision rule.

Passing tasks are written to ``triagebench/datasets/tasks/<task_id>.json``.

Usage:
    uv run --no-sync python tools/build_dataset.py            # verify + report
    uv run --no-sync python tools/build_dataset.py --promote  # also write tasks/
    uv run --no-sync python tools/build_dataset.py --promote --clean
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "triagebench"
STAGING = PKG / "datasets" / "_staging"
TASKS = PKG / "datasets" / "tasks"

from triagebench.agents.mock import DISQUALIFYING  # noqa: E402
from triagebench.features import compute_features, primary_pactivity  # noqa: E402
from triagebench.schema import Decision, Liability, TriageTask  # noqa: E402

# Liabilities that are MEASURED (assay-derived) and therefore unambiguously
# contradict advancing a compound. Structural alerts (PAINS/Brenk/reactive group)
# are advisory and can be legitimately expert-overridden (e.g. rifamycins trip a
# Michael-acceptor alert; many marketed anilines trip a PAINS-A pattern), so they
# are deliberately NOT enforced here.
HARD_DISQUALIFYING = {Liability.GENOTOXICITY, Liability.HERG_BLOCK, Liability.CYP_TDI}


def _heuristic_decision(task: TriageTask, rep) -> Decision:
    pacts = {c.id: primary_pactivity(task, c.id) for c in task.compounds}
    potent = [cid for cid in pacts if pacts[cid] is not None and pacts[cid] >= 6.0]
    clean_potent = [cid for cid in potent if not (rep.liabilities_for(cid) & DISQUALIFYING)]
    if clean_potent:
        return Decision.GO
    if potent:
        soft_only = all(not (rep.liabilities_for(cid) & DISQUALIFYING) for cid in potent)
        return Decision.HOLD if soft_only else Decision.NO_GO
    return Decision.NO_GO


# Common synonyms authors reach for, mapped to the canonical Liability vocab.
LIABILITY_ALIASES = {
    "CYP3A4_INDUCTION": "PXR_ACTIVATION",   # induction is the PXR-mediated consequence
    "CYP_INDUCTION": "PXR_ACTIVATION",
    "HERG": "HERG_BLOCK",
    "QT_PROLONGATION": "HERG_BLOCK",
    "DDI": "CYP3A4_INHIBITION",
    "CYP3A4_TDI": "CYP_TDI",
    "MUTAGENICITY": "GENOTOXICITY",
}


def _normalize(data: dict) -> dict:
    """Map liability synonyms to the canonical vocabulary and dedupe (order-preserving)."""
    gold = data.get("gold", {})
    raw = gold.get("must_flag_liabilities", [])
    seen: list[str] = []
    for tok in raw:
        canon = LIABILITY_ALIASES.get(tok, tok)
        if canon not in seen:
            seen.append(canon)
    gold["must_flag_liabilities"] = seen
    return data


def verify_task(data: dict) -> tuple[TriageTask | None, list[str], list[str]]:
    """Return (task_or_None, errors, warnings)."""
    data = _normalize(data)
    errors: list[str] = []
    warnings: list[str] = []
    try:
        task = TriageTask.model_validate(data)
    except Exception as exc:
        return None, [f"schema: {exc}"], []

    rep = compute_features(task)

    # SMILES validity
    for cf in rep.compounds:
        if not cf.valid:
            errors.append(f"invalid SMILES for {cf.id}: {cf.error}")

    # liabilities subset
    computed = rep.all_liabilities()
    missing_liab = set(task.gold.must_flag_liabilities) - computed
    if missing_liab:
        errors.append(
            "gold must_flag_liabilities not produced by features: "
            + ", ".join(sorted(l.value for l in missing_liab))
            + f" (computed: {sorted(l.value for l in computed)})"
        )

    # cliffs detected
    detected = rep.cliff_keys()
    for cp in task.gold.must_flag_cliffs:
        if cp.key() not in detected:
            errors.append(
                f"gold cliff {cp.compound_a}/{cp.compound_b} [{cp.assay}] not detected by SALI "
                f"(detected: {[sorted(k) for k in detected]})"
            )

    # A compound the gold ADVANCES must not carry a MEASURED disqualifying
    # liability (genotox / hERG block / TDI) — else the "objective" ground truth
    # contradicts the decision. This catches false-positive liability flags, not
    # just missing ones. (Structural alerts are advisory; see HARD_DISQUALIFYING.)
    for cid in task.gold.advance:
        bad = rep.liabilities_for(cid) & HARD_DISQUALIFYING
        if bad:
            errors.append(
                f"advanced compound {cid} carries disqualifying liabilities "
                f"{sorted(l.value for l in bad)} — contradicts the GO/advance"
            )

    # advance/drop consistency
    ids = {c.id for c in task.compounds}
    overlap = set(task.gold.advance) & set(task.gold.drop)
    if overlap:
        errors.append(f"advance and drop overlap: {overlap}")
    if task.gold.decision == Decision.GO and not task.gold.advance:
        warnings.append("decision GO but advance is empty")
    if task.gold.decision == Decision.NO_GO and task.gold.advance:
        warnings.append("decision NO_GO but advance is non-empty")

    # decision sanity (warn only — gold may legitimately differ)
    hd = _heuristic_decision(task, rep)
    if hd != task.gold.decision:
        warnings.append(f"heuristic decision {hd.value} != gold {task.gold.decision.value}")

    # at least 4 stages
    if len(task.gold.stages) != 4:
        warnings.append(f"{len(task.gold.stages)} gold stages (expected 4)")

    return task, errors, warnings


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--promote", action="store_true", help="write passing tasks to tasks/")
    ap.add_argument("--clean", action="store_true", help="empty tasks/ before promoting")
    ap.add_argument("--staging", default=str(STAGING))
    args = ap.parse_args()

    staging = Path(args.staging)
    files = sorted(staging.glob("*.json"))
    if not files:
        print(f"no staging files in {staging}", file=sys.stderr)
        return 1

    if args.promote and args.clean and TASKS.is_dir():
        for f in TASKS.glob("*.json"):
            f.unlink()

    n_pass = n_fail = 0
    seen_ids: set[str] = set()
    passing: list[TriageTask] = []
    by_suite: dict[str, int] = {}

    for f in files:
        try:
            blob = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"\n[{f.name}] FILE PARSE ERROR: {exc}")
            n_fail += 1
            continue
        tasks = blob.get("tasks", blob if isinstance(blob, list) else [blob])
        print(f"\n=== {f.name}: {len(tasks)} task(s) ===")
        for data in tasks:
            tid = data.get("task_id", "?")
            task, errors, warnings = verify_task(data)
            if tid in seen_ids:
                errors.append(f"duplicate task_id {tid}")
            if task is not None and not errors:
                seen_ids.add(tid)
                passing.append(task)
                by_suite[task.suite] = by_suite.get(task.suite, 0) + 1
                n_pass += 1
                w = f"  [warn] {'; '.join(warnings)}" if warnings else ""
                print(f"  PASS  {tid:<34} {task.gold.decision.value:<5}{w}")
            else:
                n_fail += 1
                print(f"  FAIL  {tid}")
                for e in errors:
                    print(f"        - {e}")
                for w in warnings:
                    print(f"        [warn] {w}")

    print(f"\n{'='*60}\nPASS {n_pass}  FAIL {n_fail}  | suites: {by_suite}")

    if args.promote:
        TASKS.mkdir(parents=True, exist_ok=True)
        for task in passing:
            out = TASKS / f"{task.task_id}.json"
            out.write_text(task.model_dump_json(indent=2), encoding="utf-8")
        print(f"promoted {len(passing)} tasks -> {TASKS}")

    return 0 if n_fail == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
