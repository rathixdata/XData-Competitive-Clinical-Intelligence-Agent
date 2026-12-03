"""Stage 4 - self-consistency scoring, gating and ranking.

The decisive de novo metric is self-consistency: refold the designed sequence
and measure how far it drifts from the backbone it was designed for (scRMSD,
over the CA trace, after optimal superposition). A design is accepted only if it
is both confident (plDDT, pTM) and self-consistent (low scRMSD).
"""

from __future__ import annotations

from ..io_utils import kabsch_rmsd, parse_ca
from ..models import Backbone, Design, FoldResult, SequenceCandidate, Thresholds


def compute_scrmsd(backbone: Backbone, fold: FoldResult) -> float:
    """CA-trace RMSD between the designed backbone and the refolded structure."""
    bb_coords, _, _ = parse_ca(backbone.pdb)
    fold_coords, _, _ = parse_ca(fold.pdb)
    n = min(len(bb_coords), len(fold_coords))
    if n == 0:
        raise ValueError("no CA atoms to compare for scRMSD")
    return kabsch_rmsd(bb_coords[:n], fold_coords[:n])


def _composite(fold: FoldResult, scrmsd: float, thresholds: Thresholds) -> float:
    """A single rank key in [0, 1]-ish; higher is better.

    Blends normalised confidence (plDDT, pTM) with an scRMSD term that saturates
    to 0 as drift approaches the threshold. Weighting favours self-consistency,
    which is the strongest in-silico predictor of a real design.
    """
    plddt_term = fold.mean_plddt / 100.0
    ptm_term = fold.ptm
    rmsd_term = max(0.0, 1.0 - scrmsd / max(thresholds.max_scrmsd, 1e-6))
    return 0.35 * plddt_term + 0.25 * ptm_term + 0.40 * rmsd_term


def score_design(
    backbone: Backbone,
    candidate: SequenceCandidate,
    fold: FoldResult,
    thresholds: Thresholds,
) -> Design:
    scrmsd = compute_scrmsd(backbone, fold)
    passed = (
        fold.mean_plddt >= thresholds.min_plddt
        and fold.ptm >= thresholds.min_ptm
        and scrmsd <= thresholds.max_scrmsd
    )
    composite = _composite(fold, scrmsd, thresholds)
    return Design(
        candidate=candidate,
        fold=fold,
        scrmsd=scrmsd,
        passed=passed,
        composite_score=composite,
    )


def rank_designs(designs: list[Design]) -> list[Design]:
    """Sort best-first (passing designs above failing ones, then by score)."""
    ordered = sorted(
        designs,
        key=lambda d: (d.passed, d.composite_score),
        reverse=True,
    )
    for i, d in enumerate(ordered, start=1):
        d.rank = i
    return ordered
