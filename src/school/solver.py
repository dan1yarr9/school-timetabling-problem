"""Sparse global CP-SAT with time decisions and fixed resource assignments."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import pairwise
import logging
from math import isfinite
from time import perf_counter

from ortools.sat.python import cp_model

from metrics import scaling, totals

from .audit import audit
from .layout import layout, metric_input
from .measure import measure
from .rooms import candidates, owners, reference_rooms
from .schema import Timetable, days, difficulty, fixed_times
from .validation import bounds, doubles_allowed, gaps_allowed, validate
from .workbooks import approval_errors

LOG = logging.getLogger("school.search")
# Share of the search budget for the cognitive-load index; the rest goes to the priorities.
PRIMARY_SHARE = 0.6


def interchangeable_rooms(data):
    """Aggregate only a uniform pool with no unrelated use or per-room limits."""
    pool = {key for key, item in data.rooms.items() if item.kind in ("home", "free")}
    home_owners = owners(data)
    return (data.rules.dynamic_language_rooms and pool and
            all(data.rooms[key].pupil_capacity is None
                and data.rooms[key].limits == type(data.rooms[key].limits)()
                and (data.rooms[key].available is None or set(data.rooms[key].available) == set(data.slots))
                for key in pool)
            and all(binding.room not in pool or
                    home_owners.get(binding.room) == data.curriculum[binding.course].class_id
                    for series in data.series.values() for binding in series.assignments))


def build(data, reference=None):
    started = perf_counter()
    model = cp_model.CpModel()
    calendar = days(data)
    slot_order = data.slots.keys()
    tracks, blocks = layout(data)
    cells, counts, partition, ordered = {}, {}, defaultdict(list), [item for day in calendar.values() for item in day]
    pupil, teacher, room, room_people = (defaultdict(list) for _ in range(4))
    subjects, offsite, guests = (defaultdict(list) for _ in range(3))
    room_choices = {}
    owner_by_room = owners(data)
    aggregate_rooms = bool(interchangeable_rooms(data))
    language_demand = defaultdict(list)
    diagnostics = []
    variable_id = 0
    references = reference.slots if reference else {}
    fixed_slots = fixed_times(data)

    def boolean():
        nonlocal variable_id
        variable_id += 1
        return model.new_bool_var(f"x{variable_id}")

    def slots_for(block):
        values = set(slot_order)
        series = data.series[block.series]
        if series.allowed_slots is not None:
            values.intersection_update(series.allowed_slots)
        for track, course in block.courses.items():
            for available in (data.classes[track[0]].available, data.curriculum[course].allowed_slots):
                if available is not None:
                    values.intersection_update(available)
        for selection, resources in ((block.teachers, data.teachers), (block.rooms, data.rooms)):
            for resource in selection:
                if resources[resource].available is not None:
                    values.intersection_update(resources[resource].available)
        return values

    def add_limit(expression, lower=None, upper=None):
        if lower is not None:
            model.add(expression >= lower)
        if upper is not None:
            model.add(expression <= upper)

    def apply_limits(daily, limits):
        for day in limits.daily_min.keys() | limits.daily_max.keys():
            add_limit(daily[day], limits.daily_min.get(day), limits.daily_max.get(day))
        if limits.weekly_max is not None:
            add_limit(sum(daily.values()), upper=limits.weekly_max)

    for key, block in blocks.items():
        partition[key if key in fixed_slots else block.series].append(key)
    kept = []
    comparable = len(blocks.keys() & references.keys())
    for decision, block_ids in partition.items():
        block = blocks[block_ids[0]]
        counts[decision] = len(block_ids)
        available = slots_for(block)
        fixed = fixed_slots.get(decision)
        if fixed is not None:
            available.intersection_update([fixed])
        if len(available) < counts[decision]:
            diagnostics.append(f"{decision}: needs {counts[decision]} slots with only {len(available)} eligible")
        options = {}
        targets = {references[key] for key in block_ids if key in references}
        for slot in ordered:
            if slot not in available:
                continue
            if block.flexible is not None:
                eligible_rooms = candidates(data, *block.flexible, slot)
                if not eligible_rooms:
                    continue
            selected = boolean()
            options[slot] = selected
            if block.flexible is not None and aggregate_rooms:
                language_demand[slot].append(selected)
            elif block.flexible is not None:
                choices = {name: boolean() for name in eligible_rooms}
                room_choices[decision, slot] = choices
                model.add(sum(choices.values()) == selected)
                for name, y in choices.items():
                    room[name, slot].append(y)
                    if name in owner_by_room:
                        guests[name, slot].append(y)
            if slot in targets:
                kept.append(selected)
            for track, course in block.courses.items():
                pupil[track, slot].append(selected)
                subjects[track, course, slot].append(selected)
                if data.rules.dynamic_language_rooms:
                    subject = data.subjects[data.curriculum[course].subject]
                    if subject.kind in ("pe", "labor"):
                        offsite[track, slot].append(selected)
            for label, count in block.teachers.items():
                teacher[label, slot].append(count*selected)
            for label, count in block.rooms.items():
                room[label, slot].append(count*selected)
                room_people[label, slot].append(block.room_pupils[label]*selected)
        if len(options) < counts[decision] and len(available) >= counts[decision]:
            diagnostics.append(f"{decision}: only {len(options)} slots have eligible language rooms")
        cells[decision] = options
        model.add(sum(options.values()) == counts[decision])
    for used in pupil.values():
        if len(used) > 1:
            model.add_at_most_one(used)
    for used in teacher.values():
        if len(used) > 1:
            model.add_at_most_one(used)
    release_start = variable_id

    def release_terms(owner, slot):
        class_tracks = [track for track in tracks if track[0] == owner]
        current = data.slots[slot]
        nearby = calendar[current.day]
        active_before = [sum(pupil[track, time]) for track in class_tracks for time in nearby[:current.period-1]
                         if pupil[track, time]]
        active_from_now = [sum(pupil[track, time]) for track in class_tracks for time in nearby[current.period-1:]
                           if pupil[track, time]]
        when_offsite = 0
        if all(offsite[track, slot] for track in class_tracks):
            when_offsite = boolean()
            model.add_min_equality(when_offsite, [sum(offsite[track, slot]) for track in class_tracks])
        return when_offsite, active_before, active_from_now

    if aggregate_rooms:
        free_count = sum(room.kind == "free" for room in data.rooms.values())
        for slot, requests in language_demand.items():
            released_rooms = []
            for owner in owner_by_room.values():
                when_offsite, before, from_now = release_terms(owner, slot)
                if not before:
                    released_rooms.append(when_offsite)
                    continue
                started_that_day = boolean()
                model.add_max_equality(started_that_day, before)
                finished = boolean()
                if from_now:
                    still_active = boolean()
                    model.add_max_equality(still_active, from_now)
                    model.add(finished <= started_that_day)
                    model.add(finished <= 1-still_active)
                    model.add(finished >= started_that_day-still_active)
                else:
                    model.add(finished == started_that_day)
                # Full offsite attendance implies activity now, so the terms are disjoint.
                released_rooms.extend((when_offsite, finished))
            model.add(sum(requests) <= free_count + sum(released_rooms))
    else:
        for (name, slot), used in guests.items():
            when_offsite, active_before, active_from_now = release_terms(owner_by_room[name], slot)
            hosted = sum(used)
            model.add(hosted <= when_offsite + sum(active_before))
            for active in active_from_now:
                model.add(hosted + active <= 1 + when_offsite)
    release_variables = variable_id-release_start
    for (name, slot), used in room.items():
        item = data.rooms[name]
        model.add(sum(used) <= item.simultaneous_classes)
        if item.pupil_capacity is not None and item.simultaneous_classes > 1:
            model.add(sum(room_people[name, slot]) <= item.pupil_capacity)
    for resources, occupancy in ((data.teachers, teacher), (data.rooms, room)):
        for name, item in resources.items():
            apply_limits({day: sum(term for slot in slots for term in occupancy[name, slot])
                          for day, slots in calendar.items()}, item.limits)

    for kind, resources, occupancy in (("teacher", data.teachers, teacher), ("room", data.rooms, room)):
        demands = Counter()
        for block in blocks.values():
            demands.update(block.teachers if kind == "teacher" else block.rooms)
        for name, item in resources.items():
            concurrency = item.simultaneous_classes if kind == "room" else 1
            capacity = sum(min(item.limits.daily_max.get(day, len(slots)*concurrency),
                               sum(bool(occupancy[name, slot]) for slot in slots)*concurrency)
                           for day, slots in calendar.items())
            if item.limits.weekly_max is not None:
                capacity = min(capacity, item.limits.weekly_max)
            if demands[name] > capacity:
                diagnostics.append(f"{kind} {name}: needs {demands[name]} bookings with at most {capacity} available")

    metric_data = metric_input(data, tracks, calendar)
    scale = scaling(metric_data)
    weekly = totals(metric_data)
    deviations, lateness, adjacencies = [], [], []
    track_loads = defaultdict(list)
    pupil_gap_terms = []
    day_fractions = {day: int(scale["Q"]*Fraction(value)) for day, value in data.objective.day_targets.items()}
    priorities = data.objective.priorities

    def and_vars(expressions):
        var = boolean()
        for expr in expressions:
            model.add(var <= expr)
        model.add(var >= sum(expressions)-len(expressions)+1)
        return var

    def gap_terms(occupied):
        gaps = []
        for index in range(1, len(occupied)-1):
            before = boolean()
            after = boolean()
            model.add_max_equality(before, occupied[:index])
            model.add_max_equality(after, occupied[index+1:])
            gaps.append(and_vars([before, after, 1-occupied[index]]))
        return gaps

    for track in tracks:
        cls, index = track
        cc = f"{cls}/{index}"
        courses = metric_data["curriculum"][cc]
        total_load = weekly[cc]
        daily = {}
        for day, slots in calendar.items():
            occupied = [sum(pupil[track, slot]) for slot in slots]
            daily[day] = sum(occupied)
            if data.rules.start_at_first:
                model.add(daily[day] <= len(slots)*occupied[0])
            if gaps_allowed(data, cls) is False:
                starts = [occupied[0]]
                for left, right in pairwise(occupied):
                    starts.append(and_vars([1-left, right]))
                model.add(sum(starts) <= 1)
            elif "pupil_gaps" in priorities:
                pupil_gap_terms.extend(gap_terms(occupied))
            loads = []
            heavy = [[] for _ in slots]
            for course_id, course in courses.items():
                now = [sum(subjects[track, course_id, slot]) for slot in slots]
                course_max = data.curriculum[course_id].daily_max.get(day)
                if course_max is not None:
                    model.add(sum(now) <= course_max)
                if doubles_allowed(data, course_id) is False:
                    for left, right in pairwise(now):
                        model.add(left+right <= 1)
                if course["L"] >= 9:
                    for terms, expr in zip(heavy, now):
                        terms.append(expr)
                loads.extend(course["L"]*value for value in now)
                lateness.extend(course["L"]*data.objective.period_penalties[slot]*value
                                for slot, value in zip(slots, now))
            heavy = [sum(terms) for terms in heavy]
            heavy_max = data.rules.norms.heavy_daily_max.get(str(data.classes[cls].grade))
            if heavy_max is not None:
                model.add(sum(heavy) <= heavy_max)
            for before, after in pairwise(heavy):
                adjacencies.append(and_vars([before, after]))
            scaled_load = sum(loads)
            track_loads[track].append(scaled_load)
            deviation = model.new_int_var(0, total_load*scale["Q"], f"ad{len(deviations)}")
            model.add_abs_equality(deviation, scale["Q"]*scaled_load-total_load*day_fractions[day])
            deviations.append(deviation)
        for limits in bounds(data, cls):
            if limits is not None:
                apply_limits(daily, limits)
    coefficients = scale["coefficients"]
    metrics = {"cognitive": sum(c*sum(terms) for c, terms in zip(coefficients, (deviations, lateness, adjacencies)))}
    if "peak" in priorities or "fairness" in priorities:
        peaks = []
        upper = max(weekly.values())
        for cls in data.classes:
            peak = model.new_int_var(0, upper, f"peak{len(peaks)}")
            model.add_max_equality(peak, [load for track, loads in track_loads.items() if track[0] == cls for load in loads])
            peaks.append(peak)
        high = model.new_int_var(0, upper, "peak_max")
        model.add_max_equality(high, peaks)
        metrics["peak"] = high
        if "fairness" in priorities:
            low = model.new_int_var(0, upper, "peak_min")
            model.add_min_equality(low, peaks)
            metrics["fairness"] = high-low
    if "teacher_gaps" in priorities:
        metrics["teacher_gaps"] = sum(term for name in data.teachers for slots in calendar.values()
                                      for term in gap_terms([sum(teacher[name, slot]) for slot in slots]))
    metrics["pupil_gaps"] = sum(pupil_gap_terms)
    metrics["changes"] = comparable - sum(kept)
    metrics["preferences"] = sum(x.penalty*sum(teacher[x.teacher, x.slot]) for x in data.preferences)

    stats = dict(blocks=len(blocks), tracks=len(tracks), time_variables=sum(map(len, cells.values())),
                 room_choice_variables=sum(map(len, room_choices.values())), release_variables=release_variables,
                 language_room_mode="aggregate" if aggregate_rooms else "explicit" if room_choices else "fixed",
                 variables=len(model.proto.variables), constraints=len(model.proto.constraints),
                 build_seconds=perf_counter()-started, cognitive_scale=scale)
    return model, cells, room_choices, partition, ordered, metrics, stats, diagnostics


def solve(data, time_limit=600, workers=8, seed=17, reference=None, source_report=None, progress=None, log_search=False, stability_first=False):
    if (type(workers) is not int or not 1 <= workers <= 8 or not isfinite(time_limit) or time_limit <= 0
            or type(seed) is not int or not 0 <= seed <= 2**31-1):
        raise ValueError("Positive time limit, 1–8 workers and a nonnegative 32-bit seed are required")
    report = audit(data)
    if report["valid"] and data.mode == "production":
        for item in approval_errors(data, source_report):
            report["errors"].append(dict(code="source_review", location="evidence", detail=item))
    if report["errors"]:
        report["valid"] = False
        return dict(status="INPUT_INVALID", input=report, timetable=None)
    if not any(difficulty(data, key) for key in data.curriculum):
        return dict(status="INPUT_INVALID", diagnostics=["At least one approved difficulty score must be positive"],
                    timetable=None)
    try:
        model, cells, room_choices, partition, ordered, metrics, stats, diagnostics = build(data, reference)
    except (ValueError, OverflowError) as error:
        return dict(status="MODEL_INVALID", diagnostics=[str(error)], timetable=None)
    problem = model.validate()
    if problem:
        return dict(status="MODEL_INVALID", diagnostics=[problem], model=stats, timetable=None)

    stages, started = [], perf_counter()
    reference_validation = validate(data, reference, source_report) if reference is not None else None
    best = reference if reference_validation and reference_validation["valid"] else None

    def add_hints(hint):
        model.clear_hints()
        if hint is None:
            return
        for key, ids in partition.items():
            selected = {hint.slots[block] for block in ids if block in hint.slots}
            for slot, var in cells[key].items():
                if slot in selected:
                    model.add_hint(var, 1)
                elif len(selected) == len(ids):
                    model.add_hint(var, 0)
            for block in ids:
                choices = room_choices.get((key, hint.slots.get(block)), {})
                assigned = hint.rooms.get(block)
                if assigned in choices:
                    model.add_hint(choices[assigned], 1)

    def extract(solver):
        timetable = {}
        for key, ids in partition.items():
            chosen = [slot for slot in ordered if slot in cells[key] and solver.boolean_value(cells[key][slot])]
            unused = dict.fromkeys(chosen)
            pending = []
            for block in ids:
                old = reference.slots.get(block) if reference else None
                if old in unused:
                    timetable[block] = old
                    del unused[old]
                else:
                    pending.append(block)
            timetable.update(zip(pending, unused, strict=True))
        if stats["language_room_mode"] == "aggregate":
            return Timetable(slots=timetable, rooms=reference_rooms(data, timetable))
        rooms = {}
        for key, ids in partition.items():
            for block in ids:
                choices = room_choices.get((key, timetable[block]), {})
                if choices:
                    rooms[block] = next(name for name, variable in choices.items() if solver.boolean_value(variable))
        return Timetable(slots=timetable, rooms=rooms)

    def event(message):
        LOG.info("%s", message)
        if progress is not None:
            progress(message)

    def search(name, budget):
        nonlocal best
        add_hints(best or reference)
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = budget
        solver.parameters.num_search_workers = workers
        solver.parameters.random_seed = seed
        solver.parameters.log_search_progress = log_search
        solver.parameters.log_to_stdout = False
        if log_search:
            solver.log_callback = lambda line: LOG.info("%s", line.rstrip())
        event(dict(stage=name, status="RUNNING", budget_seconds=budget))
        begin = perf_counter()
        class Progress(cp_model.CpSolverSolutionCallback):
            def __init__(self):
                super().__init__()
                self.last = None

            def on_solution_callback(self):
                current = perf_counter()
                if self.last is None or current-self.last >= 1:
                    self.last = current
                    event(dict(stage=name, status="RUNNING", elapsed_seconds=current-begin,
                               incumbent=self.objective_value if name != "feasibility" else None,
                               best_bound=self.best_objective_bound if name != "feasibility" else None))

        monitor = Progress() if progress is not None else None
        status = solver.status_name(solver.solve(model, monitor))
        row = dict(stage=name, status=status, seconds=perf_counter()-begin)
        if status in ("OPTIMAL", "FEASIBLE"):
            candidate = extract(solver)
            result = validate(data, candidate, source_report)
            if not result["valid"]:
                row.update(status="VALIDATION_FAILED", validation=result)
            elif name == "feasibility":
                best = candidate
            else:
                objective = solver.value(metrics[name])
                row.update(objective=objective, best_bound=solver.best_objective_bound)
                previous = measure(data, best, reference) if best else None
                key = "I" if name == "cognitive" else name
                if previous is None or previous[key] is None or objective <= int(previous[key]):
                    best = candidate
        elif name != "feasibility" and status == "UNKNOWN":
            row["best_bound"] = solver.best_objective_bound
        stages.append(row)
        event(row)
        return row

    def remaining():
        return time_limit-(perf_counter()-started)

    if best is None and time_limit >= 2:
        feasibility = search("feasibility", min(20, time_limit*0.15))
        if feasibility["status"] in ("INFEASIBLE", "MODEL_INVALID", "VALIDATION_FAILED"):
            diagnostics.extend(explain_infeasibility(data, stats) if feasibility["status"] == "INFEASIBLE" else [])
            return dict(status=feasibility["status"], timetable=None, stages=stages, model=stats, diagnostics=diagnostics,
                        solve_seconds=perf_counter()-started)

    secondary = [key for key in data.objective.priorities if key != "changes" or reference is not None]
    if stability_first and reference is not None:
        secondary = ["changes"] + [key for key in secondary if key != "changes"]
    # A priority with nothing to optimize (gaps forbidden, no preferences) would only waste its time share.
    skipped = [key for key in secondary if isinstance(metrics[key], int)]
    names = ["cognitive"] + [key for key in secondary if key not in skipped]
    primary = None
    for index, name in enumerate(names):
        budget = remaining()
        if budget <= 0 and index:
            break
        if len(names) > 1 and index == 0 and budget >= 2:
            budget *= PRIMARY_SHARE
        elif index:
            # Split what is left evenly; time unused by a stage proven optimal early passes on.
            budget /= len(names)-index
        model.minimize(metrics[name])
        stage = search(name, max(0.000001, budget))
        if index == 0:
            primary = stage
        if stage["status"] not in ("OPTIMAL", "FEASIBLE"):
            break
        if index+1 < len(names):
            # Real schools never prove a stage optimal, so later stages must still run.
            # They may keep or improve every earlier level, never worsen it.
            value = int(measure(data, best, reference)["I" if name == "cognitive" else name])
            model.add(metrics[name] <= value)
    status = primary["status"]
    if status == "UNKNOWN" and best is not None:
        status = "FEASIBLE"
    if status == "INFEASIBLE":
        diagnostics.extend(explain_infeasibility(data, stats))
    result = dict(status=status, timetable=None, model=stats, stages=stages, diagnostics=diagnostics,
                  solve_seconds=perf_counter()-started, workers=workers, seed=seed,
                  best_bound=primary.get("best_bound"), priorities=names, skipped_priorities=skipped)
    if best is not None and status in ("OPTIMAL", "FEASIBLE"):
        result["timetable"] = best.model_dump()
        result["validation"] = validate(data, best, source_report)
        result["metrics"] = measure(data, best, reference)
        result["reference_metrics"] = measure(data, reference) if reference is not None else None
        result["reference_validation"] = reference_validation
        objective = int(result["metrics"]["I"])
        result["objective"] = objective
        if result["best_bound"] is not None:
            result["optimality_gap"] = max(0, (objective-result["best_bound"])/max(1, abs(objective)))
        if len(stages) != len(names) + ("feasibility" == stages[0]["stage"]) or any(
                stage["status"] != "OPTIMAL" for stage in stages if stage["stage"] != "feasibility"):
            result["status"] = "FEASIBLE"
    return result


def explain_infeasibility(data, stats):
    partial = Timetable(slots=fixed_times(data))
    collisions = [f"{item['code']} {item['location']}: {item['detail']}"
                  for item in validate(data, partial)["errors"] if item["code"] in (
                      "teacher_conflict", "room_conflict", "room_pupil_capacity", "pupil_conflict",
                      "teacher_availability", "room_availability", "class_availability",
                      "block_availability", "course_availability", "double_lesson")]
    return collisions or [f"Hard constraints have no solution across {stats['blocks']} blocks. "
                          "Inspect fixed lessons, availability, daily limits and shared resources."]
