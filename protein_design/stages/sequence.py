"""Stage 2 - sequence design (ProteinMPNN).

Given a backbone, design ``seqs_per_backbone`` sequences that should fold into
it. One API call returns all sequences for that backbone.
"""

from __future__ import annotations

from ..clients.base import ProteinDesignBackend
from ..models import Backbone, DesignSpec, SequenceCandidate


def design_sequences(
    client: ProteinDesignBackend, backbone: Backbone, spec: DesignSpec
) -> list[SequenceCandidate]:
    pairs = client.proteinmpnn_design(
        backbone_pdb=backbone.pdb,
        num_sequences=spec.seqs_per_backbone,
        sampling_temp=spec.sampling_temp,
        seed=spec.seed,
    )
    candidates: list[SequenceCandidate] = []
    for j, (seq, score) in enumerate(pairs):
        candidates.append(
            SequenceCandidate(
                id=f"{backbone.id}_seq{j:03d}",
                backbone_id=backbone.id,
                sequence=seq,
                mpnn_score=score,
            )
        )
    return candidates
