"""Workbook-specific extraction. Only timetable fields and pseudonymous tariff rows leave the adapter."""

import csv
import re
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from pathlib import Path

from openpyxl import load_workbook

from .audit import SCHOOL_CLASSES
from .schema import Timetable, occurrences

DAY_LABELS = {
    "дүйсенбі": 1, "сейсенбі": 2, "сәрсенбі": 3, "бейсенбі": 4, "жұма": 5,
    "понедельник": 1, "вторник": 2, "среда": 3, "четверг": 4, "пятница": 5,
}
SUBJECTS = {
    "math": ("математика", "матем"),
    "kazakh": ("қазақ тілі", "қазақ т"),
    "russian": ("орыс тілі", "орыс т", "русский язык", "русский", "рус яз", "рус. яз."),
    "english": ("ағылшын тілі", "ағылш", "ағыл"),
    "informatics": ("информатика", "информ", "инфор"),
    "physics": ("физика", "физ"),
    "chemistry": ("химия",),
    "biology": ("биология", "биолог", "биол", "био"),
    "history": ("тарих",),
    "geography": ("география", "геогр"),
    "pe": ("дене шынықтыру", "дене т", "дене"),
    "military": ("аәд", "бәд"),
    "law": ("құқық",),
    "technology": ("көркем еңбек", "көркем ең", "технология", "технолог", "технол", "техн"),
    "safety": ("зжт/жк",),
    "homeroom": ("сынып сағ", "сынып с"),
    "global": ("жаһандық",),
    "abai": ("абай т",),
}
ALIASES = {label: subject for subject, labels in SUBJECTS.items() for label in labels}
YEAR = re.compile(r"(?<!\d)(20\d{2})\s*[-–—]\s*(20\d{2})(?!\d)")
DATE = re.compile(r"(?<!\d)(\d{1,2})[./](\d{1,2})(?:[./]+(20\d{2}))?(?!\d)")
CLASS_PATTERN = re.compile(r"^(7|8|9|10|11)\s*[\"'«]?\s*([абвabc])\s*[\"'»]?$")


def clean(value):
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def class_id(value):
    match = CLASS_PATTERN.fullmatch(clean(value))
    return match[1] + match[2].translate(str.maketrans("abc", "абв")) if match else None


def subject_id(value):
    label = clean(value)
    base = re.sub(r"\s*(?:\([сc]\)| с)$", "", label)
    subject = ALIASES.get(base)
    return (subject + ("_special" if base != label else "")) if subject else None


def issue(issues, code, refs, **detail):
    keys = "|".join(f"{r['workbook']}/{r['sheet']}/{r['cell']}" for r in refs)
    identity = sha256(f"{code}|{keys}|{sorted(detail.items())}".encode()).hexdigest()[:16]
    issues.append(dict(id=identity, code=code, sources=refs, **detail))


def ref(kind, sheet, cell):
    return dict(workbook=kind, sheet=sheet.title, row=cell.row, cell=cell.coordinate)


def workbook_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def revision_metadata(sheet, opening_row, previous):
    headers = []
    for row in sheet.iter_rows(min_row=max(previous, opening_row-10, 1), max_row=opening_row-1):
        for cell in row:
            if isinstance(cell.value, str) and re.search(r"сабақ кестесі|расписание", clean(cell.value)):
                headers.append((cell.value.strip(), ref("timetable", sheet, cell)))
    header, source = headers[-1] if headers else (None, None)
    label = header or sheet.title
    match = YEAR.search(label)
    if match is None or int(match[2]) != int(match[1])+1:
        match = YEAR.search(sheet.title) or match
    years = f"{match[1]}-{match[2]}" if match else None
    match_date = DATE.search(label) or (DATE.search(sheet.title) if header is None else None)
    edition_date = None
    if match_date:
        day, month = int(match_date[1]), int(match_date[2])
        year = int(match_date[3] or (years.split("-")[month < 8] if years else 0))
        try:
            edition_date = date(year, month, day).isoformat()
        except ValueError:
            pass
    quarter_match = re.search(r"([1-4])\s*[-– ]?\s*(?:тоқсан|четверть)", label, re.I)
    if not quarter_match:
        quarter_match = re.search(r"([1-4])\s*[-– ]?\s*(?:тоқсан|четверть)", sheet.title, re.I)
    return dict(header=header, header_source=source, school_year=years, date=edition_date,
                quarter=int(quarter_match[1]) if quarter_match else None)


def schedule_editions(path):
    workbook = load_workbook(path, data_only=True, keep_links=False)
    try:
        editions = []
        for sheet_index, sheet in enumerate(workbook, start=1):
            starts = [row[0].row for row in sheet.iter_rows(min_col=1, max_col=1)
                      if DAY_LABELS.get(clean(row[0].value)) == 1]
            previous = 1
            for start_index, start in enumerate(starts):
                stop = starts[start_index+1] - 1 if start_index+1 < len(starts) else sheet.max_row
                headers = [(r, [(cell.column, class_id(cell.value)) for cell in sheet[r] if class_id(cell.value)])
                           for r in range(max(previous, start-4), start)]
                header_row, columns = max(headers, key=lambda item: len(item[1]), default=(None, []))
                if not columns:
                    previous = start+1
                    continue
                metadata = revision_metadata(sheet, start, previous)
                issues, lessons, slots = [], [], []
                identifiers = [c for _, c in columns]
                if set(identifiers) != SCHOOL_CLASSES or len(identifiers) != len(set(identifiers)):
                    issue(issues, "schedule_classes", [ref("timetable", sheet, sheet.cell(header_row, columns[0][0]))],
                          expected=15, observed=len(set(identifiers)))
                day_starts = [(r, DAY_LABELS[clean(sheet.cell(r, 1).value)]) for r in range(start, stop+1)
                              if clean(sheet.cell(r, 1).value) in DAY_LABELS]
                if [d for _, d in day_starts] != [1, 2, 3, 4, 5]:
                    issue(issues, "schedule_days", [ref("timetable", sheet, sheet.cell(start, 1))])
                for idx, (opening, day) in enumerate(day_starts):
                    if idx+1 < len(day_starts):
                        closing = day_starts[idx+1][0]-1
                    else:
                        length = opening-day_starts[idx-1][0] if idx else 0
                        closing = min(stop, opening+length-1)
                    for row in range(opening, closing+1):
                        period = row-opening+1
                        slot = f"D{day}P{period}"
                        slots.append(slot)
                        period_cell = sheet.cell(row, 2)
                        if period_cell.value != period:
                            issue(issues, "period_number", [ref("timetable", sheet, period_cell)],
                                  slot=slot, expected=period)
                        for column, cls in columns:
                            cell = sheet.cell(row, column)
                            label = clean(cell.value)
                            if not label and cell.value is None:
                                continue
                            source = ref("timetable", sheet, cell)
                            subject = subject_id(cell.value)
                            if not subject:
                                issue(issues, "unknown_timetable_subject", [source], class_id=cls)
                                subject = f"unknown_{cell.coordinate}"
                            lessons.append(dict(class_id=cls, subject=subject, slot=slot, source=source))
                previous = max(start+1, closing+1) if day_starts else start+1
                editions.append(dict(id=f"S{sheet_index}-R{start}", sheet=sheet.title, first_row=start,
                                     classes=identifiers, slots=slots, lessons=lessons, issues=issues, **metadata))
        return editions
    finally:
        workbook.close()


def tariff_rows(path):
    workbook = load_workbook(path, data_only=True, keep_links=False)
    try:
        rows, issues, teachers = [], [], {}
        layout_found = False
        for sheet in workbook:
            headers = [(index, [(c.column, class_id(c.value)) for c in sheet[index] if class_id(c.value)])
                       for index in range(1, min(12, sheet.max_row)+1)
                       if clean(sheet.cell(index, 3).value) in ("пәні", "предмет")]
            for index, columns in headers:
                identifiers = [c for _, c in columns]
                if set(identifiers) != SCHOOL_CLASSES or len(identifiers) != len(set(identifiers)):
                    issue(issues, "tariff_classes", [ref("tariff", sheet, sheet.cell(index, 3))])
                    continue
                layout_found = True
                teacher_spans = {r: (span.coord, sheet.cell(span.min_row, 2)) for span in sheet.merged_cells.ranges
                                 if span.min_col == span.max_col == 2
                                 for r in range(span.min_row+1, span.max_row+1)}
                for number in range(index+1, sheet.max_row+1):
                    teacher_cell, subject_cell = sheet.cell(number, 2), sheet.cell(number, 3)
                    name = clean(teacher_cell.value)
                    subject = subject_id(subject_cell.value)
                    filled = [(sheet.cell(number, col), cls) for col, cls in columns
                              if sheet.cell(number, col).value not in (None, "", 0)]
                    extra = [sheet.cell(number, col) for col in range(19, 23)
                             if sheet.cell(number, col).value not in (None, "", 0)]
                    total = sheet.cell(number, 23)
                    if not (filled or extra or total.value not in (None, "", 0)):
                        if name:
                            issue(issues, "teacher_without_class_hours", [ref("tariff", sheet, teacher_cell)])
                        continue
                    inherited = teacher_spans.get(number)
                    teacher_root = teacher_cell
                    if not name and inherited:
                        teacher_root = inherited[1]
                        name = clean(teacher_root.value)
                    teacher = teachers.setdefault(name, f"T{len(teachers)+1:03}") if name else None
                    if not clean(teacher_cell.value):
                        issue(issues, "missing_teacher", [ref("tariff", sheet, teacher_cell)],
                              affected_cells=[cell.coordinate for cell, _ in filled])
                    if not subject:
                        code = "unknown_tariff_subject" if clean(subject_cell.value) else "missing_subject"
                        issue(issues, code, [ref("tariff", sheet, subject_cell)],
                              affected_cells=[cell.coordinate for cell, _ in filled])
                    if extra:
                        issue(issues, "unallocated_profile_or_extra_hours", [ref("tariff", sheet, c) for c in extra])
                    amounts = [cell.value for cell, _ in filled] + [cell.value for cell in extra]
                    if type(total.value) in (int, float) and all(type(n) in (int, float) for n in amounts):
                        if abs(sum(amounts)-total.value) > 1e-8:
                            issue(issues, "tariff_total_mismatch", [ref("tariff", sheet, total)],
                                  calculated=sum(amounts), declared=total.value)
                    for cell, cls in filled:
                        source = ref("tariff", sheet, cell)
                        hours = cell.value
                        if type(hours) not in (int, float) or not 0 < hours <= 84 or hours != int(hours):
                            issue(issues, "unsupported_tariff_hours", [source], class_id=cls)
                            continue
                        rows.append(dict(class_id=cls, subject=subject, teacher=teacher, hours=int(hours), source=source,
                                         subject_source=ref("tariff", sheet, subject_cell),
                                         subject_missing=not clean(subject_cell.value),
                                         teacher_source=ref("tariff", sheet, teacher_root),
                                         teacher_merge=inherited[0] if teacher_root != teacher_cell else None))
        if not layout_found:
            raise ValueError("No supported tariff layout found")
        return rows, issues
    finally:
        workbook.close()


def reconcile(lessons, rows, issues):
    by_lesson, by_tariff = defaultdict(list), defaultdict(list)
    for lesson in lessons:
        by_lesson[lesson["class_id"], lesson["subject"]].append(lesson["source"])
    for row in rows:
        if row["subject"] is not None:
            by_tariff[row["class_id"], row["subject"]].append(row)
    for cls, subject in sorted(by_lesson.keys() | by_tariff.keys()):
        sessions = by_lesson[cls, subject]
        candidates = by_tariff[cls, subject]
        refs = [row["source"] for row in candidates] + sessions
        details = dict(class_id=cls, subject=subject, class_hours=len(sessions),
                       tariff_hours=[row["hours"] for row in candidates])
        if not candidates:
            issue(issues, "profile_assignment_required" if subject.endswith("_special") else "missing_tariff_assignment",
                  refs, **details)
        elif not sessions:
            issue(issues, "tariff_without_scheduled_course", refs, **details)
        else:
            if len(candidates) > 1:
                issue(issues, "multiple_tariff_rows", refs, **details)
            if any(row["hours"] != len(sessions) for row in candidates):
                issue(issues, "class_tariff_hours_differ", refs, **details)
    return issues


def audit_workbooks(tariff, timetable, edition=None):
    if Path(tariff).resolve() == Path(timetable).resolve():
        raise ValueError("Select two different workbooks")
    editions = schedule_editions(timetable)
    if not editions:
        raise ValueError("No supported schedule grids found")
    rows, issues = tariff_rows(tariff)
    summaries = [dict({k: v for k, v in item.items() if k not in ("slots", "lessons", "issues")},
                      class_lessons=len(item["lessons"]), structural_issues=len(item["issues"])) for item in editions]
    selected = next((item for item in editions if item["id"] == edition), None)
    if edition is not None and selected is None:
        raise ValueError("Unknown schedule edition")
    if selected:
        issues = reconcile(selected["lessons"], rows, issues + selected["issues"])
    report = dict(tariff_hash=workbook_hash(tariff), timetable_hash=workbook_hash(timetable),
                  editions=summaries, selected=selected, rows=rows, issues=issues)
    if selected:
        from .reconciliation import confirmed_reference, review_assignments
        if confirmed_reference(selected):
            review_assignments(report)
            from .baseline import check_baseline
            report["baseline"] = check_baseline(report)
            return report
    recovered_teacher_cells = {(line["source"]["sheet"], f"B{line['source']['row']}")
                               for line in rows if line["teacher_merge"]}
    report["issues"] = [item for item in issues if item["code"] != "missing_teacher" or
                        any((source["sheet"], source["cell"]) not in recovered_teacher_cells
                            for source in item["sources"])]
    return report


def approval_errors(data, report):
    evidence = data.evidence
    if (report is None or not report.get("selected") or
            (evidence.tariff_hash, evidence.timetable_hash, evidence.edition) !=
            (report["tariff_hash"], report["timetable_hash"], report["selected"]["id"])):
        return ["Workbook audit must match the approved file fingerprints and edition"]
    problems = set(item["id"] for item in report["issues"])
    selected = report["selected"]
    from .reconciliation import confirmed_reference
    if data.rules.profile == "atyrau-national-gymnasium" and not confirmed_reference(selected) and (
            selected["school_year"], selected["quarter"]) != ("2026-2027", 2):
        problems.add("confirm-reference-edition")
    approved_plan = Counter({(c.class_id, c.subject): c.hours for c in data.curriculum.values()})
    source_plan = Counter((row["class_id"], row["subject"]) for row in selected["lessons"])
    if approved_plan != source_plan:
        problems.add("confirm-curriculum-deviations")
    approved_tariff = Counter()
    for tariff in data.tariff:
        course = data.curriculum[tariff.course]
        approved_tariff[course.class_id, course.subject, tariff.teacher] += tariff.hours
    source_tariff = Counter()
    for row in report["rows"]:
        if row["subject"] is not None and row["teacher"] is not None:
            source_tariff[row["class_id"], row["subject"], row["teacher"]] += row["hours"]
    if approved_tariff != source_tariff:
        problems.add("confirm-tariff-deviations")
    return sorted(problems.difference(evidence.resolved_issue_ids))


def read_historical(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return [dict(class_id=row["class_id"], subject=subject_id(row["label"]) or row["subject"],
                     slot=row["day"]+row["period"]) for row in csv.DictReader(stream)]


def reference_timetable(data, lessons):
    """Map an explicitly selected grid to unambiguous whole/synchronous block occurrences."""
    slots = defaultdict(set)
    for row in lessons:
        slots[row["class_id"], row["subject"]].add(row["slot"])
    candidates = {}
    for series_id, series in data.series.items():
        courses = {a.course for a in series.assignments}
        if any(data.curriculum[c].delivery == "async" for c in courses):
            continue
        candidates[series_id] = set.intersection(*(slots[data.curriculum[c].class_id, data.curriculum[c].subject]
                                                   for c in courses)) & data.slots.keys()
    used = defaultdict(set)
    placed = {}
    for series_id in sorted(candidates, key=lambda key: not data.series[key].joint_pe):
        series = data.series[series_id]
        courses = {a.course for a in series.assignments}
        possible = candidates[series_id].difference(*(used[c] for c in courses))
        if len(possible) != series.count:
            continue
        blocks = occurrences(series_id, series)
        for block, slot in zip(blocks, sorted(possible, key=lambda s: (data.slots[s].day, data.slots[s].period))):
            placed[block] = slot
            for course in courses:
                used[course].add(slot)
    from .rooms import reference_rooms
    return Timetable(slots=placed, rooms=reference_rooms(data, placed) if data.rules.dynamic_language_rooms else {})
