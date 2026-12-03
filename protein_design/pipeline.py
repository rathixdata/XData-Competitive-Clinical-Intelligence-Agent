"""End-to-end orchestration of the four stages.

    generate (N backbones)
      -> sequence (M seqs each)      [parallel over backbones]
      -> validate (fold every seq)   [parallel over candidates]
      -> filter (scRMSD + gate + rank)

Validation is the expensive, slow, fan-out step, so it runs on a thread pool
(the calls are I/O-bound HTTP). Failures in a single fold are logged and that
candidate is dropped rather than sinking the whole run.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from .clients import build_client
from .clients.base import ProteinDesignBackend
from .config import Config
from .models import Backbone, Design, DesignSpec, PipelineResult, SequenceCandidate, Thresholds
from .stages.filter import rank_designs, score_design
from .stages.generate import generate_backbones
from .stages.sequence import design_sequences
from .stages.validate import validate_sequence

logger = logging.getLogger("protein_design")


def run_pipeline(
    spec: DesignSpec,
    *,
    config: Config | None = None,
    client: ProteinDesignBackend | None = None,
) -> PipelineResult:
    """Run the full design pipeline for ``spec``.

    Pass an explicit ``client`` (e.g. a mock) for tests; otherwise one is built
    from ``config`` (or ``Config.from_env()``).
    """
    config = config or Config.from_env()
    client = client or build_client(config)
    thresholds = config.thresholds
    max_workers = max(1, config.max_concurrency)

    logger.info(
        "Designing %r: length=%d, %d backbones x %d seqs = %d candidates (mode=%s)",
        spec.name, spec.length, spec.num_backbones, spec.seqs_per_backbone,
        spec.total_candidates, "mock" if config.mock else "live",
    )

    # Stage 1: backbones.
    backbones = generate_backbones(client, spec)
    backbone_by_id: dict[str, Backbone] = {b.id: b for b in backbones}

    # Stage 2: sequences, fanned out over backbones.
    candidates: list[SequenceCandidate] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(design_sequences, client, bb, spec): bb for bb in backbones}
        for fut in as_completed(futures):
            bb = futures[fut]
            try:
                candidates.extend(fut.result())
            except Exception:  # noqa: BLE001 - log and continue per backbone
                logger.exception("Sequence design failed for backbone %s", bb.id)
    logger.info("Designed %d sequence candidates", len(candidates))

    # Stage 3 + 4: fold each candidate, then score against its backbone.
    designs: list[Design] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(validate_sequence, client, c): c for c in candidates}
        for fut in as_completed(futures):
            cand = futures[fut]
            try:
                fold = fut.result()
            except Exception:  # noqa: BLE001 - log and drop this candidate
                logger.exception("Validation failed for candidate %s", cand.id)
                continue
            backbone = backbone_by_id[cand.backbone_id]
            designs.append(score_design(backbone, cand, fold, thresholds))

    ranked = rank_designs(designs)
    n_pass = sum(1 for d in ranked if d.passed)
    logger.info("Scored %d designs; %d passed all gates", len(ranked), n_pass)

    return PipelineResult(
        spec=spec,
        thresholds=thresholds,
        designs=ranked,
        usage=dict(client.usage),
        live=not config.mock,
    )
