"""Structural, pedagogical and approval checks before scheduling."""

from collections import Counter
from itertools import pairwise

from .schema import (CONFIRMATIONS, LANGUAGES, MATRIX_SUBJECTS, binding_size, days, fixed_times,
                     occurrences, rationals, split_required)

PROFILE = "atyrau-national-gymnasium"
SCHOOL_DAYS = tuple(f"D{day}" for day in range(1, 6))
SCHOOL_CLASSES = {f"{grade}{suffix}" for grade in range(7, 12) for suffix in "абв"}
ROOM_KINDS = {"home": 15, "gym": 1, "free": 1, "computer": 1, "labor_boys": 1, "labor_girls": 1}
# ҮОЖ 2026-2027 invariant load per class; ЗжТ/ЖК and profile extras are outside the grid.
WEEKLY_LESSONS = {cls: 34 if cls in ("10а", "11а") else 32 if cls.startswith("9") else 31
                  for cls in SCHOOL_CLASSES}


def readiness(data):
    required = set(CONFIRMATIONS)
    if data.rules.split_matrix is not None:
        required.remove("class_sizes")
        if not any(course.delivery == "async" for course in data.curriculum.values()):
            required.remove("group_partitions")
    missing = [key for key in CONFIRMATIONS if key in required and key not in data.confirmations]
    evidence = data.evidence
    if (evidence.kind != "workbooks" or
            not all((evidence.tariff_hash, evidence.timetable_hash, evidence.edition, evidence.approval_record))):
        missing.append("approved_workbook_evidence")
    if data.assumptions:
        missing.append("remove_draft_assumptions")
    for key, resources in (("classes", data.classes), ("teachers", data.teachers), ("rooms", data.rooms)):
        missing.extend(f"{key}.{name}.available" for name, item in resources.items() if item.available is None)
    if data.rules.split_matrix is None:
        missing.extend(f"classes.{name}.size" for name, item in data.classes.items() if item.size is None)
        missing.extend(f"rooms.{name}.pupil_capacity" for name, item in data.rooms.items() if item.pupil_capacity is None)
    else:
        for series_id, series in data.series.items():
            for binding in series.assignments:
                if binding.course not in data.curriculum:
                    continue
                course = data.curriculum[binding.course]
                if course.class_id not in data.classes or (binding.group is not None and binding.group not in course.groups):
                    continue
                candidates = ((data.rooms[binding.room],) if binding.room in data.rooms else
                              (r for r in data.rooms.values() if r.kind in ("free", "home")))
                if any(room.pupil_capacity is not None for room in candidates) and binding_size(data, binding) is None:
                    missing.append(f"series.{series_id}.pupil_occupancy")
                    break
    missing.extend(f"slots.{name}.time" for name, slot in data.slots.items() if None in (slot.start, slot.end))
    for key in ("unsplit_informatics", "pupil_gaps", "doubles", "start_at_first"):
        if getattr(data.rules, key) is None:
            missing.append(f"rules.{key}")
    if not data.rules.norms.source:
        missing.append("rules.norms.source")
    return missing


def block_resources(data, series):
    """A shared PE teacher teaches one block; the gym hosts both classes."""
    teacher_counts = Counter(a.teacher for a in series.assignments)
    if series.joint_pe:
        teacher_counts = Counter({teacher: 1 for teacher in teacher_counts})
    return teacher_counts, Counter(a.room for a in series.assignments if a.room is not None)


def permitted_room(data, course, binding):
    subject = data.subjects[course.subject]
    home = data.classes[course.class_id].home
    first = "g1"
    if data.rules.dynamic_language_rooms and subject.kind in LANGUAGES and binding.group == first:
        return binding.room is None
    if binding.room is None:
        return False
    if subject.kind == "pe":
        return data.rooms[binding.room].kind == "gym"
    if subject.kind == "labor":
        return data.rooms[binding.room].kind == {"boys": "labor_boys", "girls": "labor_girls"}.get(binding.group)
    if subject.kind == "english" and binding.group is not None and binding.group == first:
        return data.rooms[binding.room].kind == "free"
    if subject.kind == "informatics":
        if binding.group is None and data.rules.unsplit_informatics is None:
            return False
        if ((binding.group is not None and binding.group == first) or
                (binding.group is None and data.rules.unsplit_informatics == "computer")):
            return data.rooms[binding.room].kind == "computer"
    if subject.kind in ("ordinary", "special"):
        return binding.room == (course.room_exception or home)
    return binding.room == home


def audit(data):
    errors = []

    def add(code, location, detail):
        errors.append(dict(code=code, location=location, detail=detail))

    calendar = days(data)
    slot_ids = set(data.slots)
    for name, rows in (("slots", data.slots), ("classes", data.classes), ("curriculum", data.curriculum),
                       ("teachers", data.teachers), ("rooms", data.rooms), ("series", data.series)):
        if not rows:
            add("empty", name, "At least one entry is required")

    def slot_list(values, location):
        if values is not None and (len(values) != len(set(values)) or not set(values) <= slot_ids):
            add("slots_reference", location, "Duplicate or unknown slot")

    def limits(item, location, capacity=1):
        if not (item.daily_min.keys() | item.daily_max.keys()) <= calendar.keys():
            add("day_reference", location, "Unknown day in limits")
        for day in calendar:
            if item.daily_min.get(day, 0) > item.daily_max.get(day, capacity*len(calendar[day])):
                add("contradictory_limit", location, day)

    norms = data.rules.norms
    if norms.long_break_min_count and (norms.long_break_minutes is None or not norms.long_break_after):
        add("break_configuration", "rules.norms", "Long-break duration and eligible periods are required")
    if len(set(norms.long_break_after)) != len(norms.long_break_after):
        add("break_configuration", "rules.norms", "Duplicate long-break positions")
    for key in norms.class_limits.keys() | norms.heavy_daily_max.keys():
        if key not in {str(item.grade) for item in data.classes.values()}:
            add("grade_reference", "rules.norms", key)
    for key, item in norms.class_limits.items():
        limits(item, f"rules.norms.class_limits.{key}")
    for day, ids in calendar.items():
        slots = [data.slots[s] for s in ids]
        if [slot.period for slot in slots] != list(range(1, len(ids) + 1)):
            add("period_numbering", day, "Periods must be consecutive from 1")
        long_breaks = 0
        complete_bells = True
        for slot_id, slot in zip(ids, slots):
            if slot.start is None or slot.end is None:
                complete_bells = False
                if (slot.start is None) != (slot.end is None):
                    add("bell_time", slot_id, "Supply both endpoints")
                continue
            if not 0 < slot.end - slot.start <= (norms.max_lesson_minutes or 1440):
                add("lesson_duration", slot_id, "Lesson duration is outside configured limits")
        for previous, current in pairwise(slots):
            if previous.end is None or current.start is None:
                continue
            duration = current.start - previous.end
            if duration < (norms.min_break_minutes or 0):
                add("break_duration", day, f"Break after period {previous.period} is too short")
            if previous.period in norms.long_break_after and duration >= (norms.long_break_minutes or 1):
                long_breaks += 1
        if complete_bells and long_breaks < (norms.long_break_min_count or 0):
            add("long_break", day, "Insufficient qualifying breaks")
    for kind in ("classes", "teachers", "rooms"):
        for key, item in getattr(data, kind).items():
            slot_list(item.available, f"{kind}.{key}.available")
            limits(item.limits, f"{kind}.{key}.limits", item.simultaneous_classes if kind == "rooms" else 1)
    homes = Counter(item.home for item in data.classes.values())
    for key, item in data.classes.items():
        if item.home not in data.rooms or data.rooms[item.home].kind != "home" or homes[item.home] != 1:
            add("home_room", key, "Class must have a unique home room")
    for key, room in data.rooms.items():
        if room.simultaneous_classes != (2 if room.kind == "gym" else 1):
            add("room_concurrency", key, "Gym capacity is 2. Other rooms are exclusive")
    if data.rules.profile == PROFILE:
        if (set(data.classes) != SCHOOL_CLASSES or set(calendar) != set(SCHOOL_DAYS)
                or any(item.grade != int(key[:-1]) for key, item in data.classes.items() if key in SCHOOL_CLASSES)):
            add("school_profile", PROFILE, "Expected the 15 registered classes and grades and five school days")
        if data.mode == "production" or data.rules.dynamic_language_rooms or data.rules.split_matrix is not None:
            expected = {subject: {cls: cls not in ("11а", "11б") for cls in SCHOOL_CLASSES}
                        for subject in MATRIX_SUBJECTS}
            if data.rules.split_matrix != expected or not data.rules.dynamic_language_rooms:
                add("school_split_matrix", PROFILE, "Use the confirmed matrix and dynamic language-room policy")
            lessons = Counter()
            for course in data.curriculum.values():
                lessons[course.class_id] += course.hours
            for cls in sorted(SCHOOL_CLASSES & set(data.classes)):
                if lessons[cls] != WEEKLY_LESSONS[cls]:
                    add("curriculum_plan", cls, f"Expected {WEEKLY_LESSONS[cls]} weekly lessons, got {lessons[cls]}")
        if Counter(room.kind for room in data.rooms.values()) != ROOM_KINDS:
            add("school_rooms", PROFILE, "Expected 15 home rooms and one of each specialized room")
    if data.rules.split_matrix is not None and any(
            key not in MATRIX_SUBJECTS or set(values) != set(data.classes)
            for key, values in data.rules.split_matrix.items()):
        add("split_matrix_reference", "rules.split_matrix", "Every configured subject row must cover all classes")
    if data.rules.dynamic_language_rooms and data.rules.split_matrix is None:
        add("split_matrix_required", "rules.split_matrix", "Dynamic language rooms require explicit subgroup rules")
    async_classes = {course.class_id for course in data.curriculum.values() if course.delivery == "async"}
    try:
        rationals(data.objective.weights)
        rationals(data.objective.day_targets.values())
    except (ValueError, ZeroDivisionError):
        add("objective_fractions", "objective", "Invalid fractions")
    if (set(data.objective.day_targets) != set(calendar) or set(data.objective.period_penalties) != slot_ids
            or len(set(data.objective.priorities)) != len(data.objective.priorities)):
        add("objective_coverage", "objective", "Targets must cover the calendar with unique priorities")
    pairs = Counter((course.class_id, course.subject) for course in data.curriculum.values())
    for key, course in data.curriculum.items():
        slot_list(course.allowed_slots, f"{key}.allowed_slots")
        if set(course.daily_max) - calendar.keys():
            add("day_reference", key, "Unknown course limit day")
        cls = data.classes.get(course.class_id)
        subject = data.subjects.get(course.subject)
        if cls is None or subject is None:
            add("course_reference", key, "Unknown class or subject")
            continue
        if pairs[course.class_id, course.subject] != 1:
            add("duplicate_course", key, "Class and subject pair must be unique")
        if cls.size is None and (data.rules.split_matrix is None or course.class_id in async_classes):
            add("class_size_required", key, "Explicit pupil membership is required for asynchronous tracks")
        split = split_required(data.rules, course.class_id, subject.kind, cls.size)
        if split != (course.delivery != "whole"):
            add("split_policy", key, "Delivery does not match the split rule")
        if split:
            expected = {"boys", "girls"} if subject.kind == "labor" else {"g1", "g2"}
            members = [p for group in course.groups.values() for p in group]
            if (set(course.groups) != expected or
                    (members and (cls.size is None or not all(course.groups.values()) or
                                  Counter(members) != Counter(range(1, cls.size+1)))) or
                    (not members and (course.delivery == "async" or data.rules.split_matrix is None))):
                add("group_partition", key, "Provide required labels and a complete partition when pupil tracks are needed")
        elif course.groups:
            add("group_partition", key, "Whole-class course must have no subgroup")
        if course.room_exception is not None and (subject.kind not in ("ordinary", "special") or
                                                course.room_exception not in data.rooms or
                                                (data.rules.profile == PROFILE and data.rules.dynamic_language_rooms
                                                 and subject.kind == "ordinary" and course.room_exception != cls.home)):
            add("room_exception", key, "Only ordinary or special courses can use an explicit room exception")
    for class_id in data.classes:
        if not any(c.class_id == class_id for c in data.curriculum.values()):
            add("missing_curriculum", class_id, "Class has no approved course")
    required = Counter({(key, group): course.hours for key, course in data.curriculum.items()
                        for group in (course.groups if course.delivery != "whole" else (None,))})
    tariffs = Counter()
    seen_tariffs = set()
    for row in data.tariff:
        key = (row.course, row.group, row.teacher)
        if key in seen_tariffs:
            add("duplicate_tariff", row.course, "Duplicate course/group/teacher assignment")
        seen_tariffs.add(key)
        if (row.course, row.group) not in required or row.teacher not in data.teachers:
            add("tariff_reference", row.course, "Unknown course, group or teacher")
        tariffs[key] += row.hours
    allocated = Counter()
    allocation_by_group = Counter()
    all_blocks = set()
    for series_id, series in data.series.items():
        all_blocks.update(occurrences(series_id, series))
        slot_list(series.allowed_slots, f"{series_id}.allowed_slots")
        bindings = series.assignments
        counts = Counter(a.course for a in bindings)
        teachers, rooms = block_resources(data, series)
        if any(amount > 1 for amount in teachers.values()):
            add("parallel_teacher_conflict", series_id, "A teacher cannot lead simultaneous subgroups")
        if len(counts) > 1 or series.joint_pe:
            valid_joint = (series.joint_pe and len(bindings) == 2 and len(counts) == 2 and len(teachers) == 1
                           and len(rooms) == 1 and all(a.group is None and a.course in data.curriculum and
                           data.curriculum[a.course].subject in data.subjects and
                           data.subjects[data.curriculum[a.course].subject].kind == "pe" for a in bindings))
            if not valid_joint or len({data.curriculum[a.course].class_id for a in bindings}) != 2:
                add("joint_pe", series_id, "Joint PE requires two different classes, one teacher and one gym")
        room_pupils = Counter()
        for course_id in counts:
            course = data.curriculum.get(course_id)
            if course is None:
                add("course_reference", series_id, "Unknown course")
                continue
            found = Counter(a.group for a in bindings if a.course == course_id)
            if (course.delivery == "sync" and found != Counter(course.groups.keys())) or (
                    course.delivery != "sync" and sum(found.values()) != 1):
                add("synchrony", series_id, "Block must contain the configured whole class or complete subgroup set")
        for binding in bindings:
            if (binding.course, binding.group) not in required or binding.teacher not in data.teachers or (binding.room is not None and binding.room not in data.rooms):
                add("binding_reference", series_id, "Unknown course, group, teacher or room")
                continue
            course = data.curriculum[binding.course]
            if course.class_id not in data.classes or course.subject not in data.subjects:
                continue
            if not permitted_room(data, course, binding):
                add("room_policy", series_id, f"{binding.course}/{binding.room}")
            if binding.room is not None:
                room_pupils[binding.room] += binding_size(data, binding) or 0
            allocated[binding.course, binding.group, binding.teacher] += series.count
            allocation_by_group[binding.course, binding.group] += series.count
        for room, total in room_pupils.items():
            item = data.rooms[room]
            if rooms[room] > item.simultaneous_classes:
                add("room_concurrency", series_id, room)
            if item.pupil_capacity is not None and total > item.pupil_capacity:
                add("room_pupil_capacity", series_id, f"{room}: {total} pupils / {item.pupil_capacity}")
    for key in sorted(set(required) | set(allocation_by_group), key=str):
        if required[key] != allocation_by_group[key]:
            add("curriculum_hours", "/".join(map(str, key)), f"Expected {required[key]}, got {allocation_by_group[key]}")
    for key in sorted(set(allocated) | set(tariffs), key=str):
        if allocated[key] != tariffs[key]:
            add("tariff_hours", "/".join(map(str, key)), f"Expected {tariffs[key]}, got {allocated[key]}")
    for block in data.pins.keys() & data.fixed.keys():
        if data.pins[block] != data.fixed[block]:
            add("pin_conflict", block, "A user pin cannot override a school fixed lesson")
    for block, slot in fixed_times(data).items():
        if block not in all_blocks or slot not in slot_ids:
            add("fixed_reference", block, slot)
    seen_preferences = set()
    for item in data.preferences:
        key = (item.teacher, item.slot)
        if item.teacher not in data.teachers or item.slot not in slot_ids or key in seen_preferences:
            add("preference_reference", "preferences", "Unknown or duplicate teacher/slot pair")
        seen_preferences.add(key)
    if len(set(data.evidence.resolved_issue_ids)) != len(data.evidence.resolved_issue_ids):
        add("duplicate_resolution", "evidence.resolved_issue_ids", "Duplicate source review identifier")
    missing = readiness(data)
    if data.mode == "draft" and not data.assumptions:
        add("draft_assumptions", "assumptions", "Describe the conditions of this draft")
    if data.mode == "production":
        for key in missing:
            add("unconfirmed", key, "School confirmation is required")
    return dict(valid=not errors, errors=errors, missing=missing, mode=data.mode,
                class_lessons=sum(c.hours for c in data.curriculum.values()),
                blocks=len(all_blocks), group_and_whole_assignments=sum(allocated.values()))
