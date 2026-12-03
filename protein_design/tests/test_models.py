"""Tests for data-model validation and helpers."""

from __future__ import annotations

import pytest

from protein_design.models import DesignSpec, Thresholds


def test_total_candidates():
    spec = DesignSpec(length=80, num_backbones=3, seqs_per_backbone=5)
    assert spec.total_candidates == 15


@pytest.mark.parametrize(
    "kwargs",
    [
        {"length": 5},
        {"length": 5000},
        {"num_backbones": 0},
        {"seqs_per_backbone": 0},
        {"sampling_temp": 0.0},
        {"sampling_temp": 1.5},
    ],
)
def test_design_spec_rejects_bad_values(kwargs):
    with pytest.raises(ValueError):
        DesignSpec(**kwargs)


def test_thresholds_defaults_serialise():
    t = Thresholds()
    d = t.to_dict()
    assert d == {"min_plddt": 80.0, "min_ptm": 0.70, "max_scrmsd": 2.0}
