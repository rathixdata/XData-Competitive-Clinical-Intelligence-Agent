"""Stage 3 - structural validation (ESMFold).

Refold each designed sequence and capture confidence (mean plDDT, pTM) plus the
predicted structure, which stage 4 compares against the designed backbone.
"""

from __future__ import annotations

from ..clients.base import ProteinDesignBackend
from ..models import FoldResult, SequenceCandidate


def validate_sequence(
    client: ProteinDesignBackend, candidate: SequenceCandidate
) -> FoldResult:
    pdb, ptm, per_residue = client.esmfold_predict(candidate.sequence)
    mean_plddt = sum(per_residue) / len(per_residue) if per_residue else 0.0
    return FoldResult(
        pdb=pdb,
        mean_plddt=mean_plddt,
        ptm=ptm,
        per_residue_plddt=per_residue,
    )
