"""Build the school pilot's browser data from the verified review kit."""
from collections import defaultdict
import csv
import json
from pathlib import Path
from shutil import copyfile

PILOT = "school_pilot_2026-09-28"
DOWNLOADS = (
    "original_grid.csv", "optimized_grid.csv", "metrics_exact.json", "metrics_by_class.csv",
    "solver_excerpt.txt", "paper_paragraph_kk.txt",
)
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
RESOURCE_CODES = {
    "Sports hall / PE area": "pe",
    "Physics room / lab": "physics",
    "Chemistry room / lab": "chemistry",
    "Biology room / lab": "biology",
    "Equipped computer rooms and two teachers": "informatics_groups",
    "English classrooms and two teachers": "english_groups",
    "Мадина": "math_teacher",
    "Базарбаева Ә": "math_teacher",
    "Ибрагимова Г": "informatics_physics_teacher",
    "Разихова А": "russian_teacher",
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def prepare_school_pilot(root: Path, public: Path):
    evidence = root / "results" / PILOT
    destination = public / "school-pilot"
    destination.mkdir(parents=True, exist_ok=True)
    for name in DOWNLOADS:
        copyfile(evidence / name, destination / name)

    metrics = json.loads((evidence / "metrics_exact.json").read_text(encoding="utf-8"))
    result = json.loads((evidence / "evidence/result.json").read_text(encoding="utf-8"))
    instance = json.loads((evidence / "evidence/instance.json").read_text(encoding="utf-8"))
    featured = [
        f"{DAYS[int(fixed['day'][1:]) - 1]}:{fixed['period'][1:]}"
        for fixed in instance["fixed"]
        if fixed["class"] == "11в" and fixed["subject"] in {"english", "informatics"}
    ]
    per_class = defaultdict(dict)
    for row in read_csv(evidence / "metrics_by_class.csv"):
        per_class[row["class_id"]][row["stage"]] = {key: row[key] for key in ("hours", "F", "D_K", "B", "Z")}
    conflicts = [
        {"status": row["status"], "classes": row["classes"].split(" | "),
         "day": row["day"], "lesson": int(row["lesson"]), "resource": RESOURCE_CODES[row["resource"]]}
        for row in read_csv(evidence / "remaining_conflicts.csv")
    ]
    def grid(filename):
        rows = read_csv(evidence / filename)
        return [{"day": row["day"], "lesson": int(row["lesson"]),
                 "classes": {class_id: row[class_id] for class_id in per_class}} for row in rows]

    grids = {
        stage: grid(filename)
        for stage, filename in (("before", "original_grid.csv"), ("after", "optimized_grid.csv"))
    }
    payload = {
        "date": "2026-09-28",
        "classes": list(per_class),
        "fixedSlots": result["fixed_slots"],
        "featuredSlots": featured,
        "changedSlots": result["changed_subject_slots"],
        "metrics": metrics,
        "perClass": dict(per_class),
        "grids": grids,
        "conflicts": conflicts,
    }
    (destination / "summary.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
