"""Report exact research metrics and absolute operational measures."""

from collections import defaultdict
from fractions import Fraction

from metrics import evaluate

from .layout import layout, metric_input
from .schema import days, difficulty


def measure(data, timetable, reference=None):
    tracks, blocks = layout(data)
    if set(timetable.slots) != set(blocks) or set(timetable.slots.values()) - data.slots.keys():
        return None
    calendar = days(data)
    rows = []
    occupied = defaultdict(set)
    teachers = defaultdict(set)
    daily_load = defaultdict(int)
    for block_id, slot in timetable.slots.items():
        day = data.slots[slot].day
        block = blocks[block_id]
        for track, course_id in block.courses.items():
            if slot in occupied[track]:
                return None
            rows.append({"class": f"{track[0]}/{track[1]}", "subject": course_id, "day": day, "period": slot})
            occupied[track].add(slot)
            daily_load[track, day] += difficulty(data, course_id)
        for teacher in block.teachers:
            teachers[teacher].add(slot)
    metric_data = metric_input(data, tracks, calendar)
    if not any(course["L"] for curr in metric_data["curriculum"].values() for course in curr.values()):
        return None
    result = evaluate(metric_data, rows)
    result["AD"] = result["D"]

    def gaps(by_entity):
        total = 0
        for used in by_entity.values():
            for slots in calendar.values():
                positions = [i for i, slot in enumerate(slots) if slot in used]
                if positions:
                    total += positions[-1] - positions[0] + 1 - len(positions)
        return total

    peak_by_track = {track: max(daily_load[track, day] for day in calendar) for track in tracks}
    peak_by_class = {cls: max(peak for track, peak in peak_by_track.items() if track[0] == cls)
                     for cls in data.classes}
    penalty = sum(item.penalty for item in data.preferences if item.slot in teachers[item.teacher])
    result.update(peak=max(peak_by_track.values()), fairness=max(peak_by_class.values())-min(peak_by_class.values()),
                  teacher_gaps=gaps(teachers), pupil_gaps=gaps(occupied), preferences=penalty,
                  changes=sum(timetable.slots.get(key) != slot for key, slot in reference.slots.items()
                              if key in blocks) if reference else None,
                  comparison_blocks=len(reference.slots.keys() & blocks.keys()) if reference else 0,
                  daily_load={f"{cls}/{index}": {day: daily_load[(cls, index), day] for day in calendar}
                              for cls, index in tracks}, class_peaks=peak_by_class)
    result["F_decimal"] = float(Fraction(result["F"]))
    return result
