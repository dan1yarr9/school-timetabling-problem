"""Reconcile the dated workbook block and run a constrained local pilot."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "pilot_2026-09-28"
sys.path.insert(0, str(ROOT / "src"))

SCHEDULE = ROOT / "docs" / "расписание 2025-2026.xlsx"
TARIFF = ROOT / "docs" / "Тариф жоба.2026-2027ж.xlsx"
MODEL_PROFILE = ROOT / "data/groups_study_v2/instances/S6_101.json"
DAY_NAMES = ["Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма"]

SUBJECTS = {
    "math": ("math", "kk", ("матем", "математика")),
    "kazakh": ("kazakh_language", "kk", ("қазақ т", "қазақ тілі")),
    "russian": ("russian_language", "ru", ("орыс т", "орыс тілі")),
    "english": ("foreign_language", "foreign", ("ағыл", "ағылш")),
    "informatics": ("informatics", "kk", ("инфор", "информ")),
    "physics": ("physics", "kk", ("физ", "физика")),
    "chemistry": ("chemistry", "kk", ("химия",)),
    "biology": ("biology", "kk", ("био", "биол", "биолог", "биология")),
    "history": ("history", "kk", ("тарих",)),
    "geography": ("geography", "kk", ("геогр",)),
    "pe": ("physical_education", "kk", ("дене",)),
    "military": ("initial_military", "kk", ("бәд", "аәд")),
    "law": ("human_society_law", "kk", ("құқық",)),
    "technology": ("technology", "kk", ("техн", "технол", "технолог", "көркем ең")),
    "safety": (None, None, ("зжт/жк",)),
}
ALIASES = {label: subject for subject, (_, _, labels) in SUBJECTS.items() for label in labels}


def subject_code(label):
    normalized = label.casefold().strip()
    return ALIASES[re.sub(r"\s*\(с\)$", "", normalized)]


def workbook_sheet(path, name):
    with ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = next(item for item in workbook.findall(".//{*}sheet") if item.get("name") == name)
        relationship = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next(item.get("Target") for item in relationships if item.get("Id") == relationship)
        sheet_path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
        strings = ["".join(node.text or "" for node in item.findall(".//{*}t"))
                   for item in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        cells = {}
        for cell in ET.fromstring(archive.read(sheet_path)).findall(".//{*}c"):
            value = cell.findtext("{*}v")
            if value is not None:
                cells[cell.get("r")] = (strings[int(value)] if cell.get("t") == "s" else value).strip()
        return cells


def load_schedule():
    cells = workbook_sheet(SCHEDULE, "2026-2027 1-тоқсан")
    assert "2026-2027" in cells["G141"] and cells["G141"].endswith("28.09")
    classes = [cells[f"{column}179"] for column in "CDEFGHIJKLMNOPQ"]
    lessons = []
    for day_index, day in enumerate(DAY_NAMES, start=1):
        first_row = 144 + (day_index - 1) * 7
        assert cells[f"A{first_row}"] == day
        for period in range(1, 8):
            row = first_row + period - 1
            assert cells.get(f"B{row}") == str(period) or (row == 154 and not cells.get("B154"))
            for column, class_id in zip("CDEFGHIJKLMNOPQ", classes):
                cell = f"{column}{row}"
                label = cells.get(cell, "")
                if label:
                    lessons.append(dict(class_id=class_id, subject=subject_code(label), label=label,
                                        day=f"D{day_index}", period=f"P{period}", cell=cell,
                                        marked_special=label.casefold().endswith("(с)")))
    return classes, lessons


def load_tariff(classes):
    cells = workbook_sheet(TARIFF, "Лист1")
    entries = defaultdict(list)
    for row in range(4, 46):
        teacher = cells.get(f"B{row}", "")
        if row == 31:
            teacher = cells["B29"]  # merged B29:B31
        label = cells.get(f"C{row}", "")
        subject = subject_code(label) if label else "unlabelled"
        for column, class_id in zip("DEFGHIJKLMNOPQR", classes):
            cell = f"{column}{row}"
            assert cells[f"{column}3"] == class_id
            value = cells.get(cell, "")
            if value:
                entries[class_id, subject].append((teacher, int(value), cell))
    return entries


def slot(row):
    return f"{row['day']}:{row['period']}"


def model_subject(row):
    return "math_special" if row["marked_special"] and row["subject"] == "math" else row["subject"]


def save_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def reconcile(classes, lessons, tariff):
    by_pair = defaultdict(list)
    for row in lessons:
        by_pair[row["class_id"], row["subject"]].append(row)
    result = []
    for c in classes:
        for s in sorted({s for cc, s in by_pair.keys() | tariff.keys() if cc == c}):
            rows = by_pair[c, s]
            specs = tariff.get((c, s), ())
            ordinary = sum(not row["marked_special"] for row in rows)
            if s == "unlabelled":
                status = "tariff_subject_missing"
            elif not specs:
                status = "tariff_assignment_missing"
            elif len(specs) > 1:
                status = "parallel_groups_or_alternative_teachers"
            elif ordinary != specs[0][1]:
                status = "hour_mismatch"
            elif len(rows) > ordinary:
                status = "special_hours_outside_class_tariff"
            else:
                status = "unique_class_tariff_match"
            result.append(dict(class_id=c, subject=s, sessions=len(rows), ordinary=ordinary,
                               marked_special=len(rows) - ordinary,
                               grid_cells=" ".join(row["cell"] for row in rows),
                               tariff_candidates=" | ".join(f"{t}: {h} ({cell})" for t, h, cell in specs),
                               status=status))
    return result


def make_pilot(classes, source, tariff):
    from config import read, score

    profile = read(MODEL_PROFILE)
    data = {key: profile[key] for key in ("days", "bells", "K", "M", "weights", "normative")}
    available = [f"{d}:{p}" for d, ps in data["days"].items() for p in ps]
    days = list(data["days"])
    source_by_class = defaultdict(list)
    for row in source:
        source_by_class[row["class_id"]].append(row)
    external = [row for row in source if row["class_id"] not in classes]
    audited_counts = Counter(
        (row["class_id"], row["subject"]) for row in source if not row["marked_special"]
    )
    frozen_subjects = {"english", "informatics", "pe", "military", "law", "safety", "math_special"}
    labs = {"physics", "chemistry", "biology"}
    busy = []
    reservations = defaultdict(set)
    lab_busy = defaultdict(set)

    def reserve(row, teacher, reason):
        reservations[teacher].add(slot(row))
        busy.append(dict(resource=teacher, type="teacher", class_id=row["class_id"],
                         subject=row["subject"], slot=slot(row), grid_cell=row["cell"], basis=reason))

    def conservative_candidates(row):
        c, s = row["class_id"], row["subject"]
        if s == "safety":
            return [("Жұмабаева А", "precaution_tariff_X11")]
        if s == "law":
            return [(t, "precaution_history_or_safety") for t in
                    dict.fromkeys([t for t, _, _ in tariff.get((c, "history"), ())] + ["Жұмабаева А"])]
        matches = tariff.get((c, s), ())
        return [(t, ("unique_tariff_" if len(matches) == 1 else "candidate_tariff_") + cell)
                for t, _, cell in matches]

    for row in external:
        for teacher, basis in conservative_candidates(row):
            reserve(row, teacher, ("special_possible_" if row["marked_special"] else "") + basis)
        if row["subject"] in labs | {"pe", "informatics"}:
            s = row["subject"]
            lab_busy[s].add(slot(row))
            busy.append(dict(resource=s, type="room_type_demand", class_id=row["class_id"], subject=s,
                             slot=slot(row), grid_cell=row["cell"], basis="grid_subject_room_unknown"))

    data.update(id="pilot-2026-09-28-six-classes", classes={}, rooms={}, teachers={},
                subjects={}, curriculum={}, fixed=[])
    data["policies"] = dict(same_teacher=False, contiguous=True, start_at_first_period=True)
    outcomes = []
    baseline = []
    qualifications = defaultdict(set)
    for c in classes:
        rows = source_by_class[c]
        count_by_day = Counter(row["day"] for row in rows)
        data["classes"][c] = dict(
            grade=int(c[:2]), language="kk", size=1, weekly_cap=36,
            available=[slot(row) for row in rows],
            lower=dict(count_by_day), upper=dict(count_by_day), eta=dict.fromkeys(days, 7),
        )
        data["rooms"][f"unverified:{c}"] = dict(capacity=1, equipment=["general"], available=available)
        curriculum = data["curriculum"][c] = {}
        for s, hours in Counter(map(model_subject, rows)).items():
            category, language = SUBJECTS["math" if s == "math_special" else s][:2]
            rationale = "Existing model category for this grid label."
            if s == "safety":
                category, language = "human_society_law", "kk"
                rationale = "Pilot proxy for frozen law and order / personal safety slot."
            data["subjects"][s] = dict(category=category, teaching_language=language,
                                       available=available, equipment=[s if s in labs else "general"])
            curriculum[s] = dict(h=hours, L=score(category, "kk", language), daily_cap=dict.fromkeys(days, 2),
                                 category=category, instruction_language="kk", teaching_language=language,
                                 source=data["normative"]["source"], lookup_date=data["normative"]["lookup_date"],
                                 rationale=rationale)
        for row in rows:
            s = model_subject(row)
            specs = tariff.get((c, row["subject"]), ())
            matched = len(specs) == 1 and specs[0][1] == audited_counts[c, row["subject"]]
            frozen = s in frozen_subjects or not matched
            if matched and s not in {"english", "informatics", "math_special"}:
                teacher = specs[0][0]
                status = "tariff_match_fixed" if frozen else "tariff_match_movable"
            else:
                teacher = f"unverified:{c}:{s}"
                status = "unresolved_fixed"
                for candidate, basis in conservative_candidates(row):
                    reserve(row, candidate, ("held_special_" if row["marked_special"] else "held_") + basis)
            qualifications[teacher].add((c, s))
            room = f"proxy:{s}" if s in labs else f"unverified:{c}"
            record = dict(zip(("class", "subject", "day", "period", "teacher", "room"),
                              (c, s, row["day"], row["period"], teacher, room)))
            baseline.append(record)
            outcomes.append(dict(**row, model_subject=s, model_teacher=teacher, model_room=room,
                                 disposition=status))
            if frozen:
                data["fixed"].append({k: record[k] for k in ("class", "subject", "day", "period")})
    for s in sorted(labs):
        data["rooms"][f"proxy:{s}"] = dict(capacity=1, equipment=[s],
                                           available=[sl for sl in available if sl not in lab_busy[s]])
    for teacher, qualified in qualifications.items():
        data["teachers"][teacher] = dict(
            qualified=[list(pair) for pair in sorted(qualified)],
            available=[sl for sl in available if sl not in reservations[teacher]],
            daily_cap=dict.fromkeys(days, 7), weekly_cap=len(available),
        )

    return data, baseline, outcomes, busy


def candidate_overlaps(rows, tariff, senior_classes):
    occupants = defaultdict(list)
    for row in rows:
        if row.get("marked_special"):
            continue
        candidates = tariff.get((row["class_id"], row["subject"]), ())
        for t, _, cell in candidates:
            occupants[t, slot(row)].append((row, cell, len(candidates) == 1))
    result = []
    for (teacher, sl), entries in sorted(occupants.items()):
        if len(entries) < 2:
            continue
        result.append(dict(
            teacher=teacher, slot=sl,
            classes=" | ".join(r["class_id"] for r, _, _ in entries),
            subjects=" | ".join(r["subject"] for r, _, _ in entries),
            grid_cells=" | ".join(r["cell"] for r, _, _ in entries),
            tariff_cells=" | ".join(cell for _, cell, _ in entries),
            scope="includes_pilot" if any(r["class_id"] in senior_classes for r, _, _ in entries)
            else "junior_only",
            mapping="all_unique_candidates" if all(unique for _, _, unique in entries) else "conditional",
        ))
    return result


def room_demand(before, after, senior_classes):
    demand = []
    modeled = {"physics", "chemistry", "biology", "pe", "informatics"}
    for schedule in (before, after):
        by_slot = defaultdict(list)
        for row in schedule:
            if row["subject"] in modeled:
                by_slot[row["subject"], slot(row)].append(row["class_id"])
        demand.append(by_slot)
    old, new = demand
    return [
        dict(subject=s, slot=sl,
             junior_classes=" ".join(c for c in old[s, sl] if c not in senior_classes),
             pilot_before=" ".join(c for c in old[s, sl] if c in senior_classes),
             pilot_after=" ".join(c for c in new[s, sl] if c in senior_classes))
        for s, sl in sorted(old.keys() | new.keys())
    ]


def display_subject(subject):
    if subject == "math_special":
        return "матем(с)"
    return SUBJECTS[subject][2][0]


def main():
    import argparse
    from config import digest, save
    from metrics import evaluate
    from model import solve
    from validator import validate

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=45)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output
    if output.exists() and any(output.iterdir()):
        parser.error("Output directory is not empty; choose a new --output directory.")
    output.mkdir(parents=True, exist_ok=True)
    classes, lessons = load_schedule()
    tariff = load_tariff(classes)
    senior = classes[9:]
    data, baseline, source, busy = make_pilot(senior, lessons, tariff)
    save_csv(output / "reconciliation.csv", reconcile(classes, lessons, tariff))
    save_csv(output / "source_grid.csv", lessons)
    save_csv(output / "pilot_inputs.csv", source)
    save_csv(output / "reservations.csv", busy)
    save_csv(output / "source_teacher_overlaps.csv", candidate_overlaps(lessons, tariff, senior))
    save(output / "instance.json", data)
    save(output / "before.json", {"lessons": baseline, "validation": validate(data, baseline),
                               "metrics": evaluate(data, baseline)})
    print(f"Optimizing {len(senior)} classes, {len(baseline)} lessons, {len(data['fixed'])} fixed.",
          flush=True)
    result = solve(data, "CP-SAT", "optimization", args.seconds, seed=17, workers=args.workers,
                   log_path=output / "solver.log", diagnostic=True)
    after = result.pop("timetable")
    report = dict(input_hash=digest(data), source_hashes={
        p.name: sha256(p.read_bytes()).hexdigest() for p in (SCHEDULE, TARIFF, MODEL_PROFILE)
    }, result=result)
    if after is not None:
        verification = validate(data, after)
        assert verification["valid"], verification["errors"]
        metrics = evaluate(data, after)
        assert int(metrics["I"]) == round(result["raw_objective"])
        key = lambda row: (row["class"], row["day"], row["period"])
        before_by_slot = {key(r): r for r in baseline}
        after_by_slot = {key(r): r for r in after}
        assert len(before_by_slot) == len(after_by_slot) == len(baseline)
        assert before_by_slot.keys() == after_by_slot.keys()
        hours = lambda rows: Counter((r["class"], r["subject"]) for r in rows)
        assert hours(baseline) == hours(after)
        before_metrics = evaluate(data, baseline)
        report.update(before=before_metrics, after=metrics,
                      slot_count=len(after_by_slot), unchanged_hours=True,
                      changed_subject_slots=sum(
                          before_by_slot[k]["subject"] != after_by_slot[k]["subject"] for k in before_by_slot
                      ))
        save(output / "after.json", {"lessons": after, "validation": verification, "metrics": metrics})
        grid = []
        senior_after = []
        for row in source:
            current = after_by_slot[row["class_id"], row["day"], row["period"]]
            subject = current["subject"]
            grid.append(dict(class_id=row["class_id"], day=row["day"], period=row["period"],
                             source_cell=row["cell"], before=row["label"],
                             after=display_subject(subject), teacher=current["teacher"]))
            senior_after.append(dict(row, subject=subject))
        save_csv(output / "grid_comparison.csv", grid)
        entire_after = [r for r in lessons if r["class_id"] not in senior] + senior_after
        residual = candidate_overlaps(entire_after, tariff, senior)
        save_csv(output / "pilot_teacher_overlaps.csv", residual)
        demand = room_demand(lessons, entire_after, senior)
        save_csv(output / "room_type_demand.csv", demand)
        assert all(row["pilot_before"] == row["pilot_after"] for row in demand
                   if row["subject"] in {"pe", "informatics"})
        assert all(not row["junior_classes"] and len(row["pilot_after"].split()) == 1
                   for row in demand if row["subject"] in {"physics", "chemistry", "biology"}
                   and row["pilot_after"])
        report["fixed_slots"] = len(data["fixed"])
    save(output / "result.json", report)
    print(result["native_status"], {k: report[k] for k in ("before", "after", "changed_subject_slots")
                                    if k in report})


if __name__ == "__main__":
    main()
