"""Deterministic in-memory stand-in for BioNeMo.

It fabricates plausible, self-consistent outputs so the full pipeline — fan-out,
scoring, ranking, I/O — runs and is testable without a GPU, key, or network.

Design goals:
  * Deterministic given the same inputs/seed (reproducible tests).
  * Realistic *shape*: backbones are smooth 3D walks; folds re-trace the backbone
    with noise inversely tied to a hidden "quality", so plDDT/pTM are high and
    scRMSD is low exactly when the design is good -> a real pass/fail spread.

The numbers are NOT biophysically meaningful; only their structure is.
"""

from __future__ import annotations

import numpy as np

from ..io_utils import AMINO_ACIDS, parse_ca, write_ca_pdb


def _rng(*parts) -> np.random.RandomState:
    """A stable RandomState seeded by the given parts (order matters).

    FNV-1a hash in pure Python ints, masked to 32 bits (no numpy overflow).
    """
    h = 2166136261
    for p in parts:
        for ch in str(p):
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return np.random.RandomState(h)


def _synth_backbone(length: int, rng: np.random.RandomState) -> np.ndarray:
    """A self-avoiding-ish random walk at ~3.8 Angstrom CA-CA spacing."""
    coords = np.zeros((length, 3), dtype=float)
    direction = rng.randn(3)
    direction /= np.linalg.norm(direction)
    for i in range(1, length):
        direction = direction + 0.5 * rng.randn(3)
        direction /= np.linalg.norm(direction)
        coords[i] = coords[i - 1] + 3.8 * direction
    return coords


class MockBioNeMoClient:
    """Implements ProteinDesignBackend with fabricated, deterministic data."""

    def __init__(self) -> None:
        self.usage: dict[str, int] = {"rfdiffusion": 0, "proteinmpnn": 0, "esmfold": 0}
        # Remembers, per sequence, the quality latent and the backbone it was
        # designed on, so esmfold stays consistent with proteinmpnn: a good
        # sequence refolds close to its intended backbone (low scRMSD).
        self._quality: dict[str, float] = {}
        self._backbone: dict[str, np.ndarray] = {}

    # -- RFdiffusion ------------------------------------------------------
    def rfdiffusion_generate(self, length: int, diffusion_steps: int, seed: int) -> str:
        self.usage["rfdiffusion"] += 1
        rng = _rng("bb", length, diffusion_steps, seed)
        coords = _synth_backbone(length, rng)
        # Backbone PDB carries poly-glycine placeholder residues (no sequence yet).
        return write_ca_pdb("G" * length, coords)

    # -- ProteinMPNN ------------------------------------------------------
    def proteinmpnn_design(
        self, backbone_pdb: str, num_sequences: int, sampling_temp: float, seed: int
    ) -> list[tuple[str, float]]:
        self.usage["proteinmpnn"] += 1
        bb_coords, _, placeholder = parse_ca(backbone_pdb)
        length = len(placeholder)
        # Seed on the whole backbone (stable FNV, deterministic across processes):
        # the first atoms are identical across backbones (all start at the
        # origin), so a prefix would collide and produce identical sequences.
        rng = _rng("mpnn", backbone_pdb, num_sequences, sampling_temp, seed)

        results: list[tuple[str, float]] = []
        for k in range(num_sequences):
            seq = "".join(rng.choice(list(AMINO_ACIDS), size=length))
            # Hidden quality in [0,1]; higher temp -> more spread / lower mean.
            quality = float(np.clip(rng.beta(2.5, 1.6) - 0.4 * (sampling_temp - 0.1), 0, 1))
            # ProteinMPNN score ~ mean negative log-likelihood (lower is better).
            mpnn_score = float(np.clip(1.4 - 0.8 * quality + 0.05 * rng.randn(), 0.3, 2.5))
            self._quality[seq] = quality
            self._backbone[seq] = bb_coords
            results.append((seq, mpnn_score))
        return results

    # -- ESMFold ----------------------------------------------------------
    def esmfold_predict(self, sequence: str) -> tuple[str, float, list[float]]:
        self.usage["esmfold"] += 1
        length = len(sequence)
        quality = self._quality.get(sequence)
        rng = _rng("esm", sequence)
        if quality is None:
            quality = float(np.clip(rng.beta(2.5, 1.6), 0, 1))

        # Perturb the backbone this sequence was designed on by noise that shrinks
        # as quality rises -> low scRMSD for good designs. Fall back to a fresh
        # synthetic backbone when esmfold is called on an unseen sequence.
        base = self._backbone.get(sequence)
        if base is None or base.shape[0] != length:
            base = _synth_backbone(length, _rng("bb-from-seq", sequence))
        noise_scale = 0.3 + 3.5 * (1.0 - quality)
        folded = base + noise_scale * rng.randn(length, 3)

        per_residue = np.clip(55 + 42 * quality + 4 * rng.randn(length), 0, 100)
        ptm = float(np.clip(0.45 + 0.52 * quality + 0.03 * rng.randn(), 0, 1))
        plddt_list = [float(x) for x in per_residue]
        pdb = write_ca_pdb(sequence, folded, plddt_list)
        return pdb, ptm, plddt_list
