"""Prepare a human review template or an explicitly synthetic historical scenario."""

from collections import Counter, defaultdict
from pathlib import Path
import re

from config import read, score

from .schema import School
from .workbooks import read_historical, reference_timetable

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "config/school/atyrau-v2.json"
HISTORICAL = ROOT / "docs/pilot/schedule.csv"
LABOR_UNKNOWN = "labor-boys-unknown"
SUBJECTS = {
    "math": ("ordinary", "Математика", "Математика", "math", "kk"),
    "kazakh": ("ordinary", "Казахский язык", "Қазақ тілі", "kazakh_language", "kk"),
    "russian": ("russian", "Русский язык", "Орыс тілі", "russian_language", "ru"),
    "english": ("english", "Английский язык", "Ағылшын тілі", "foreign_language", "foreign"),
    "informatics": ("informatics", "Информатика", "Информатика", "informatics", "kk"),
    "physics": ("ordinary", "Физика", "Физика", "physics", "kk"),
    "chemistry": ("ordinary", "Химия", "Химия", "chemistry", "kk"),
    "biology": ("ordinary", "Биология", "Биология", "biology", "kk"),
    "history": ("ordinary", "История", "Тарих", "history", "kk"),
    "geography": ("ordinary", "География", "География", "geography", "kk"),
    "pe": ("pe", "Физкультура", "Дене шынықтыру", "physical_education", "kk"),
    "military": ("special", "Начальная военная подготовка", "Алғашқы әскери дайындық", "initial_military", "kk"),
    "law": ("ordinary", "Основы права", "Құқық негіздері", "human_society_law", "kk"),
    "technology": ("labor", "Художественный труд", "Көркем еңбек", "technology", "kk"),
    "safety": ("special", "ЗжТ/ЖК", "ЗжТ/ЖК", "human_society_law", "kk"),
    "homeroom": ("special", "Классный час", "Сынып сағаты", None, None),
    "global": ("special", "Глобальные компетенции", "Жаһандық құзыреттер", None, None),
    "abai": ("special", "Абаеведение", "Абайтану", None, None),
}


def dimensions(lessons, profile, slots=None):
    slots = slots or {row["slot"] for row in lessons}
    order = sorted((int(match[1]), int(match[2]), slot) for slot in slots
                   if (match := re.fullmatch(r"D(\d+)P(\d+)", slot)))
    timetable = {slot: dict(day=f"D{day}", period=period, start=None, end=None) for day, period, slot in order}
    objective = profile["objective"]
    weights = objective["period_penalties"]
    objective = dict(objective, period_penalties={slot: weights[period-1] if period <= len(weights) else 0
                                                 for _, period, slot in order})
    return timetable, objective


def grid_lessons(lessons, profile):
    """Keep the approved weekly grid: ЗжТ/ЖК and profile or olympiad extras run outside it."""
    excluded = set(profile["curriculum_plan"]["off_grid_subjects"])
    return [row for row in lessons if row["subject"] not in excluded]


def plan_deviations(counts, profile):
    """Per-class lesson totals that differ from the school curriculum plan."""
    totals = Counter()
    for (cls, _), hours in counts.items():
        totals[cls] += hours
    expected = profile["curriculum_plan"]["weekly_lessons"]
    return {cls: (totals[cls], hours) for cls, hours in expected.items() if totals[cls] != hours}


def subject_definition(subject, synthetic=False):
    base = subject.removesuffix("_special")
    kind, ru, kk, category, language = SUBJECTS.get(base, ("special", subject, subject, None, None))
    if base != subject:
        kind, ru, kk = "special", f"{ru} (профиль)", f"{kk} (бейіндік)"
    return dict(kind=kind, ru=ru, kk=kk,
                difficulty=score(category, "kk", language) if category and (synthetic or base != "safety") else None)


def review_template(report, legacy=False):
    selected = report["selected"]
    if selected is None:
        raise ValueError("Select an edition before creating a review template")
    profile = read(PROFILE)
    lessons = selected["lessons"] if legacy else grid_lessons(selected["lessons"], profile)
    counts = Counter((row["class_id"], row["subject"]) for row in lessons)
    slots, objective = dimensions(lessons, profile, selected["slots"])
    classes = {cls: dict(grade=int(cls[:-1]), size=None, home=f"home-{cls}", available=None)
               for cls in profile["class_ids"]}
    rooms = {item["home"]: dict(kind="home", available=None, pupil_capacity=None) for item in classes.values()}
    rooms.update({room: dict(kind=kind, available=None, pupil_capacity=None,
                             simultaneous_classes=profile["classes_per_gym_slot"] if kind == "gym" else 1)
                  for room, kind in profile["specialized_rooms"].items()})
    matrix = None if legacy else profile["split_matrix"]
    subjects = {s: subject_definition(s) for s in sorted({s for _, s in counts})}
    curriculum = {}
    for (cls, subject), hours in sorted(counts.items()):
        kind = subjects[subject]["kind"]
        split = kind == "labor" or (matrix or {}).get(kind, {}).get(cls, False)
        groups = ["boys", "girls"] if kind == "labor" else ["g1", "g2"]
        curriculum[f"{cls}-{subject}"] = dict(class_id=cls, subject=subject, hours=hours,
                                            delivery=None if split else "whole", allowed_slots=None,
                                            groups=dict.fromkeys(groups, []) if split else {})
    draft = dict(schema_version="school-v2", mode="production", assumptions=[],
                 confirmations={"source_revision": "School confirmed second-quarter use of S6-R144"}
                 if report.get("confirmed_context") else {},
                 evidence=dict(kind="workbooks", tariff_hash=report["tariff_hash"], timetable_hash=report["timetable_hash"],
                               edition=selected["id"], approval_record=None, resolved_issue_ids=[]),
                 classes=classes, rooms=rooms, slots=slots, subjects=subjects, curriculum=curriculum,
                 teachers={teacher: dict(available=None) for teacher in sorted({row["teacher"] for row in report["rows"]
                                                                                if row["teacher"] is not None})},
                 tariff=[], series={}, fixed={}, preferences=[], objective=objective,
                 rules={key: profile[key] for key in ("profile", "unsplit_informatics", "pupil_gaps",
                                                      "doubles", "start_at_first", "norms")} |
                 {"split_threshold": 24 if legacy else None, "split_matrix": matrix,
                  "dynamic_language_rooms": not legacy})
    candidates = defaultdict(list)
    for source in report["rows"]:
        candidates[source["class_id"], source["subject"]].append(source)
    for key, course in draft["curriculum"].items():
        if course["delivery"] != "whole":
            continue
        rows = candidates[course["class_id"], course["subject"]]
        if len(rows) != 1 or rows[0]["teacher"] is None or rows[0]["hours"] != course["hours"]:
            continue
        teacher = rows[0]["teacher"]
        kind = draft["subjects"][course["subject"]]["kind"]
        draft["tariff"].append(dict(course=key, group=None, teacher=teacher, hours=course["hours"]))
        if kind == "informatics" and draft["rules"]["unsplit_informatics"] is None:
            continue
        room = "gym" if kind == "pe" else classes[course["class_id"]]["home"]
        draft["series"][key] = dict(count=course["hours"], assignments=[
            dict(course=key, group=None, teacher=teacher, room=room)])
    return draft


def tariff_teachers(source):
    """Teachers the reconciled tariff assigns without guessing, keyed by (class, subject).

    The order within a pair is arbitrary: synchronous groups keep both teachers busy either way.
    """
    return {(item["class_id"], item["subject"]): sorted(row["teacher"] for row in item["candidates"])
            for item in (source or {}).get("assignments", ()) if item["state"] in ("confirmed", "restored")}


def aggregate_teachers(source, counts, decisions):
    """Teachers recovered from tariff rows that bundle courses, plus explicit school decisions.

    A tariff `тарих` row covers Kazakh history, world history and law. When a class's history and law
    lessons together equal that single row, its teacher takes both courses. A single labor row whose
    hours equal the class's labor lessons names the teacher of one group; the other group's teacher stays
    an explicit unknown. Decisions pick one tariff row for a course by its teacher cell and cite their evidence.
    """
    rows = {(item["class_id"], item["subject"]): [r for r in item["candidates"] if r["teacher"] is not None]
            for item in (source or {}).get("assignments", ())}
    result = {}
    for (cls, subject), hours in counts.items():
        candidates = rows.get((cls, subject), [])
        if subject == "law" and not rows.get((cls, "law")):
            history = rows.get((cls, "history"), [])
            if len(history) == 1 and history[0]["hours"] == hours + counts.get((cls, "history"), 0):
                result[cls, "history"] = result[cls, "law"] = [history[0]["teacher"]]
        elif subject == "technology" and len(candidates) == 1 and candidates[0]["hours"] == hours:
            result[cls, subject] = [LABOR_UNKNOWN, candidates[0]["teacher"]]
    for key, decision in (decisions or {}).items():
        cls, subject = key.split("-", 1)
        chosen = [r["teacher"] for r in rows.get((cls, subject), [])
                  if r["teacher_source"]["cell"] == decision["tariff_teacher_cell"]]
        if (cls, subject) in counts and len(chosen) == 1:
            result[cls, subject] = chosen
    return result


def synthetic(historical=HISTORICAL, *, legacy=False, source=None):
    profile = read(PROFILE)
    lessons = source["selected"]["lessons"] if source is not None else read_historical(historical)
    # Slots come from the full grid, so removing off-grid lessons never removes a period.
    slots, objective = dimensions(lessons, profile)
    if not legacy:
        lessons = grid_lessons(lessons, profile)
    counts = Counter((row["class_id"], row["subject"]) for row in lessons)
    if not legacy and (deviations := plan_deviations(counts, profile)):
        raise ValueError("Class lessons differ from the curriculum plan (got, expected): " +
                         ", ".join(f"{cls} {got}/{want}" for cls, (got, want) in sorted(deviations.items())))
    report = dict(selected=dict(lessons=lessons, slots=list(slots), id=None),
                  tariff_hash=None, timetable_hash=None, rows=[])
    raw = review_template(report, legacy=legacy)
    for item in slots.values():
        item.update(start=480+50*(item["period"]-1), end=525+50*(item["period"]-1))
    raw.update(mode="draft", slots=slots, objective=objective,
               evidence=dict(kind="synthetic" if source else "historical_csv"),
               assumptions=["Historical class/week counts only. All teachers, capacities, enrollment and constraints are synthetic.",
                            "Synthetic group membership, availability, lesson times and room use have no approval.",
                            "Difficulty mapping includes the pilot assumption for ЗжТ/ЖК."])
    if not legacy:
        raw["assumptions"] = [
            "Actual baseline class periods and confirmed split/room rules. All teacher identities and assignments in this run are synthetic.",
            "Curriculum follows the ҮОЖ 2026-2027 invariant load: 31 lessons in grades 7–8, 32 in grade 9, 34 in 10а/11а and 31 in other classes. ЗжТ/ЖК and profile or olympiad hours are outside the grid.",
            "Assumed synchronous groups, all resources available, physical pupil capacity unchecked, no fixed or profile slots.",
            "Assumed no student gaps, start in period 1, at least 6 lessons per day, doubles allowed, and grade 11 unsplit IT in the computer room.",
            "Bell times and difficulty scale are experimental. Regulatory limits are pending.",
        ]
    raw["rules"].update(unsplit_informatics="computer", pupil_gaps=False, doubles=True, start_at_first=True)
    for index, cls in enumerate(profile["class_ids"]):
        raw["classes"][cls].update(size=(24 if index % 3 == 2 else 23) if legacy else None, available=list(slots))
        raw["classes"][cls]["limits"] = dict(daily_min={day: 6 for day in profile["days"]})
    for name, item in raw["rooms"].items():
        item.update(pupil_capacity=(60 if name == "gym" else 30) if legacy else None, available=list(slots))
    for subject in raw["subjects"]:
        raw["subjects"][subject] = subject_definition(subject, synthetic=True)
        if raw["subjects"][subject]["difficulty"] is None:
            raise ValueError(f"No synthetic score for historical subject {subject}")
    known = {} if legacy else tariff_teachers(source) | aggregate_teachers(
        source, counts, profile.get("teacher_decisions"))
    tariff_hours = 0
    for (cls, subject), hours in sorted(counts.items()):
        key = f"{cls}-{subject}"
        size = raw["classes"][cls]["size"]
        kind = raw["subjects"][subject]["kind"]
        home = raw["classes"][cls]["home"]
        index = profile["class_ids"].index(cls)
        groups = {}
        split = (kind in ("english", "informatics") and size >= 24) if legacy else profile["split_matrix"].get(kind, {}).get(cls, False)
        if kind == "labor" or split:
            first, second = ("boys", "girls") if kind == "labor" else ("g1", "g2")
            groups = ({first: list(range(1, size//2+1)), second: list(range(size//2+1, size+1))}
                      if legacy else {first: [], second: []})
            rooms = {"boys": "labor_boys", "girls": "labor_girls",
                     "g1": "computer" if kind == "informatics" else "free" if legacy else None, "g2": home}
        else:
            rooms = {None: {"pe": "gym", "informatics": "computer"}.get(kind, home)}
        raw["curriculum"][key].update(delivery="sync" if groups else "whole", groups=groups)
        assignments = []
        members = list(groups or [None])
        teachers = known.get((cls, subject))
        if teachers:
            tariff_hours += hours*sum(teacher != LABOR_UNKNOWN for teacher in teachers)
        else:
            teachers = [f"{subject}-{index%5}-{group or 'all'}" for group in members]
        for group, teacher in zip(members, teachers, strict=True):
            raw["teachers"][teacher] = dict(available=list(slots))
            raw["tariff"].append(dict(course=key, group=group, teacher=teacher, hours=hours))
            assignments.append(dict(course=key, group=group, teacher=teacher, room=rooms[group]))
        raw["series"][key] = dict(count=hours, assignments=assignments)
    if tariff_hours:
        total = sum(row["hours"] for row in raw["tariff"])
        raw["assumptions"][0] = (
            "Actual baseline class periods and confirmed split/room rules. "
            f"Teachers come from the tariff for {tariff_hours} of {total} teaching hours and are synthetic "
            f"placeholders for the other {total-tariff_hours}. Group order within a tariff pair is arbitrary.")
        raw["assumptions"].insert(1, "A tariff history row covers Kazakh history, world history and law. "
                                     "The second labor group has one unknown teacher.")
    data = School.model_validate(raw)
    return data, reference_timetable(data, lessons)
