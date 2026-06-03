from __future__ import annotations

from triagebench.features import compute_features, featurize_smiles
from triagebench.schema import Liability


def test_basic_descriptors_aspirin():
    f = featurize_smiles("CC(=O)Oc1ccccc1C(=O)O")
    assert f.valid
    assert 179 < f.mw < 181
    assert 0.5 < f.clogp < 2.0
    assert f.hbd == 1
    assert f.aromatic_rings == 1


def test_invalid_smiles_is_graceful():
    f = featurize_smiles("not a molecule")
    assert not f.valid
    assert f.error


def test_pains_and_reactive_alerts():
    rhodanine = featurize_smiles("O=C1CSC(=S)N1")
    assert rhodanine.pains_alerts
    assert Liability.PAINS in rhodanine.liabilities

    aldehyde = featurize_smiles("O=C/C=C/c1ccccc1")  # cinnamaldehyde
    assert aldehyde.reactive_groups
    assert Liability.REACTIVE_GROUP in aldehyde.liabilities

    catechol = featurize_smiles("Oc1ccccc1O")
    assert catechol.pains_alerts  # catechol PAINS


def test_cliff_detection(sample_task):
    rep = compute_features(sample_task)
    keys = rep.cliff_keys()
    assert frozenset({"C1", "C2"}) in keys  # methoxy vs hydroxy potency cliff


def test_assay_derived_liabilities(sample_task):
    rep = compute_features(sample_task)
    # C3 is a strong hERG blocker (2 uM)
    assert Liability.HERG_BLOCK in rep.liabilities_for("C3")
    # C1 has clean counter-screens -> no hERG block
    assert Liability.HERG_BLOCK not in rep.liabilities_for("C1")


def test_ligand_efficiency_present(sample_task):
    rep = compute_features(sample_task)
    c1 = rep.features_for("C1")
    assert c1.ligand_efficiency is not None
    assert c1.le_assay == "jak2_IC50"


def test_gold_liabilities_are_subset_of_computed(sample_task):
    """The objectivity invariant: gold never claims a liability the data lacks."""
    rep = compute_features(sample_task)
    assert set(sample_task.gold.must_flag_liabilities) <= rep.all_liabilities()
    for cp in sample_task.gold.must_flag_cliffs:
        assert cp.key() in rep.cliff_keys()
