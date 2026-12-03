"""BioNeMo client implementations and a factory.

``build_client(config)`` returns a MockBioNeMoClient when ``config.mock`` is set
(no API key / offline development), or a live BioNeMoClient otherwise. Both
satisfy the same ``ProteinDesignBackend`` protocol, so the pipeline code is
identical in either mode.
"""

from __future__ import annotations

from ..config import Config
from .base import ProteinDesignBackend
from .mock import MockBioNeMoClient


def build_client(config: Config) -> ProteinDesignBackend:
    if config.mock:
        return MockBioNeMoClient()
    # Imported lazily so offline/mock use never requires `requests`.
    from .bionemo import BioNeMoClient

    return BioNeMoClient(config)


__all__ = ["ProteinDesignBackend", "MockBioNeMoClient", "build_client"]
