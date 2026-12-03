"""Runtime configuration, loaded from environment variables.

Secrets never live in code. The NVIDIA API key is read from the environment
(``NVCF_API_KEY``, with ``NGC_API_KEY`` accepted as a fallback). If no key is
present the pipeline defaults to mock mode so it always runs.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .models import Thresholds

# NVIDIA BioNeMo NIM hosted endpoints (health.api.nvidia.com).
# These are the documented public NIM paths; adjust if NVIDIA versions them.
DEFAULT_BASE_URL = "https://health.api.nvidia.com/v1"
RFDIFFUSION_PATH = "/biology/ipd/rfdiffusion/generate"
PROTEINMPNN_PATH = "/biology/ipd/proteinmpnn/predict"
ESMFOLD_PATH = "/biology/nvidia/esmfold"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    """Pipeline configuration."""

    api_key: str | None = None
    base_url: str = DEFAULT_BASE_URL
    mock: bool = True
    timeout: float = 300.0          # per-request timeout (seconds); folds can be slow
    poll_interval: float = 5.0      # async-job poll cadence (seconds)
    max_concurrency: int = 4        # parallel validate/sequence calls
    thresholds: Thresholds = field(default_factory=Thresholds)

    @classmethod
    def from_env(cls, *, force_mock: bool | None = None) -> "Config":
        """Build a Config from environment variables.

        force_mock overrides auto-detection: True pins mock mode, False requires
        a live key (raising if absent). When None, mock is used iff no key is set.
        """

        api_key = os.environ.get("NVCF_API_KEY") or os.environ.get("NGC_API_KEY")

        if force_mock is True:
            mock = True
        elif force_mock is False:
            if not api_key:
                raise RuntimeError(
                    "Live mode requested but no NVCF_API_KEY/NGC_API_KEY is set."
                )
            mock = False
        else:
            mock = not bool(api_key)

        thresholds = Thresholds(
            min_plddt=float(os.environ.get("PD_MIN_PLDDT", Thresholds.min_plddt)),
            min_ptm=float(os.environ.get("PD_MIN_PTM", Thresholds.min_ptm)),
            max_scrmsd=float(os.environ.get("PD_MAX_SCRMSD", Thresholds.max_scrmsd)),
        )

        return cls(
            api_key=api_key,
            base_url=os.environ.get("NVCF_BASE_URL", DEFAULT_BASE_URL),
            mock=mock,
            timeout=float(os.environ.get("PD_TIMEOUT", 300.0)),
            poll_interval=float(os.environ.get("PD_POLL_INTERVAL", 5.0)),
            max_concurrency=int(os.environ.get("PD_MAX_CONCURRENCY", 4)),
            thresholds=thresholds,
        )
