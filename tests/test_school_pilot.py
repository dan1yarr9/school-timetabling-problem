import json
import re

from scripts.run_school_pilot import ROOT, load_schedule, load_tariff, make_pilot


def test_anonymized_sources_reproduce_pilot_instance():
    evidence = ROOT / "results/school_pilot_2026-09-28/evidence"
    classes, lessons = load_schedule()
    assignments = load_tariff()
    assert all(
        re.fullmatch(r"T\d{3}", teacher)
        for rows in assignments.values()
        for teacher, _, _ in rows
    )
    instance, baseline, _, _ = make_pilot(classes[9:], lessons, assignments)
    assert instance == json.loads((evidence / "instance.json").read_text(encoding="utf-8"))
    assert baseline == json.loads((evidence / "before.json").read_text(encoding="utf-8"))["lessons"]
