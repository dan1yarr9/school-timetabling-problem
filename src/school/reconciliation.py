"""Apply confirmed school rules to tariff evidence and retain focused review decisions."""

from collections import Counter, defaultdict
from pathlib import Path

from config import read

from .workbooks import issue

PROFILE = Path(__file__).resolve().parents[2] / "config/school/atyrau-v2.json"
SUBJECT_NAMES = {
    "english": "Английский язык", "russian": "Русский язык", "informatics": "Информатика",
    "technology": "Труд", "kazakh": "Казахский язык", "history": "История", "safety": "ЗжТ/ЖК",
    "law": "Основы права", "math_special": "Математика (профиль)",
    "biology_special": "Биология (профиль)", "chemistry_special": "Химия (профиль)",
}


def confirmed_reference(edition):
    profile = read(PROFILE)
    return (edition.get("id"), edition.get("date"), edition.get("school_year")) == (
        profile["reference_revision"], profile["reference_date"], "2026-2027")


def index_rows(rows):
    result = defaultdict(list)
    for row in rows:
        if row["subject"] is not None:
            result[row["class_id"], row["subject"]].append(row)
    return result


def restore_subjects(rows, by_course, matrix):
    """A blank row must close the exact remaining teacher-hour pattern of only one subject."""
    blank = defaultdict(list)
    for row in rows:
        if row["subject_missing"] and row["teacher"] is not None:
            origin = row["subject_source"]
            blank[origin["sheet"], origin["cell"]].append(row)
    occupied = index_rows(rows)
    recovered = []
    for lines in blank.values():
        actual = Counter(r["class_id"] for r in lines)
        if len(lines) < 2 or any(count != 1 for count in actual.values()):
            continue
        matches = []
        hours = {row["class_id"]: row["hours"] for row in lines}
        for subject in sorted({subject for _, subject in by_course}):
            needs, complete = {}, True
            for (cls, item), weekly in by_course.items():
                if item != subject:
                    continue
                expected = 2 if item == "technology" or matrix.get(item, {}).get(cls, False) else 1
                known = occupied[cls, item]
                if (len(known) not in (expected, expected-1)
                        or any(r["teacher"] is None or r["hours"] != weekly for r in known)):
                    complete = False
                    break
                if len(known) == expected-1:
                    needs[cls] = weekly
            if complete and needs == hours and all(
                    line["teacher"] not in {r["teacher"] for r in occupied[line["class_id"], subject]} for line in lines):
                matches.append(subject)
        if len(matches) != 1:
            continue
        for row in lines:
            row["subject"] = matches[0]
            row["subject_recovery"] = "exact_subgroup_deficit"
        recovered.extend(lines)
        occupied = index_rows(rows)
    return recovered


def review_assignments(report):
    matrix = read(PROFILE)["split_matrix"]
    original = report["issues"]
    lessons = report["selected"]["lessons"]
    by_course = Counter((row["class_id"], row["subject"]) for row in lessons)
    rows = report["rows"]
    recovered = restore_subjects(rows, by_course, matrix)
    inherited = [row for row in rows if row["teacher_merge"]]
    indexed = index_rows(rows)
    recovered_refs = {(x["subject_source"]["sheet"], x["subject_source"]["cell"]) for x in recovered}
    inherited_refs = {(r["source"]["sheet"], f"B{r['source']['row']}") for r in inherited}
    assignments, questions = [], []
    group_pairs, labor, safety = defaultdict(list), [], []

    def expected(cls, subject):
        return 2 if subject == "technology" or matrix.get(subject, {}).get(cls, False) else 1

    for (cls, subject), hours in sorted(by_course.items()):
        candidates = indexed[cls, subject]
        named = [r for r in candidates if r["teacher"] is not None]
        count = expected(cls, subject)
        exact = (len(named) == len(candidates) == count and len({row["teacher"] for row in named}) == count
                 and all(row["hours"] == hours for row in named))
        state = ("restored" if any(r.get("subject_recovery") or r["teacher_merge"] for r in named) else "confirmed"
                 ) if exact else ("missing" if len(candidates) < count or len(named) < count else "ambiguous")
        course = dict(class_id=cls, subject=subject, class_hours=hours, expected_teachers=count, state=state,
                      group_order="unlabelled" if exact and count == 2 else None, candidates=candidates)
        assignments.append(course)
        if exact and count == 2:
            group_pairs[subject, tuple(sorted(r["teacher"] for r in named))].append(course)
        elif not exact and subject == "technology":
            labor.append(course)

    confirmed_pairs = {(r["class_id"], r["subject"]) for r in assignments
                       if r["state"] in ("confirmed", "restored") and r["expected_teachers"] == 2}
    merged_rows = []
    resolved = []
    for record in original:
        code = record["code"]
        refs = {(x["sheet"], x["cell"]) for x in record["sources"]}
        pair = (record.get("class_id"), record.get("subject"))
        if ((code == "missing_teacher" and refs <= inherited_refs)
                or (code == "missing_subject" and refs <= recovered_refs)
                or (code == "multiple_tariff_rows" and pair in confirmed_pairs)
                or (code == "period_number" and record.get("slot") == "D2P4")
                or code == "teacher_without_class_hours"):
            resolved.append(record)
        elif code == "missing_tariff_assignment" and record.get("subject") == "safety":
            safety.append(record)
        elif code in ("unallocated_profile_or_extra_hours", "tariff_total_mismatch"):
            merged_rows.append(record)
        else:
            named = indexed[pair]
            questions.append(record | {"options": [f"{r['teacher'] or '?'}: {r['hours']} ч." for r in named]})
    if merged_rows:
        issue(questions, "outside_class_hours", [r for item in merged_rows for r in item["sources"]],
              original_count=len(merged_rows),
              options=["Вне сетки: указать занятые слоты", "Входит в сетку: указать класс, предмет и часы",
                       "Строка W9: 17 ч. в итоге, 0 ч. в распределении"])
    if safety:
        issue(questions, "safety_teacher", [r for item in safety for r in item["sources"]], subject="safety",
              classes=[row["class_id"] for row in safety], class_hours=sum(row["class_hours"] for row in safety),
              options=["Один преподаватель для всех перечисленных классов", "Назначения по классам"])
    if labor:
        issue(questions, "labor_teacher_split", [r["source"] for course in labor for r in course["candidates"]],
              subject="technology", classes=[row["class_id"] for row in labor],
              class_hours=sum(row["class_hours"] for row in labor),
              options=["Указать преподавателя для мальчиков и для девочек. Указать исключения по классам.",
                       *sorted({f"{r['teacher']}: указан один час на класс" for row in labor for r in row["candidates"]
                                if r["teacher"] is not None})])
    for (subject, (first, second)), pairs in sorted(group_pairs.items()):
        issue(questions, "group_teacher_order",
              [r["source"] for course in pairs for r in course["candidates"]],
              subject=subject, classes=[row["class_id"] for row in pairs],
              class_hours=sum(row["class_hours"] for row in pairs),
              hours_by_class={row["class_id"]: row["class_hours"] for row in pairs},
              options=[f"Г1={first} / Г2={second}", f"Г1={second} / Г2={first}", "По классам в примечании"])
    report.update(issues=questions, original_issue_count=len(original), resolved_issues=resolved,
                  consolidated_issues=merged_rows+safety, assignments=assignments,
                  confirmed_context={"baseline": report["selected"]["id"], "tariff_unchanged": True,
                                     "split_matrix": matrix, "dynamic_language_rooms": True})
