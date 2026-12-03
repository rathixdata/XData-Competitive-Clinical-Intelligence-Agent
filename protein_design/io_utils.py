"""Structure and sequence I/O: PDB (CA trace), FASTA, and RMSD via Kabsch.

Kept dependency-light (stdlib + numpy) so the pipeline runs without Biopython.
We only ever need the CA trace, which is all RFdiffusion/ESMFold confidence work
requires for self-consistency checking.
"""

from __future__ import annotations

import numpy as np

# Standard 20 amino acids.
THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLN": "Q", "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}
ONE_TO_THREE = {v: k for k, v in THREE_TO_ONE.items()}
AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"


def ca_pdb_line(serial: int, resname: str, resseq: int, xyz, bfactor: float, chain: str = "A") -> str:
    """Format a single CA ATOM record in fixed-width PDB columns (1-indexed spec)."""
    x, y, z = xyz
    return (
        "ATOM  "               # cols 1-6
        f"{serial:>5}"          # 7-11  serial
        " "                     # 12
        " CA "                  # 13-16 atom name
        " "                     # 17    altLoc
        f"{resname:>3}"         # 18-20 resName
        " "                     # 21
        f"{chain}"              # 22    chainID
        f"{resseq:>4}"          # 23-26 resSeq
        " "                     # 27    iCode
        "   "                   # 28-30
        f"{x:8.3f}{y:8.3f}{z:8.3f}"   # 31-54 coords
        f"{1.00:6.2f}{bfactor:6.2f}"  # 55-66 occupancy + tempFactor(plDDT)
        "          "            # 67-76
        " C"                    # 77-78 element
    )


def write_ca_pdb(sequence: str, coords: np.ndarray, plddt: list[float] | None = None) -> str:
    """Build a CA-only PDB string from a sequence and (N,3) coordinates.

    plddt, if given, is written to the B-factor column (the ESMFold convention).
    """
    coords = np.asarray(coords, dtype=float)
    if coords.shape != (len(sequence), 3):
        raise ValueError(f"coords shape {coords.shape} != ({len(sequence)}, 3)")
    if plddt is None:
        plddt = [0.0] * len(sequence)

    lines = []
    for i, (aa, xyz, b) in enumerate(zip(sequence, coords, plddt), start=1):
        resname = ONE_TO_THREE.get(aa, "GLY")
        lines.append(ca_pdb_line(i, resname, i, xyz, b))
    lines.append("TER")
    lines.append("END")
    return "\n".join(lines) + "\n"


def parse_ca(pdb: str) -> tuple[np.ndarray, list[float], str]:
    """Extract CA coordinates, B-factors, and the one-letter sequence from a PDB.

    Tolerant of minor whitespace variation: tries fixed-column slicing first,
    then falls back to whitespace splitting.
    """
    coords: list[list[float]] = []
    bfactors: list[float] = []
    seq: list[str] = []

    for line in pdb.splitlines():
        if not line.startswith(("ATOM", "HETATM")):
            continue
        atom_name = line[12:16].strip() if len(line) >= 16 else ""
        if atom_name != "CA":
            # Fallback for non-fixed-width lines.
            parts = line.split()
            if len(parts) < 4 or parts[2] != "CA":
                continue
        try:
            x = float(line[30:38]); y = float(line[38:46]); z = float(line[46:54])
            resname = line[17:20].strip()
            b = float(line[60:66]) if line[60:66].strip() else 0.0
        except (ValueError, IndexError):
            parts = line.split()
            # ATOM serial name res chain seq x y z occ b element
            try:
                x, y, z = float(parts[6]), float(parts[7]), float(parts[8])
                resname = parts[3]
                b = float(parts[10]) if len(parts) > 10 else 0.0
            except (ValueError, IndexError):
                continue
        coords.append([x, y, z])
        bfactors.append(b)
        seq.append(THREE_TO_ONE.get(resname, "X"))

    return np.asarray(coords, dtype=float), bfactors, "".join(seq)


def kabsch_rmsd(p: np.ndarray, q: np.ndarray) -> float:
    """Minimal-RMSD between two (N,3) point sets after optimal superposition.

    Uses the Kabsch algorithm (centre, SVD-align, with a reflection fix). This is
    the self-consistency RMSD (scRMSD) between the designed backbone and the
    refolded structure.
    """
    p = np.asarray(p, dtype=float)
    q = np.asarray(q, dtype=float)
    if p.shape != q.shape:
        raise ValueError(f"shape mismatch for RMSD: {p.shape} vs {q.shape}")
    if p.shape[0] == 0:
        raise ValueError("cannot compute RMSD of empty coordinate sets")

    pc = p - p.mean(axis=0)
    qc = q - q.mean(axis=0)

    h = pc.T @ qc
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(vt.T @ u.T))
    diag = np.diag([1.0, 1.0, d])
    rot = vt.T @ diag @ u.T

    p_aligned = pc @ rot.T
    diff = p_aligned - qc
    return float(np.sqrt((diff * diff).sum() / p.shape[0]))


def write_fasta(records: list[tuple[str, str]]) -> str:
    """Serialise (header, sequence) pairs to FASTA with 60-col wrapping."""
    out = []
    for header, seq in records:
        out.append(f">{header}")
        for i in range(0, len(seq), 60):
            out.append(seq[i : i + 60])
    return "\n".join(out) + "\n"


def parse_fasta(text: str) -> list[tuple[str, str]]:
    """Parse FASTA text into (header, sequence) pairs."""
    records: list[tuple[str, str]] = []
    header: str | None = None
    chunks: list[str] = []
    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith(">"):
            if header is not None:
                records.append((header, "".join(chunks)))
            header = line[1:].strip()
            chunks = []
        elif line:
            chunks.append(line.strip())
    if header is not None:
        records.append((header, "".join(chunks)))
    return records
