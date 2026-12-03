"""Tests for structure/sequence I/O and RMSD."""

from __future__ import annotations

import numpy as np

from protein_design.io_utils import (
    kabsch_rmsd,
    parse_ca,
    parse_fasta,
    write_ca_pdb,
    write_fasta,
)


def test_write_then_parse_ca_roundtrips_sequence_and_coords():
    seq = "ACDEFGHIKL"
    coords = np.arange(30, dtype=float).reshape(10, 3)
    plddt = [50.0 + i for i in range(10)]
    pdb = write_ca_pdb(seq, coords, plddt)

    got_coords, got_b, got_seq = parse_ca(pdb)

    assert got_seq == seq
    assert np.allclose(got_coords, coords, atol=1e-3)
    assert np.allclose(got_b, plddt, atol=1e-2)


def test_write_ca_pdb_rejects_mismatched_coords():
    import pytest

    with pytest.raises(ValueError):
        write_ca_pdb("ACD", np.zeros((2, 3)))


def test_kabsch_rmsd_zero_for_identical():
    p = np.random.RandomState(0).randn(20, 3)
    assert kabsch_rmsd(p, p.copy()) < 1e-9


def test_kabsch_rmsd_invariant_to_rotation_and_translation():
    rng = np.random.RandomState(1)
    p = rng.randn(25, 3)
    # Random rotation via QR, plus a translation.
    q, _ = np.linalg.qr(rng.randn(3, 3))
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    moved = p @ q.T + np.array([10.0, -5.0, 3.0])
    assert kabsch_rmsd(p, moved) < 1e-6


def test_kabsch_rmsd_positive_for_noise():
    rng = np.random.RandomState(2)
    p = rng.randn(30, 3)
    q = p + 0.5 * rng.randn(30, 3)
    assert kabsch_rmsd(p, q) > 0.1


def test_fasta_roundtrip():
    records = [("seq1 desc", "ACDEFGHIKLMNPQRSTVWY" * 5), ("seq2", "MMMM")]
    text = write_fasta(records)
    assert parse_fasta(text) == records


def test_parse_ca_tolerates_whitespace_split_lines():
    line = "ATOM 1 CA ALA A 1 1.000 2.000 3.000 1.00 77.00 C"
    coords, b, seq = parse_ca(line + "\nEND\n")
    assert seq == "A"
    assert np.allclose(coords[0], [1.0, 2.0, 3.0])
    assert abs(b[0] - 77.0) < 1e-6
