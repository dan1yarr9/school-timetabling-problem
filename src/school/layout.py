"""Derive pupil tracks from approved anonymous subgroup membership."""

from collections import defaultdict
from dataclasses import dataclass

from .audit import block_resources
from .schema import binding_size, difficulty, occurrences, pupils


@dataclass
class Block:
    series: str
    courses: dict
    teachers: dict
    rooms: dict
    room_pupils: dict
    flexible: tuple[str, int | None] | None


def layout(data):
    track_members = {}
    pupil_track = {}
    for cls, item in data.classes.items():
        async_groups = [set(members) for course in data.curriculum.values()
                        if course.class_id == cls and course.delivery == "async"
                        for members in course.groups.values()]
        groups = defaultdict(list)
        for person in range(1, (item.size or 1) + 1):
            groups[tuple(person in group for group in async_groups)].append(person)
        for index, members in enumerate(groups.values(), start=1):
            track = (cls, index)
            track_members[track] = members
            pupil_track.update({(cls, person): track for person in members})
    blocks = {}
    for series_id, series in data.series.items():
        courses = {}
        room_pupils = defaultdict(int)
        flexible = None
        for binding in series.assignments:
            course = data.curriculum[binding.course]
            if course.delivery == "async":
                tracks = {pupil_track[course.class_id, person] for person in pupils(data, binding)}
            else:
                tracks = {track for track in track_members if track[0] == course.class_id}
            for track in tracks:
                courses[track] = binding.course
            if binding.room is None:
                flexible = (course.class_id, binding_size(data, binding))
            else:
                room_pupils[binding.room] += binding_size(data, binding) or 0
        teachers, rooms = block_resources(data, series)
        block = Block(series_id, courses, teachers, rooms, dict(room_pupils), flexible)
        blocks.update(dict.fromkeys(occurrences(series_id, series), block))
    return track_members, blocks


def metric_input(data, tracks, calendar):
    curriculum = {}
    for cls, index in tracks:
        curriculum[f"{cls}/{index}"] = {
            key: {"h": course.hours, "L": difficulty(data, key)}
            for key, course in data.curriculum.items() if course.class_id == cls}
    return dict(curriculum=curriculum, days=calendar, K=data.objective.day_targets,
                M={f"{data.slots[slot].day}:{slot}": p for slot, p in data.objective.period_penalties.items()},
                weights=data.objective.weights)
