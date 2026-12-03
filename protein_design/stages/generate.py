"""Stage 1 - backbone generation (RFdiffusion).

For unconditional monomer design we ask RFdiffusion for ``num_backbones``
independent backbones of the target length, each with its own seed so they are
distinct and the run is reproducible.
"""

from __future__ import annotations

from ..clients.base import ProteinDesignBackend
from ..models import Backbone, DesignSpec


def generate_backbones(client: ProteinDesignBackend, spec: DesignSpec) -> list[Backbone]:
    backbones: list[Backbone] = []
    for i in range(spec.num_backbones):
        seed = spec.seed + i
        pdb = client.rfdiffusion_generate(
            length=spec.length,
            diffusion_steps=spec.diffusion_steps,
            seed=seed,
        )
        backbones.append(Backbone(id=f"{spec.name}_bb{i:03d}", pdb=pdb, length=spec.length))
    return backbones
