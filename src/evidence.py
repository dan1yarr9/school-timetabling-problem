"""Resolve original checksum-manifest paths in the distribution layout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELOCATED = {
    "docs/reference.pdf": "results/provenance/reference.pdf",
    "sctp.pdf": "results/provenance/historical-paper.pdf",
}


def evidence_path(name):
    return ROOT / RELOCATED.get(name, name)
