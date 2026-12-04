"""Inspect the unchanged source grid under the confirmed physical-room rules."""

from collections import Counter, defaultdict

from .rooms import match_rooms

LANGUAGES = ("english", "russian")


def check_baseline(report):
    selected = report["selected"]
    lessons = selected["lessons"]
    matrix = report["confirmed_context"]["split_matrix"]
    classes = selected["classes"]
    by_slot = defaultdict(dict)
    by_day = defaultdict(list)
    for lesson in lessons:
        slot = lesson["slot"]
        by_slot[slot][lesson["class_id"]] = lesson
        day, period = slot.split("P")
        by_day[lesson["class_id"], day].append(int(period))

    courses = {(row["class_id"], row["subject"]): row for row in report["assignments"]}
    weeks, observed_peaks = Counter(), Counter()
    rows, conflicts = [], []
    for slot in selected["slots"]:
        today = by_slot[slot]
        day, raw_period = slot.split("P")
        period = int(raw_period)
        release = {}
        for cls in classes:
            lesson = today.get(cls)
            if lesson and lesson["subject"] in ("pe", "technology"):
                release[cls] = lesson["subject"]
            elif (prior := by_day[cls, day]) and max(prior) < period:
                release[cls] = "finished"
        pending = [lesson for cls, lesson in today.items()
                   if lesson["subject"] in LANGUAGES and matrix[lesson["subject"]][cls]]
        domains = {lesson["class_id"]: ["free", *(f"home-{cls}" for cls in release if cls != lesson["class_id"])]
                   for lesson in pending}
        chosen = match_rooms(domains)
        room_counts = Counter()
        assignments = defaultdict(list)
        for cls, lesson in today.items():
            subject = lesson["subject"]
            if subject == "informatics":
                room_counts["computer_required" if matrix[subject][cls] else "computer_if_unsplit"] += 1
            if subject == "technology":
                room_counts.update(("labor_boys", "labor_girls"))
            if subject == "pe":
                room_counts["gym"] += 1
            course = courses[cls, subject]
            if course["state"] in ("confirmed", "restored"):
                for teacher in course["candidates"]:
                    assignments[teacher["teacher"]].append(
                        dict(class_id=cls, subject=subject, source=lesson["source"], tariff=teacher["source"]))
        teacher_conflicts = [dict(resource=teacher, lessons=details,
                                 conditional_on_synchrony=any(courses[row["class_id"], row["subject"]]
                                                             ["expected_teachers"] > 1 for row in details))
                             for teacher, details in assignments.items() if len(details) > 1]
        insufficient = len(chosen) < len(pending)
        specialized = {room: room_counts[room] for room in ("computer_required", "gym", "labor_boys", "labor_girls")
                       if room_counts[room] > (2 if room == "gym" else 1)}
        optional_it = (room_counts["computer_required"] <= 1 and
                       room_counts["computer_required"] + room_counts["computer_if_unsplit"] > 1)
        record = dict(slot=slot, day=int(day[1:]), period=period, occupied_classes=len(today), released_homes=release,
                      language=[lesson | {"placed_room": chosen.get(lesson["class_id"])} for lesson in pending],
                      language_matching=len(chosen), language_capacity=len(release)+1, specialized=dict(room_counts),
                      specialized_conflicts=specialized, computer_conflict_if_unsplit_uses_lab=optional_it,
                      teacher_conflicts=teacher_conflicts)
        rows.append(record)
        if insufficient or specialized or teacher_conflicts:
            conflicts.append(record)
        weeks.update(room_counts)
        weeks["language"] += len(pending)
        for lesson in pending:
            weeks[lesson["subject"]+"_additional_room"] += 1
        weeks["perfect_language_matches"] += len(chosen)
        weeks["released_homes_at_baseline"] += len(release)
        for room, count in room_counts.items():
            observed_peaks[room] = max(observed_peaks[room], count)

    total_slots = len(selected["slots"])
    teacher_hours = Counter()
    seen = set()
    duplicate = []
    for line in report["rows"]:
        identity = line["class_id"], line["subject"], line["teacher"]
        if identity in seen and line["teacher"] is not None:
            duplicate.append({"class_id": identity[0], "subject": identity[1], "source": line["source"]})
        seen.add(identity)
        if line["teacher"] is not None:
            teacher_hours[line["teacher"]] += line["hours"]
    occupied_cells = len(lessons)
    necessary = dict(weeks, slots=total_slots, classes=len(classes), class_lessons=occupied_cells,
                     free_room_capacity=total_slots,
                     unused_class_slots=len(classes)*total_slots-occupied_cells,
                     gym_class_capacity=2*total_slots, specialized_capacity=total_slots,
                     relaxed_upper_language_capacity=total_slots + len(classes)*total_slots-occupied_cells
                     + weeks["gym"] + weeks["labor_boys"],
                     maximum_documented_teacher_hours=max(teacher_hours.values(), default=0),
                     teachers_over_grid=[teacher for teacher, hours in teacher_hours.items() if hours > total_slots],
                     duplicate_teacher_course_rows=duplicate, teacher_hours=dict(teacher_hours),
                     observed_specialized_peaks=dict(observed_peaks),
                     per_class_hours=dict(Counter(lesson["class_id"] for lesson in lessons)),
                     incomplete_course_counts=dict(Counter(a["state"] for a in report["assignments"])),
                     note="Weekly ceilings are necessary only. Baseline room matching assumes simultaneous groups, "
                          "full resource availability and no per-room pupil limit.")
    unconditional = sum(not item["conditional_on_synchrony"] for row in conflicts for item in row["teacher_conflicts"])
    return dict(edition=selected["id"], date=selected["date"], rooms_unmatched=weeks["language"]-weeks["perfect_language_matches"],
                status="INVALID_DOCUMENTED_TEACHER_CONFLICTS" if unconditional else "NOT_RECONSTRUCTED",
                unconditional_teacher_conflicts=unconditional,
                conditional_teacher_conflicts=sum(len(row["teacher_conflicts"]) for row in conflicts)-unconditional,
                necessary_checks=necessary, conflicts=conflicts,
                computer_conditional_slots=[row["slot"] for row in rows if row["computer_conflict_if_unsplit_uses_lab"]],
                focus=[row for row in rows if row["slot"] in ("D2P5", "D3P7")],
                slots=rows)
