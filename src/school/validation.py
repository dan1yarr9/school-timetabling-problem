"""Validate any placement without importing CP-SAT or its constraints."""

from collections import Counter, defaultdict
from itertools import pairwise

from .audit import audit
from .layout import layout
from .rooms import candidates, owners, released
from .schema import days, difficulty, fixed_times
from .workbooks import approval_errors


def bounds(data, class_id):
    item = data.classes[class_id]
    return item.limits, data.rules.norms.class_limits.get(str(item.grade))


def gaps_allowed(data, class_id):
    item = data.classes[class_id]
    return data.rules.pupil_gaps if item.pupil_gaps is None else item.pupil_gaps


def doubles_allowed(data, course_id):
    course = data.curriculum[course_id]
    return data.rules.doubles if course.doubles is None else course.doubles


def validate(data, timetable, source_report=None):
    source = audit(data)
    errors = source["errors"].copy()

    def add(code, location, detail):
        errors.append(dict(code=code, location=location, detail=str(detail)))

    if source["valid"]:
        if data.mode == "production":
            for item in approval_errors(data, source_report):
                add("source_review", "evidence", item)
        validate_placement(data, timetable, add)
    return dict(valid=not errors, approvable=not errors and data.mode == "production", errors=errors,
                missing=source["missing"], mode=data.mode, class_lessons=source["class_lessons"],
                blocks=len(timetable.slots))


def validate_placement(data, timetable, add):
    tracks, blocks = layout(data)
    for key in sorted(blocks.keys()-timetable.slots.keys()):
        add("missing_block", key, "Required block is absent")
    for key in sorted(timetable.slots.keys()-blocks.keys()):
        add("unknown_block", key, "Block has no approved assignments")
    for key, slot in fixed_times(data).items():
        if timetable.slots.get(key) != slot:
            add("fixed_lesson", key, slot)
    for key in timetable.rooms:
        if key not in blocks or blocks[key].flexible is None:
            add("unexpected_room_choice", key, timetable.rooms[key])
    calendar = days(data)
    pupil_slots = defaultdict(dict)
    curriculum_hours = Counter()
    teacher_slots, room_slots, room_pupils = Counter(), Counter(), Counter()

    def check_availability(item, slot, location, code):
        if item.available is not None and slot not in item.available:
            add(code, location, slot)

    for key, slot in timetable.slots.items():
        if slot not in data.slots:
            add("unknown_slot", key, slot)
            continue
        if key not in blocks:
            continue
        block = blocks[key]
        series = data.series[block.series]
        if series.allowed_slots is not None and slot not in series.allowed_slots:
            add("block_availability", key, slot)
        for track, course_id in block.courses.items():
            cls = track[0]
            course = data.curriculum[course_id]
            check_availability(data.classes[cls], slot, cls, "class_availability")
            if course.allowed_slots is not None and slot not in course.allowed_slots:
                add("course_availability", course_id, slot)
            if slot in pupil_slots[track]:
                add("pupil_conflict", cls, slot)
            pupil_slots[track][slot] = course_id
            curriculum_hours[track, course_id] += 1
        for teacher, count in block.teachers.items():
            check_availability(data.teachers[teacher], slot, teacher, "teacher_availability")
            teacher_slots[teacher, slot] += count
        for room, count in block.rooms.items():
            check_availability(data.rooms[room], slot, room, "room_availability")
            room_slots[room, slot] += count
            room_pupils[room, slot] += block.room_pupils[room]
    owner_by_room = owners(data)
    for key, slot in timetable.slots.items():
        if key not in blocks or slot not in data.slots or blocks[key].flexible is None:
            continue
        block = blocks[key]
        name = timetable.rooms.get(key)
        if name not in candidates(data, *block.flexible, slot):
            add("language_room_choice", key, f"{slot}: {name or 'missing room'}")
            continue
        room_slots[name, slot] += 1
        room_pupils[name, slot] += block.flexible[1] or 0
        if name in owner_by_room:
            owner = owner_by_room[name]
            class_tracks = [track for track in tracks if track[0] == owner]
            if not released(data, class_tracks, pupil_slots, slot):
                add("home_not_released", key, f"{slot}: {name} ({owner})")
    for (teacher, slot), count in teacher_slots.items():
        if count > 1:
            add("teacher_conflict", teacher, slot)
    for (room, slot), count in room_slots.items():
        item = data.rooms[room]
        if count > item.simultaneous_classes:
            add("room_conflict", room, f"{slot}: {count}")
        if item.pupil_capacity is not None and room_pupils[room, slot] > item.pupil_capacity:
            add("room_pupil_capacity", room, f"{slot}: {room_pupils[room, slot]}")
    for track in tracks:
        cls, index = track
        label = f"{cls}/{index}"
        occupied = pupil_slots[track]
        for course_id, course in data.curriculum.items():
            if course.class_id == cls and curriculum_hours[track, course_id] != course.hours:
                add("pupil_curriculum_hours", label, f"{course_id}: {curriculum_hours[track, course_id]} / {course.hours}")
        schedule = {day: [occupied[slot] for slot in ids if slot in occupied] for day, ids in calendar.items()}
        for limits in bounds(data, cls):
            if limits is not None:
                verify_limits(limits, {day: len(values) for day, values in schedule.items()}, label, add)
        for day, ids in calendar.items():
            periods = [idx for idx, slot in enumerate(ids) if slot in occupied]
            if periods and data.rules.start_at_first and periods[0] != 0:
                add("start_at_first", label, day)
            if periods and gaps_allowed(data, cls) is False and periods[-1]-periods[0]+1 != len(periods):
                add("pupil_gaps", label, day)
            course_counts = Counter(schedule[day])
            heavy_limit = data.rules.norms.heavy_daily_max.get(str(data.classes[cls].grade))
            if heavy_limit is not None and sum(difficulty(data, key) >= 9 for key in schedule[day]) > heavy_limit:
                add("heavy_daily_limit", label, day)
            for course_id, count in course_counts.items():
                if count > data.curriculum[course_id].daily_max.get(day, len(ids)):
                    add("course_daily_limit", course_id, day)
            for before, after in pairwise(ids):
                course_id = occupied.get(before)
                if course_id and course_id == occupied.get(after) and doubles_allowed(data, course_id) is False:
                    add("double_lesson", course_id, f"{before}/{after}")
    for resources, counts in ((data.teachers, teacher_slots), (data.rooms, room_slots)):
        for name, item in resources.items():
            daily = {day: sum(counts[name, slot] for slot in ids) for day, ids in calendar.items()}
            verify_limits(item.limits, daily, name, add)


def verify_limits(limits, daily, location, add):
    if limits.weekly_max is not None and sum(daily.values()) > limits.weekly_max:
        add("weekly_limit", location, sum(daily.values()))
    for day, count in daily.items():
        if count < limits.daily_min.get(day, 0) or count > limits.daily_max.get(day, count):
            add("daily_limit", location, f"{day}: {count}")
