"""AI de novo protein design pipeline (unconditional monomer design via NVIDIA BioNeMo).

Pipeline stages:
    1. generate  -- RFdiffusion: invent a protein backbone of a target length.
    2. sequence  -- ProteinMPNN: design amino-acid sequences for that backbone.
    3. validate  -- ESMFold: refold each sequence and measure confidence.
    4. filter    -- self-consistency (scRMSD) + confidence gating and ranking.

The whole pipeline runs offline against a deterministic MockBioNeMoClient so the
orchestration, scoring and I/O logic can be developed and tested without a GPU,
an API key, or network access. Swap in the real BioNeMoClient to run live.
"""

from .models import (
    DesignSpec,
    Thresholds,
    Backbone,
    SequenceCandidate,
    FoldResult,
    Design,
    PipelineResult,
)
from .config import Config
from .pipeline import run_pipeline

__all__ = [
    "DesignSpec",
    "Thresholds",
    "Backbone",
    "SequenceCandidate",
    "FoldResult",
    "Design",
    "PipelineResult",
    "Config",
    "run_pipeline",
]

__version__ = "0.1.0"
