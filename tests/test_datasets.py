"""Integration tests over the curated dataset.

These assert the *objectivity invariants* on every shipped task. They skip
cleanly when the dataset has not been generated yet (e.g. a fresh checkout before
``tools/build_dataset.py`` has run), and enforce the >=25-task requirement once it
has.
"""

from __future__ import annotations

import pytest

from triagebench.datasets import list_suites, list_tasks, load_all, load_suite
from triagebench.features import compute_features
from triagebench.schema import Liability

TASKS = load_all()

# Measured liabilities that unambiguously contradict advancing a compound.
# (Structural alerts like PAINS/reactive group are advisory / expert-overridable.)
HARD_DISQUALIFYING = {Liability.GENOTOXICITY, Liability.HERG_BLOCK, Liability.CYP_TDI}

pytestmark = pytest.mark.skipif(not TASKS, reason="dataset not generated yet")


def test_at_least_25_tasks():
    assert len(TASKS) >= 25, f"only {len(TASKS)} tasks"


def test_suites_present():
    suites = list_suites()
    assert "all" in suites
    assert len(suites["all"]) == len(TASKS)
    # Expect the thematic suites to exist.
    for expected in ("pxr", "herg", "pains", "tox21", "admet", "cliffs", "cyp"):
        assert expected in suites, f"missing suite {expected}"


@pytest.mark.parametrize("task", TASKS, ids=[t.task_id for t in TASKS])
def test_task_invariants(task):
    rep = compute_features(task)
    # every SMILES parses
    for cf in rep.compounds:
        assert cf.valid, f"{task.task_id}/{cf.id}: {cf.error}"
    # gold liabilities are a subset of what the feature layer computes
    missing = set(task.gold.must_flag_liabilities) - rep.all_liabilities()
    assert not missing, f"{task.task_id}: gold liabilities not computed: {missing}"
    # gold cliffs are actually detected by SALI
    detected = rep.cliff_keys()
    for cp in task.gold.must_flag_cliffs:
        assert cp.key() in detected, f"{task.task_id}: cliff {cp.compound_a}/{cp.compound_b} not detected"
    # advanced compounds must be free of MEASURED disqualifying liabilities
    # (guards against false-positive liability flags, not just missing ones)
    for cid in task.gold.advance:
        bad = rep.liabilities_for(cid) & HARD_DISQUALIFYING
        assert not bad, f"{task.task_id}: advanced {cid} has measured disqualifying liability {bad}"
    # decision/selection consistency
    assert not (set(task.gold.advance) & set(task.gold.drop))


def test_load_suite_roundtrip():
    for name in list_suites():
        tasks = load_suite(name)
        assert all(t.task_id in list_tasks() for t in tasks)
