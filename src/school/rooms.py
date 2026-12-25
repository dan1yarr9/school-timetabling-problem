"""Static room domains and release checks for complete, concrete timetables."""


def candidates(data, class_id, size, slot):
    home = data.classes[class_id].home
    return [key for key, room in data.rooms.items()
            if key != home and room.kind in ("free", "home")
            and (room.available is None or slot in room.available)
            and (size is None or room.pupil_capacity is None or size <= room.pupil_capacity)]


def owners(data):
    return {item.home: class_id for class_id, item in data.classes.items()}


def released(data, class_tracks, pupil_slots, slot):
    period = data.slots[slot]
    today = {time for track in class_tracks for time in pupil_slots[track]
             if data.slots[time].day == period.day}
    offsite = all(slot in pupil_slots[track] and
                  data.subjects[data.curriculum[pupil_slots[track][slot]].subject].kind in ("pe", "labor")
                  for track in class_tracks)
    finished = bool(today) and all(data.slots[time].period < period.period for time in today)
    return offsite or finished


def match_rooms(domains):
    """Maximum bipartite matching for one slot."""
    users = {}

    def place(block, seen):
        for room in domains[block]:
            if room in seen:
                continue
            seen.add(room)
            if room not in users or place(users[room], seen):
                users[room] = block
                return True
        return False

    for block in sorted(domains, key=lambda key: len(domains[key])):
        place(block, set())
    return {block: room for room, block in users.items()}


def reference_rooms(data, slots):
    from collections import defaultdict
    from .layout import layout

    tracks, blocks = layout(data)
    occupancy, fixed, pending = defaultdict(dict), defaultdict(set), defaultdict(list)
    for block_id, slot in slots.items():
        block = blocks[block_id]
        fixed[slot].update(block.rooms)
        for track, course in block.courses.items():
            occupancy[track][slot] = course
        if block.flexible is not None:
            pending[slot].append(block_id)
    owner_by_room = owners(data)
    selected = {}
    for slot, keys in pending.items():
        domains = {}
        for key in keys:
            domains[key] = [name for name in candidates(data, *blocks[key].flexible, slot)
                            if name not in fixed[slot] and (name not in owner_by_room or released(
                                data, [track for track in tracks if track[0] == owner_by_room[name]], occupancy, slot))]
        selected.update(match_rooms(domains))
    return selected
