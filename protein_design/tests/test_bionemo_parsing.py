"""Offline tests for the live client's response parsing (no network)."""

from __future__ import annotations

import numpy as np

from protein_design.clients.bionemo import BioNeMoClient, _extract_score
from protein_design.io_utils import write_ca_pdb


def test_extract_score_prefers_global_score():
    header = "T=0.1, sample=1, score=1.234, global_score=0.987, seq_recovery=0.55"
    assert _extract_score(header) == 0.987


def test_extract_score_falls_back_to_score():
    assert _extract_score("sample=2, score=1.50") == 1.50


def test_parse_mpnn_skips_native_and_reads_samples():
    mfasta = (
        ">backbone, score=2.0\n"
        "GGGGGGGG\n"
        ">T=0.1, sample=1, global_score=1.1\n"
        "ACDEFGHI\n"
        ">T=0.1, sample=2, global_score=0.9\n"
        "KLMNPQRS\n"
    )
    pairs = BioNeMoClient._parse_mpnn({"mfasta": mfasta})
    assert [p[0] for p in pairs] == ["ACDEFGHI", "KLMNPQRS"]
    assert [p[1] for p in pairs] == [1.1, 0.9]


def test_parse_mpnn_sequences_list_form():
    data = {"sequences": [{"sequence": "AAAA", "score": 1.0}, {"sequence": "CCCC", "score": 0.5}]}
    pairs = BioNeMoClient._parse_mpnn(data)
    assert pairs == [("AAAA", 1.0), ("CCCC", 0.5)]


def test_esmfold_plddt_recovered_from_bfactor_and_normalised():
    # Build a BioNeMoClient without touching __init__ network/session setup.
    client = BioNeMoClient.__new__(BioNeMoClient)
    client.usage = {"esmfold": 0}

    seq = "ACDEFGHIKL"
    coords = np.zeros((10, 3))
    bfactors = [0.8] * 10  # 0-1 scale -> should normalise to 80
    pdb = write_ca_pdb(seq, coords, bfactors)

    captured = {}

    def fake_post(path, payload):
        captured["payload"] = payload
        return {"pdb": pdb, "ptm": 0.75}

    client._post = fake_post  # type: ignore[attr-defined]
    out_pdb, ptm, plddt = client.esmfold_predict(seq)

    assert captured["payload"] == {"sequence": seq}
    assert ptm == 0.75
    assert all(abs(p - 80.0) < 1e-6 for p in plddt)
    assert client.usage["esmfold"] == 1
