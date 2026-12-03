"""Command-line entry point.

    python -m protein_design.cli --length 100 --num-backbones 4 --seqs 8 --out runs/demo

Runs in mock mode unless --live is given and NVCF_API_KEY is set. Writes a JSON
report, a FASTA of the top designs, and their predicted-structure PDBs.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .config import Config
from .io_utils import write_fasta
from .models import DesignSpec
from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="protein_design",
        description="De novo unconditional monomer design via NVIDIA BioNeMo.",
    )
    p.add_argument("--name", default="design", help="run/design name prefix")
    p.add_argument("--length", type=int, default=100, help="monomer length (residues)")
    p.add_argument("--num-backbones", type=int, default=4, help="RFdiffusion backbones")
    p.add_argument("--seqs", type=int, default=8, dest="seqs_per_backbone",
                   help="ProteinMPNN sequences per backbone")
    p.add_argument("--diffusion-steps", type=int, default=15)
    p.add_argument("--temp", type=float, default=0.1, dest="sampling_temp",
                   help="ProteinMPNN sampling temperature (0,1]")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--top", type=int, default=5, help="how many top designs to write out")
    p.add_argument("--out", type=Path, default=Path("runs/latest"), help="output directory")

    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="use the real BioNeMo API")
    mode.add_argument("--mock", action="store_true", help="force mock mode (default)")

    p.add_argument("-v", "--verbose", action="store_true")
    return p


def _write_outputs(result, out_dir: Path, top: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "report.json").write_text(json.dumps(result.to_dict(), indent=2))

    top_designs = result.top(top)
    fasta_records = [
        (
            f"{d.candidate.id} rank={d.rank} plddt={d.fold.mean_plddt:.1f} "
            f"ptm={d.fold.ptm:.3f} scrmsd={d.scrmsd:.2f} pass={d.passed}",
            d.sequence,
        )
        for d in top_designs
    ]
    (out_dir / "top_designs.fasta").write_text(write_fasta(fasta_records))

    struct_dir = out_dir / "structures"
    struct_dir.mkdir(exist_ok=True)
    for d in top_designs:
        (struct_dir / f"{d.candidate.id}.pdb").write_text(d.fold.pdb)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    spec = DesignSpec(
        name=args.name,
        length=args.length,
        num_backbones=args.num_backbones,
        seqs_per_backbone=args.seqs_per_backbone,
        diffusion_steps=args.diffusion_steps,
        sampling_temp=args.sampling_temp,
        seed=args.seed,
    )

    force_mock = False if args.live else (True if args.mock else None)
    try:
        config = Config.from_env(force_mock=force_mock)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print("hint: set NVCF_API_KEY, or run without --live for mock mode.", file=sys.stderr)
        return 2

    result = run_pipeline(spec, config=config)
    _write_outputs(result, args.out, args.top)

    # Human-readable summary.
    print(f"\nMode: {'LIVE (BioNeMo)' if result.live else 'MOCK'}")
    print(f"API calls: {result.usage}")
    print(f"Designs: {len(result.designs)}  passed gates: {len(result.passed)}")
    print(f"Gates: plDDT>={result.thresholds.min_plddt}, "
          f"pTM>={result.thresholds.min_ptm}, scRMSD<={result.thresholds.max_scrmsd}A\n")
    print(f"{'rank':>4}  {'id':<22} {'plDDT':>6} {'pTM':>5} {'scRMSD':>6}  pass")
    for d in result.top(args.top):
        print(f"{d.rank:>4}  {d.candidate.id:<22} {d.fold.mean_plddt:>6.1f} "
              f"{d.fold.ptm:>5.2f} {d.scrmsd:>6.2f}  {'YES' if d.passed else 'no'}")
    print(f"\nWrote report + top {args.top} designs to: {args.out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
