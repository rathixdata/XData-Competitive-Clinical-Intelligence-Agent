"""Backend protocol shared by the mock and live BioNeMo clients.

Each method maps to one hosted model. Keeping this as a Protocol means the
pipeline depends only on the interface, and tests can inject any stand-in.
``usage`` lets callers track how many billable calls a run made.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ProteinDesignBackend(Protocol):
    #: call counts per model, e.g. {"rfdiffusion": 4, "proteinmpnn": 4, "esmfold": 32}
    usage: dict[str, int]

    def rfdiffusion_generate(self, length: int, diffusion_steps: int, seed: int) -> str:
        """Generate one unconditional monomer backbone; returns a CA-trace PDB."""
        ...

    def proteinmpnn_design(
        self, backbone_pdb: str, num_sequences: int, sampling_temp: float, seed: int
    ) -> list[tuple[str, float]]:
        """Design sequences for a backbone; returns (sequence, mpnn_score) pairs."""
        ...

    def esmfold_predict(self, sequence: str) -> tuple[str, float, list[float]]:
        """Refold a sequence; returns (pdb, ptm, per_residue_plddt)."""
        ...
