"""Core data structures shared across the pipeline.

These are plain dataclasses so they serialise cleanly to JSON for reports and
are trivial to construct in tests. Structures (backbones, folds) are carried as
PDB strings exactly as the BioNeMo endpoints return them, so the mock and live
code paths are identical.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional


@dataclass
class Thresholds:
    """Accept/reject gates for a design.

    A design must clear all three to be considered a success. Defaults follow
    common de novo monomer practice.
    """

    min_plddt: float = 80.0      # mean per-residue confidence (0-100)
    min_ptm: float = 0.70        # predicted TM-score, overall fold confidence (0-1)
    max_scrmsd: float = 2.0      # self-consistency RMSD in angstroms (lower is better)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DesignSpec:
    """What to design: an unconditional monomer of a given length.

    ``num_backbones`` shapes 1 -> N distinct backbones; each backbone is then
    sequence-designed ``seqs_per_backbone`` times, so the candidate count is
    ``num_backbones * seqs_per_backbone``.
    """

    name: str = "design"
    length: int = 100                 # residues in the monomer
    num_backbones: int = 4
    seqs_per_backbone: int = 8
    diffusion_steps: int = 15         # RFdiffusion denoising steps
    sampling_temp: float = 0.1        # ProteinMPNN sampling temperature
    seed: int = 0

    def __post_init__(self) -> None:
        if self.length < 10:
            raise ValueError("length must be >= 10 residues")
        if self.length > 1000:
            raise ValueError("length must be <= 1000 residues")
        if self.num_backbones < 1:
            raise ValueError("num_backbones must be >= 1")
        if self.seqs_per_backbone < 1:
            raise ValueError("seqs_per_backbone must be >= 1")
        if not (0.0 < self.sampling_temp <= 1.0):
            raise ValueError("sampling_temp must be in (0, 1]")

    @property
    def total_candidates(self) -> int:
        return self.num_backbones * self.seqs_per_backbone

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["total_candidates"] = self.total_candidates
        return d


@dataclass
class Backbone:
    """A generated 3D backbone (RFdiffusion output)."""

    id: str
    pdb: str                 # CA-trace PDB as returned by RFdiffusion
    length: int

    def to_dict(self) -> dict[str, Any]:
        # PDB text is bulky; summarise rather than dump it into reports.
        return {"id": self.id, "length": self.length, "pdb_bytes": len(self.pdb)}


@dataclass
class SequenceCandidate:
    """A sequence designed for a backbone (ProteinMPNN output)."""

    id: str
    backbone_id: str
    sequence: str
    mpnn_score: float        # mean negative log-likelihood; lower is better

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "backbone_id": self.backbone_id,
            "sequence": self.sequence,
            "length": len(self.sequence),
            "mpnn_score": round(self.mpnn_score, 4),
        }


@dataclass
class FoldResult:
    """Refolded structure + confidence (ESMFold output)."""

    pdb: str
    mean_plddt: float
    ptm: float
    per_residue_plddt: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mean_plddt": round(self.mean_plddt, 2),
            "ptm": round(self.ptm, 4),
            "pdb_bytes": len(self.pdb),
            "n_residues": len(self.per_residue_plddt),
        }


@dataclass
class Design:
    """A fully evaluated design: candidate + fold + self-consistency verdict."""

    candidate: SequenceCandidate
    fold: FoldResult
    scrmsd: float
    passed: bool
    composite_score: float
    rank: Optional[int] = None

    @property
    def sequence(self) -> str:
        return self.candidate.sequence

    def to_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "id": self.candidate.id,
            "backbone_id": self.candidate.backbone_id,
            "sequence": self.candidate.sequence,
            "length": len(self.candidate.sequence),
            "mean_plddt": round(self.fold.mean_plddt, 2),
            "ptm": round(self.fold.ptm, 4),
            "scrmsd": round(self.scrmsd, 3),
            "mpnn_score": round(self.candidate.mpnn_score, 4),
            "composite_score": round(self.composite_score, 4),
            "passed": self.passed,
        }


@dataclass
class PipelineResult:
    """Everything a run produced, ranked best-first."""

    spec: DesignSpec
    thresholds: Thresholds
    designs: list[Design]
    usage: dict[str, int]
    live: bool

    @property
    def passed(self) -> list[Design]:
        return [d for d in self.designs if d.passed]

    def top(self, n: int) -> list[Design]:
        return self.designs[:n]

    def to_dict(self) -> dict[str, Any]:
        return {
            "spec": self.spec.to_dict(),
            "thresholds": self.thresholds.to_dict(),
            "live": self.live,
            "usage": self.usage,
            "n_designs": len(self.designs),
            "n_passed": len(self.passed),
            "designs": [d.to_dict() for d in self.designs],
        }
