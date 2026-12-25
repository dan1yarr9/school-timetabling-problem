"""Recompute exact metrics from the grid CSVs and confirm them against the lesson exports."""
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
METRICS = ("F", "D_K", "B", "Z")
DAY_CODES = {name: f"D{index}" for index, name in enumerate(
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"), start=1
)}


def read_json(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def indexed_grid(rows):
    index = {}
    for row in rows:
        key = row["class"], row["day"], row["period"]
        if key in index:
            raise ValueError(f"Duplicate class slot in a slot-level export: {key}")
        index[key] = row["subject"]
    return index


def read_display_grid(name, instance):
    with (EVIDENCE / "pilot_inputs.csv").open(encoding="utf-8-sig", newline="") as stream:
        aliases = {row["label"].casefold(): row["model_subject"] for row in csv.DictReader(stream)}
    aliases.update({"био": "biology", "физ": "physics"})
    classes = list(instance["classes"])
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == ["day", "lesson", *classes]
        rows = {}
        for row in reader:
            slot = DAY_CODES[row["day"]], f"P{row['lesson']}"
            assert slot not in rows
            rows[slot] = row
    assert rows.keys() == {(d, p) for d, periods in instance["days"].items() for p in periods}
    return {
        (c, day, period): aliases[row[c].casefold()]
        for (day, period), row in rows.items() for c in classes if row[c]
    }


def weighted_score(d, b, z, load, slots, penalty, weights):
    d_weight, b_weight, z_weight = weights
    return d_weight * d / (2 * load) + b_weight * Fraction(b, load * penalty) + z_weight * Fraction(z, slots)


def metrics_for_grid(instance, grid):
    period_penalty = instance["M"]
    penalty_max = max(period_penalty.values())
    weeks = {
        day: [(period, following) for period, following in zip(periods, periods[1:])]
        for day, periods in instance["days"].items()
    }
    day_weights = {day: Fraction(k) for day, k in instance["K"].items()}
    weights = list(map(Fraction, instance["weights"]))
    adjacency_count = sum(map(len, weeks.values()))

    expected = {(c, *sl.split(":")) for c, fields in instance["classes"].items() for sl in fields["available"]}
    assert grid.keys() == expected
    subject_hours = Counter((c, s) for (c, _, _), s in grid.items())
    assert subject_hours == {
        (c, s): fields["h"] for c, subjects in instance["curriculum"].items() for s, fields in subjects.items()
    }
    for fix in instance["fixed"]:
        assert grid[fix["class"], fix["day"], fix["period"]] == fix["subject"]
    by_class = {}
    for class_id in instance["classes"]:
        scores = {
            (day, period): instance["curriculum"][class_id][subject]["L"]
            for (c, day, period), subject in grid.items() if c == class_id
        }
        load = sum(scores.values())
        daily_load = Counter()
        for (day, _), value in scores.items():
            daily_load[day] += value
        deviation = sum(abs(daily_load[day] - load * target) for day, target in day_weights.items())
        penalty = sum(value * period_penalty[f"{day}:{period}"] for (day, period), value in scores.items())
        pairs = sum(
            scores.get((day, p), 0) >= 9 and scores.get((day, q), 0) >= 9
            for day, adjacent in weeks.items() for p, q in adjacent
        )
        by_class[class_id] = {
            "hours": len(scores), "W": load,
            "F": weighted_score(deviation, penalty, pairs, load, adjacency_count, penalty_max, weights),
            "D_K": deviation, "B": penalty, "Z": pairs,
        }
    total_load = sum(row["W"] for row in by_class.values())
    total_adjacency = adjacency_count * len(by_class)
    for row in by_class.values():
        row["global_F_contribution"] = weighted_score(
            row["D_K"], row["B"], row["Z"], total_load, total_adjacency, penalty_max, weights
        )
    total = {key: sum(row[key] for row in by_class.values()) for key in ("hours", "W", "D_K", "B", "Z")}
    total["F"] = weighted_score(total["D_K"], total["B"], total["Z"],
                                total_load, total_adjacency, penalty_max, weights)
    assert total["F"] == sum(row["global_F_contribution"] for row in by_class.values())
    return {"total": total, "classes": by_class}


def main():
    instance = read_json("instance.json")
    stored = read_json("result.json")
    instance_hash = sha256(
        json.dumps(instance, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert instance_hash == stored["input_hash"]
    totals, per_class = {}, []
    grids = {}
    for stage, filename in (("before", "original_grid.csv"), ("after", "optimized_grid.csv")):
        grids[stage] = read_display_grid(filename, instance)
        assert grids[stage] == indexed_grid(read_json(f"{stage}.json")["lessons"])
        metrics = metrics_for_grid(instance, grids[stage])
        totals[stage] = metrics["total"]
        for key in METRICS:
            recorded_key = "D" if key == "D_K" else key
            assert totals[stage][key] == Fraction(stored[stage][recorded_key]), (stage, key)
        for c, values in metrics["classes"].items():
            per_class.append(
                {"class_id": c, "stage": stage, **values,
                 "F_decimal": f"{float(values['F']):.9f}",
                 "global_F_contribution_decimal": f"{float(values['global_F_contribution']):.9f}"}
            )
    assert grids["before"].keys() == grids["after"].keys()
    assert sum(grids["before"][k] != grids["after"][k] for k in grids["before"]) == stored["changed_subject_slots"]
    log = (ROOT / "solver_excerpt.txt").read_text(encoding="utf-8")
    certificate = dict(re.findall(r"^(status|objective|best_bound): (\S+)$", log, re.MULTILINE))
    objective_scale = Fraction(stored["result"]["scale"]["U"])
    best_bound = Fraction(certificate["best_bound"])
    objective = Fraction(certificate["objective"])
    assert certificate["status"] == stored["result"]["native_status"] == "OPTIMAL"
    assert objective == best_bound == totals["after"]["F"] * objective_scale
    assert objective == Fraction(stored["result"]["raw_objective"])
    assert best_bound == Fraction(stored["result"]["beta"])
    improvement = (1 - totals["after"]["F"] / totals["before"]["F"]) * 100
    report = {
        **totals, "F_improvement_percent": improvement,
        "F_improvement_percent_decimal": f"{float(improvement):.6f}",
        "solver": {**certificate, "objective_scale": objective_scale, "bound_on_F": best_bound / objective_scale},
        "input_hash": instance_hash,
    }
    print(json.dumps(report, default=str, ensure_ascii=False, indent=2))
    with (ROOT / "metrics_exact.json").open("w", encoding="utf-8") as stream:
        json.dump(report, stream, default=str, ensure_ascii=False, indent=2)
        stream.write("\n")
    with (ROOT / "metrics_by_class.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(per_class[0]))
        writer.writeheader()
        writer.writerows(sorted(per_class, key=lambda row: (row["class_id"], row["stage"] != "before")))


if __name__ == "__main__":
    main()
