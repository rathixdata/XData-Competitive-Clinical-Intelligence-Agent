"""Live NVIDIA BioNeMo NIM client.

Wraps three hosted endpoints (RFdiffusion, ProteinMPNN, ESMFold) behind the
``ProteinDesignBackend`` protocol. NIM calls can return 202 + a polling URL for
long jobs, so each request handles both the immediate-200 and async-202 cases.

This path is only exercised with a real ``NVCF_API_KEY``; offline/tests use the
mock. The exact request/response field names follow NVIDIA's published NIM specs
and are the first thing to re-check if a call 4xxs — hence the focused parsing
helpers and clear errors.
"""

from __future__ import annotations

import time

import numpy as np
import requests

from ..config import (
    Config,
    ESMFOLD_PATH,
    PROTEINMPNN_PATH,
    RFDIFFUSION_PATH,
)
from ..io_utils import parse_ca, parse_fasta

# Minimal single-residue glycine PDB. RFdiffusion's NIM wants an input_pdb even
# for unconditional generation; the `contigs` field drives the actual length.
_SEED_PDB = (
    "ATOM      1  CA  GLY A   1       0.000   0.000   0.000  1.00  0.00           C\n"
    "TER\nEND\n"
)


class BioNeMoError(RuntimeError):
    pass


class BioNeMoClient:
    def __init__(self, config: Config) -> None:
        if not config.api_key:
            raise BioNeMoError("BioNeMoClient requires an API key (set NVCF_API_KEY).")
        self.config = config
        self.usage: dict[str, int] = {"rfdiffusion": 0, "proteinmpnn": 0, "esmfold": 0}
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {config.api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    # -- transport --------------------------------------------------------
    def _post(self, path: str, payload: dict) -> dict:
        """POST a NIM request, transparently polling a 202 async job to completion."""
        url = self.config.base_url.rstrip("/") + path
        resp = self._session.post(url, json=payload, timeout=self.config.timeout)

        # Async pattern: 202 + status URL in a header.
        deadline = time.monotonic() + self.config.timeout
        while resp.status_code == 202:
            status_url = resp.headers.get("nvcf-status-url") or resp.headers.get("location")
            req_id = resp.headers.get("nvcf-reqid")
            if not status_url and req_id:
                status_url = f"{self.config.base_url.rstrip('/')}/status/{req_id}"
            if not status_url:
                raise BioNeMoError("Got HTTP 202 but no status/polling URL to follow.")
            if time.monotonic() > deadline:
                raise BioNeMoError(f"Timed out polling async job at {status_url}.")
            time.sleep(self.config.poll_interval)
            resp = self._session.get(status_url, timeout=self.config.timeout)

        if resp.status_code != 200:
            raise BioNeMoError(
                f"{path} failed: HTTP {resp.status_code}: {resp.text[:500]}"
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise BioNeMoError(f"{path}: response was not JSON: {resp.text[:200]}") from exc

    # -- RFdiffusion ------------------------------------------------------
    def rfdiffusion_generate(self, length: int, diffusion_steps: int, seed: int) -> str:
        self.usage["rfdiffusion"] += 1
        payload = {
            "input_pdb": _SEED_PDB,
            "contigs": str(length),   # unconditional monomer of this length
            "diffusion_steps": diffusion_steps,
        }
        data = self._post(RFDIFFUSION_PATH, payload)
        pdb = data.get("output_pdb") or data.get("pdb")
        if not pdb:
            raise BioNeMoError(f"RFdiffusion: no output_pdb in response keys={list(data)}")
        return pdb

    # -- ProteinMPNN ------------------------------------------------------
    def proteinmpnn_design(
        self, backbone_pdb: str, num_sequences: int, sampling_temp: float, seed: int
    ) -> list[tuple[str, float]]:
        self.usage["proteinmpnn"] += 1
        payload = {
            "input_pdb": backbone_pdb,
            "ca_only": True,                      # RFdiffusion emits a CA trace
            "num_seq_per_target": num_sequences,
            "sampling_temp": [sampling_temp],
        }
        data = self._post(PROTEINMPNN_PATH, payload)
        return self._parse_mpnn(data)

    @staticmethod
    def _parse_mpnn(data: dict) -> list[tuple[str, float]]:
        """Pull (sequence, score) pairs from a ProteinMPNN response.

        NIM returns an FASTA ('mfasta') whose headers carry 'score=' / 'global_score='.
        The first record is the input backbone itself and is skipped.
        """
        mfasta = data.get("mfasta") or data.get("fasta")
        results: list[tuple[str, float]] = []
        if mfasta:
            records = parse_fasta(mfasta)
            for i, (header, seq) in enumerate(records):
                if i == 0 and "sample" not in header.lower():
                    continue  # input/native backbone entry
                score = _extract_score(header)
                results.append((seq.replace("/", "").strip(), score))
        elif "sequences" in data:
            for item in data["sequences"]:
                results.append((item["sequence"], float(item.get("score", 0.0))))
        if not results:
            raise BioNeMoError(f"ProteinMPNN: no sequences parsed from keys={list(data)}")
        return results

    # -- ESMFold ----------------------------------------------------------
    def esmfold_predict(self, sequence: str) -> tuple[str, float, list[float]]:
        self.usage["esmfold"] += 1
        data = self._post(ESMFOLD_PATH, {"sequence": sequence})
        pdbs = data.get("pdbs") or ([data["pdb"]] if data.get("pdb") else None)
        if not pdbs:
            raise BioNeMoError(f"ESMFold: no pdb in response keys={list(data)}")
        pdb = pdbs[0]

        ptm = float(data.get("ptm", 0.0))
        plddt = data.get("plddt") or data.get("per_residue_plddt")
        if plddt is None:
            # ESMFold writes plDDT into the B-factor column; recover it there.
            _, bfactors, _ = parse_ca(pdb)
            plddt = bfactors
        plddt = [float(x) for x in plddt]
        # Some NIMs report plDDT in 0-1; normalise to 0-100.
        if plddt and max(plddt) <= 1.0:
            plddt = [x * 100.0 for x in plddt]
        return pdb, ptm, plddt


def _extract_score(header: str) -> float:
    """Parse 'global_score=' (preferred) or 'score=' from an MPNN FASTA header."""
    for key in ("global_score=", "score="):
        if key in header:
            frag = header.split(key, 1)[1]
            token = frag.split(",")[0].split()[0].strip()
            try:
                return float(token)
            except ValueError:
                continue
    return float("nan")
