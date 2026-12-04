"""Resolve original checksum-manifest paths in the distribution layout."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELOCATED = {
    "docs/reference.pdf": "results/provenance/reference.pdf",
    "sctp.pdf": "results/provenance/historical-paper.pdf",
}


def evidence_path(name):
    return ROOT / RELOCATED.get(name, name)



def distributed_checksum(name, historical_checksum):
    """Keep historical checksums and verify the separately recorded PDF exports."""
    if name in RELOCATED:
        manifest = ROOT / "results/provenance/anonymized-papers.json"
        record = json.loads(manifest.read_text(encoding="utf-8"))[name]
        if record["original_sha256"] == historical_checksum:
            return record["anonymized_sha256"]
    return historical_checksum
