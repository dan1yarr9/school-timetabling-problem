"""Copy the verified school pilot review kit and its derived summary to the browser bundle."""
import json
from pathlib import Path
from shutil import copyfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pilot_evidence import PILOT, build_summary  # noqa: E402

DOWNLOADS = (
    "original_grid.csv", "optimized_grid.csv", "metrics_exact.json", "metrics_by_class.csv",
    "solver_excerpt.txt", "paper_paragraph_kk.txt",
)


def prepare_school_pilot(root: Path, public: Path):
    evidence = root / "results" / PILOT
    destination = public / "school-pilot"
    destination.mkdir(parents=True, exist_ok=True)
    for name in DOWNLOADS:
        copyfile(evidence / name, destination / name)
    (destination / "summary.json").write_text(
        json.dumps(build_summary(root), ensure_ascii=False), encoding="utf-8"
    )
