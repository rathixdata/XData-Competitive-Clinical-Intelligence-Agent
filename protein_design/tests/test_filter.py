"""Tests for scoring, gating and ranking."""

from __future__ import annotations

import numpy as np

from protein_design.io_utils import write_ca_pdb
from protein_design.models import Backbone, FoldResult, SequenceCandidate, Thresholds
from protein_design.stages.filter import compute_scrmsd, rank_designs, score_design


def _backbone(n=30, seed=0):
    coords = np.random.RandomState(seed).randn(n, 3) * 5
    return Backbone(id="bb", pdb=write_ca_pdb("G" * n, coords), length=n), coords


def _fold_from_coords(seq, coords, plddt, ptm):
    pl = [plddt] * len(seq)
    return FoldResult(pdb=write_ca_pdb(seq, coords, pl), mean_plddt=plddt, ptm=ptm,
                      per_residue_plddt=pl)


def test_scrmsd_small_when_fold_matches_backbone():
    bb, coords = _backbone()
    fold = _fold_from_coords("A" * 30, coords.copy(), 90, 0.9)
    assert compute_scrmsd(bb, fold) < 1e-6


def test_scrmsd_large_when_fold_differs():
    bb, coords = _backbone()
    noisy = coords + np.random.RandomState(3).randn(*coords.shape) * 3
    fold = _fold_from_coords("A" * 30, noisy, 90, 0.9)
    assert compute_scrmsd(bb, fold) > 1.0


def test_good_design_passes_all_gates():
    bb, coords = _backbone()
    cand = SequenceCandidate(id="c1", backbone_id="bb", sequence="A" * 30, mpnn_score=0.8)
    fold = _fold_from_coords("A" * 30, coords.copy(), 92.0, 0.88)
    d = score_design(bb, cand, fold, Thresholds())
    assert d.passed is True
    assert d.scrmsd < 1e-6


def test_low_plddt_fails_gate():
    bb, coords = _backbone()
    cand = SequenceCandidate(id="c1", backbone_id="bb", sequence="A" * 30, mpnn_score=0.8)
    fold = _fold_from_coords("A" * 30, coords.copy(), 60.0, 0.88)  # plDDT below 80
    d = score_design(bb, cand, fold, Thresholds())
    assert d.passed is False


def test_high_scrmsd_fails_gate():
    bb, coords = _backbone()
    noisy = coords + np.random.RandomState(7).randn(*coords.shape) * 4
    cand = SequenceCandidate(id="c1", backbone_id="bb", sequence="A" * 30, mpnn_score=0.8)
    fold = _fold_from_coords("A" * 30, noisy, 95.0, 0.95)  # confident but not self-consistent
    d = score_design(bb, cand, fold, Thresholds())
    assert d.passed is False


def test_ranking_puts_passing_designs_first_and_assigns_ranks():
    bb, coords = _backbone()
    good_cand = SequenceCandidate(id="good", backbone_id="bb", sequence="A" * 30, mpnn_score=0.5)
    bad_cand = SequenceCandidate(id="bad", backbone_id="bb", sequence="C" * 30, mpnn_score=1.9)
    good = score_design(bb, good_cand, _fold_from_coords("A" * 30, coords.copy(), 95, 0.95), Thresholds())
    noisy = coords + np.random.RandomState(9).randn(*coords.shape) * 5
    bad = score_design(bb, bad_cand, _fold_from_coords("C" * 30, noisy, 50, 0.4), Thresholds())

    ranked = rank_designs([bad, good])
    assert ranked[0].candidate.id == "good"
    assert ranked[0].rank == 1
    assert ranked[1].rank == 2
