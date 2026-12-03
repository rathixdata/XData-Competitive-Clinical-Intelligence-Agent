# protein_design — de novo monomer design via NVIDIA BioNeMo

An AI pipeline that designs novel single-chain proteins (unconditional monomers)
and ranks them by how likely they are to actually fold as intended.

It runs **offline out of the box** against a deterministic mock of the BioNeMo
API, so all the orchestration, scoring and I/O logic is developed and tested
without a GPU, an API key, or network access. Add an NVIDIA key to run live.

## The pipeline

```
1. generate   RFdiffusion   →  invent N backbones of a target length
2. sequence   ProteinMPNN    →  design M sequences per backbone
3. validate   ESMFold        →  refold each sequence; get plDDT + pTM
4. filter     self-consistency → scRMSD(design vs refold), gate + rank
```

**Self-consistency is the decisive metric.** A designed sequence is only trusted
if, when folded back, its structure matches the backbone it was designed for —
measured as **scRMSD** (CA-trace RMSD after optimal superposition). A design is
accepted only if it is confident *and* self-consistent:

| Gate | Default | Meaning |
|------|---------|---------|
| mean plDDT | ≥ 80 | per-residue fold confidence (0–100) |
| pTM | ≥ 0.70 | overall fold confidence (0–1) |
| scRMSD | ≤ 2.0 Å | design ↔ refold agreement (lower is better) |

## Quickstart

```bash
pip install -r protein_design/requirements.txt

# Mock mode (no key needed) — full run, writes a report + top designs:
python -m protein_design.cli --length 100 --num-backbones 4 --seqs 8 --out runs/demo

# Live mode against BioNeMo:
export NVCF_API_KEY=nvapi-...
python -m protein_design.cli --length 120 --num-backbones 8 --seqs 8 --live --out runs/live
```

Outputs in `--out`:
- `report.json` — full run: spec, thresholds, API usage, every design ranked.
- `top_designs.fasta` — the best sequences, headers carrying their metrics.
- `structures/*.pdb` — predicted structures of the top designs.

## As a library

```python
from protein_design import DesignSpec, run_pipeline
from protein_design.config import Config

result = run_pipeline(
    DesignSpec(name="binder0", length=100, num_backbones=4, seqs_per_backbone=8),
    config=Config.from_env(force_mock=True),
)
for d in result.passed:
    print(d.rank, d.sequence, d.fold.mean_plddt, d.scrmsd)
```

## Configuration

Keys and thresholds come from the environment (see `.env.example`). With no
`NVCF_API_KEY`/`NGC_API_KEY` set, the pipeline auto-selects mock mode.

## Layout

```
protein_design/
  models.py          # DesignSpec, Thresholds, Backbone, SequenceCandidate, FoldResult, Design
  config.py          # env-driven config; endpoint paths
  io_utils.py        # PDB (CA) + FASTA I/O, Kabsch RMSD
  clients/
    base.py          # ProteinDesignBackend protocol
    mock.py          # deterministic offline backend
    bionemo.py       # live NVIDIA BioNeMo NIM client (async-job aware)
  stages/            # generate / sequence / validate / filter
  pipeline.py        # orchestration (concurrent fan-out, per-item fault tolerance)
  cli.py             # end-to-end runner
  tests/             # 31 tests, all offline
```

## Running the tests

```bash
python -m pytest protein_design/tests -q
```

## Status & next steps

Working: the full four-stage pipeline, scoring, ranking, reporting, and the mock
backend — all tested offline. The live `BioNeMoClient` is implemented but its
request/response field names follow NVIDIA's published NIM specs and should be
confirmed against a real key on first use (they are the first thing to check on a
4xx). Natural extensions: binder design (conditioning RFdiffusion on a target
PDB + hotspots), AlphaFold2 as an alternative validator, and codon-optimised DNA
output for ordering.

## Scope & safety

This tool is for legitimate de novo design of benign proteins. It is not for
designing toxins/pathogens or for evading the sequence screening that gene
synthesis vendors perform. Validate any real design experimentally; in-silico
confidence is a filter, not proof.
