"""Resolve checksum-manifest paths in the distribution layout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Listed in the historical manifests, not part of this repository.
NOT_DISTRIBUTED = {"docs/reference.pdf", "sctp.pdf"}


def evidence_path(name):
    return ROOT / name
