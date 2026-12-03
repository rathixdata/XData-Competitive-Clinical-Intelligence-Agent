"""End-to-end pipeline tests against the mock backend."""

from __future__ import annotations

from protein_design.clients.mock import MockBioNeMoClient
from protein_design.config import Config
from protein_design.models import DesignSpec, Thresholds
from protein_design.pipeline import run_pipeline


def _mock_config():
    return Config(mock=True, max_concurrency=4, thresholds=Thresholds())


def test_pipeline_produces_expected_candidate_count():
    spec = DesignSpec(length=60, num_backbones=3, seqs_per_backbone=4, seed=1)
    result = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())
    assert len(result.designs) == 12
    assert result.usage == {"rfdiffusion": 3, "proteinmpnn": 3, "esmfold": 12}


def test_pipeline_ranks_and_flags_passes():
    spec = DesignSpec(length=80, num_backbones=4, seqs_per_backbone=6, seed=2)
    result = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())

    # Ranks are contiguous 1..N.
    assert [d.rank for d in result.designs] == list(range(1, len(result.designs) + 1))
    # Passing designs sort ahead of failing ones.
    passed_flags = [d.passed for d in result.designs]
    assert passed_flags == sorted(passed_flags, reverse=True)
    # The mock spread should yield at least one success and one failure.
    assert any(passed_flags) and not all(passed_flags)


def test_pipeline_is_deterministic():
    spec = DesignSpec(length=70, num_backbones=2, seqs_per_backbone=5, seed=42)
    r1 = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())
    r2 = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())
    seqs1 = [(d.rank, d.sequence) for d in r1.designs]
    seqs2 = [(d.rank, d.sequence) for d in r2.designs]
    assert seqs1 == seqs2


def test_designed_sequences_have_correct_length_and_alphabet():
    spec = DesignSpec(length=50, num_backbones=2, seqs_per_backbone=3, seed=5)
    result = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())
    for d in result.designs:
        assert len(d.sequence) == 50
        assert set(d.sequence) <= set("ACDEFGHIKLMNPQRSTVWY")


def test_good_designs_are_self_consistent():
    # Top-ranked mock designs should clear the scRMSD gate comfortably.
    spec = DesignSpec(length=90, num_backbones=5, seqs_per_backbone=8, seed=11)
    result = run_pipeline(spec, config=_mock_config(), client=MockBioNeMoClient())
    assert result.passed, "expected at least one passing design"
    assert result.passed[0].scrmsd <= result.thresholds.max_scrmsd
