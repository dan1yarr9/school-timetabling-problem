import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import verify_research_claims as claims  # noqa: E402


def snapshot():
    return {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for folder in ("results", "data")
        for path in (ROOT / folder).rglob("*") if path.is_file()
    }


def test_every_published_result_matches_the_evidence_without_writing(capsys):
    before = snapshot()
    assert claims.main([]) == 0
    assert snapshot() == before
    out = capsys.readouterr()
    assert "FAIL" not in out.out
    assert "claims verified" in out.err


def test_a_mismatching_claim_fails_with_a_clear_message(monkeypatch, capsys):
    monkeypatch.setitem(claims.EXPECTED, "median", "30.42")
    assert claims.main([]) == 1
    err = capsys.readouterr().err
    assert "Synthetic: median improvement, %: actual 30.41, expected 30.42" in err
