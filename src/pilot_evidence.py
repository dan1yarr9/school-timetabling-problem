"""Derive the school pilot evidence shared by the interface and the assistant.

All derived values (relative improvements, component contributions, the
change mask and the best class) are computed here with exact rational
arithmetic from the archived evidence. The browser only formats them.
"""
from collections import defaultdict
import csv
from fractions import Fraction
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PILOT = "school_pilot_2026-09-28"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
RESOURCE_CODES = {
    "Sports hall / PE area": "pe",
    "Physics room / lab": "physics",
    "Chemistry room / lab": "chemistry",
    "Biology room / lab": "biology",
    "Equipped computer rooms and two teachers": "informatics_groups",
    "English classrooms and two teachers": "english_groups",
    "T030": "math_teacher",
    "T015": "math_teacher",
    "T017": "informatics_physics_teacher",
    "T028": "russian_teacher",
}
# Grid labels that the archived verify_metrics.py also resolves explicitly.
EXTRA_ALIASES = {"био": "biology", "физ": "physics"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def decimal(value: Fraction, digits: int) -> str:
    """Round half away from zero to a fixed number of digits."""
    scaled = abs(value) * 10 ** digits
    whole = int(scaled)
    if scaled - whole >= Fraction(1, 2):
        whole += 1
    text = f"{whole:0{digits + 1}d}"
    sign = "-" if value < 0 and whole else ""
    return f"{sign}{text[:-digits]}.{text[-digits:]}" if digits else f"{sign}{text}"


def improvement(before: Fraction, after: Fraction) -> Fraction:
    """Relative reduction in percent; positive means the value decreased."""
    return (before - after) / before * 100


def components(weights, values, load, adjacency, penalty_max):
    """Weighted D_K, B and Z terms of F (formulas 10–11 of the paper)."""
    w_d, w_b, w_z = weights
    return {
        "D_K": w_d * Fraction(values["D_K"]) / (2 * load),
        "B": w_b * Fraction(values["B"]) / (load * penalty_max),
        "Z": w_z * Fraction(values["Z"]) / adjacency,
    }


def derived(before, after, weights, load, adjacency, penalty_max):
    """Exact relative changes and the contribution of each component to ΔF."""
    terms = {stage: components(weights, values, load, adjacency, penalty_max)
             for stage, values in (("before", before), ("after", after))}
    f_before, f_after = Fraction(before["F"]), Fraction(after["F"])
    assert sum(terms["before"].values()) == f_before
    assert sum(terms["after"].values()) == f_after
    delta = f_before - f_after
    contribution = {key: terms["before"][key] - terms["after"][key] for key in terms["before"]}
    result = {
        "display": {
            stage: {"F": decimal(Fraction(values["F"]), 6), "D_K": decimal(Fraction(values["D_K"]), 2),
                    "B": str(Fraction(values["B"])), "Z": str(Fraction(values["Z"]))}
            for stage, values in (("before", before), ("after", after))
        },
        "F_improvement_percent": decimal(improvement(f_before, f_after), 6),
        "change_percent": {
            key: decimal(improvement(Fraction(before[key]), Fraction(after[key])), 6)
            for key in ("D_K", "B", "Z")
        },
        "F_delta": decimal(delta, 6),
        "contribution_F": {key: decimal(value, 6) for key, value in contribution.items()},
        "contribution_share_percent": {
            key: decimal(value / delta * 100, 2) if delta else None for key, value in contribution.items()
        },
    }
    return result


def build_summary(root: Path = ROOT):
    evidence = root / "results" / PILOT
    metrics = json.loads((evidence / "metrics_exact.json").read_text(encoding="utf-8"))
    result = json.loads((evidence / "evidence/result.json").read_text(encoding="utf-8"))
    instance = json.loads((evidence / "evidence/instance.json").read_text(encoding="utf-8"))
    solver_result = result["result"]
    scale = solver_result["scale"]
    weights = [Fraction(value) for value in instance["weights"]]
    penalty_max = scale["Mmax"]
    featured = [
        f"{DAYS[int(fixed['day'][1:]) - 1]}:{fixed['period'][1:]}"
        for fixed in instance["fixed"]
        if fixed["class"] == "11в" and fixed["subject"] in {"english", "informatics"}
    ]
    per_class = defaultdict(dict)
    loads = {}
    for row in read_csv(evidence / "metrics_by_class.csv"):
        per_class[row["class_id"]][row["stage"]] = {key: row[key] for key in ("hours", "F", "D_K", "B", "Z")}
        loads[row["class_id"]] = int(row["W"])
    conflicts = [
        {"status": row["status"], "classes": row["classes"].split(" | "),
         "day": row["day"], "lesson": int(row["lesson"]), "resource": RESOURCE_CODES[row["resource"]]}
        for row in read_csv(evidence / "remaining_conflicts.csv")
    ]
    aliases = {row["label"].casefold(): row["model_subject"] for row in read_csv(evidence / "evidence/pilot_inputs.csv")}
    aliases.update(EXTRA_ALIASES)

    def grid(filename):
        rows = read_csv(evidence / filename)
        return [{"day": row["day"], "lesson": int(row["lesson"]),
                 "classes": {class_id: row[class_id] for class_id in per_class}} for row in rows]

    grids = {
        stage: grid(filename)
        for stage, filename in (("before", "original_grid.csv"), ("after", "optimized_grid.csv"))
    }
    changed = defaultdict(list)
    for old, new in zip(grids["before"], grids["after"]):
        assert (old["day"], old["lesson"]) == (new["day"], new["lesson"])
        for class_id in per_class:
            a, b = old["classes"][class_id], new["classes"][class_id]
            assert bool(a) == bool(b), "occupied slots must be preserved"
            if a and aliases[a.casefold()] != aliases[b.casefold()]:
                changed[class_id].append(f"{old['day']}:{old['lesson']}")
    assert sum(map(len, changed.values())) == result["changed_subject_slots"]

    days = instance["days"]
    class_adjacency = sum(max(len(periods) - 1, 0) for periods in days.values())
    class_derived = {
        class_id: {
            **derived(stages["before"], stages["after"], weights, loads[class_id], class_adjacency, penalty_max),
            "W": loads[class_id], "J": class_adjacency, "changed_slots": changed[class_id],
        }
        for class_id, stages in per_class.items()
    }
    best_class = max(class_derived, key=lambda c: improvement(
        Fraction(per_class[c]["before"]["F"]), Fraction(per_class[c]["after"]["F"])))
    total = derived(metrics["before"], metrics["after"], weights, scale["W"], scale["J"], penalty_max)
    assert total["F_improvement_percent"] == metrics["F_improvement_percent_decimal"]
    return {
        "date": "2026-09-28",
        "classes": list(per_class),
        "defaultClass": best_class,
        "bestClass": best_class,
        "fixedSlots": result["fixed_slots"],
        "featuredSlots": featured,
        "changedSlots": result["changed_subject_slots"],
        "metrics": metrics,
        "derived": total,
        "scale": {"W": scale["W"], "J": scale["J"], "Mmax": penalty_max, "J_class": class_adjacency},
        "weights": {"wD": instance["weights"][0], "wB": instance["weights"][1], "wZ": instance["weights"][2]},
        "solverRun": {key: solver_result[key] for key in (
            "native_status", "time_limit", "workers", "solve_time", "solver_seed", "variables", "constraints")},
        "perClass": dict(per_class),
        "classDerived": class_derived,
        "grids": grids,
        "conflicts": conflicts,
    }


def compact_grid(summary, class_id):
    """One line per weekday: the subject labels of periods 1–7, '—' when empty."""
    days = {}
    for stage in ("before", "after"):
        lines = defaultdict(list)
        for row in summary["grids"][stage]:
            lines[row["day"]].append(row["classes"][class_id] or "—")
        days[stage] = {day: " | ".join(lines[day]) for day in DAYS}
    return days


def assistant_evidence(class_id=None, root: Path = ROOT):
    """Compact, server-verified school pilot facts for the research assistant."""
    summary = build_summary(root)
    class_id = class_id if class_id in summary["classes"] else summary["defaultClass"]
    metrics = summary["metrics"]
    return {
        "role": "main experiment of the paper (sections 2.1–2.3)",
        "date": summary["date"],
        "classes": summary["classes"],
        "lessons_preserved": metrics["after"]["hours"],
        "fixed_lessons": summary["fixedSlots"],
        "changed_subject_slots": summary["changedSlots"],
        "preserved": "occupied class slots and the weekly hours of every class and subject",
        "scale": summary["scale"],
        "weights": summary["weights"],
        "totals": summary["derived"]["display"],
        "F_improvement_percent": summary["derived"]["F_improvement_percent"],
        "component_change_percent": summary["derived"]["change_percent"],
        "F_reduction_share_percent": summary["derived"]["contribution_share_percent"],
        "certificate": {**metrics["solver"], **summary["solverRun"]},
        "best_class": summary["bestClass"],
        "per_class": {
            c: {key: item[key] for key in (
                "display", "F_improvement_percent", "change_percent", "contribution_F", "F_delta")}
            | {"changed_subject_slots": len(item["changed_slots"]), "W": item["W"], "J": item["J"]}
            for c, item in summary["classDerived"].items()
        },
        "selected_class": class_id,
        "selected_class_grid": compact_grid(summary, class_id),
        "open_issues": [
            "Physics, chemistry and biology each use one notional room.",
            "Group composition for 11в informatics and 10в Russian and the exact room stock still need confirmation by the school.",
            f"{len(summary['conflicts'])} resource overlaps are listed for review in remaining_conflicts.csv.",
        ],
    }
