from collections import Counter
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

from openpyxl import Workbook, load_workbook
import pytest
from pydantic import ValidationError

from school.audit import audit
from school.excel import import_placements, review_xlsx, timetable_xlsx
from school.measure import measure
from school.prepare import aggregate_teachers, HISTORICAL, review_template, synthetic
from school.schema import School, Timetable, schema_errors
from school.solver import solve
from school.validation import validate
from school.versions import InvalidPlacement, StaleVersion, Versions
from school.workbooks import approval_errors, audit_workbooks, read_historical

SLOTS = ["D1P1", "D1P2", "D1P3"]


def school(requirements, fixed=None, gym_capacity=60):
    """Each tuple describes a synthetic course and its explicitly allocated teachers."""
    raw = dict(schema_version="school-v2", mode="draft", assumptions=["Synthetic unit test"],
               evidence={"kind": "synthetic"}, slots={slot: dict(day="D1", period=i, start=None, end=None)
                                                      for i, slot in enumerate(SLOTS, 1)},
               classes={}, teachers={}, rooms={}, subjects={}, curriculum={}, tariff=[], series={},
               fixed=fixed or {}, rules=dict(profile="test", split_threshold=24, unsplit_informatics="computer",
                                             pupil_gaps=True, doubles=True, start_at_first=False,
                                             norms={"version": "test", "source": None}),
               objective=dict(day_targets={"D1": "1"}, period_penalties=dict(zip(SLOTS, (0, 1, 2))),
                              weights=["1/3", "1/3", "1/3"]))
    for room, kind in (("gym", "gym"), ("free", "free"), ("computer", "computer"),
                       ("boys", "labor_boys"), ("girls", "labor_girls")):
        raw["rooms"][room] = dict(kind=kind, available=SLOTS, pupil_capacity=gym_capacity if room == "gym" else 30,
                                  simultaneous_classes=2 if room == "gym" else 1)
    for cls, size, subject, delivery, teachers in requirements:
        if subject not in raw["subjects"]:
            raw["subjects"][subject] = dict(ru=subject, kk=subject, difficulty=10, kind=subject)
        raw["classes"][cls] = dict(grade=7, size=size, home=f"home-{cls}", available=SLOTS)
        raw["rooms"][f"home-{cls}"] = dict(kind="home", pupil_capacity=30, available=SLOTS)
        key = f"{cls}-{subject}"
        labels = ["boys", "girls"] if subject == "labor" else ["g1", "g2"]
        groups = dict(zip(labels, (list(range(1, 13)), list(range(13, size+1))))) if delivery != "whole" else {}
        raw["curriculum"][key] = dict(class_id=cls, subject=subject, delivery=delivery,
                                      groups=groups, hours=1)
        need = {"pe": "gym", "informatics": "computer"}.get(subject, f"home-{cls}")
        assign = []
        for idx, (group, teacher) in enumerate(zip(groups or [None], teachers, strict=True)):
            if group and subject == "labor":
                room = group
            elif group and idx == 0:
                room = {"english": "free", "russian": "free", "informatics": "computer"}[subject]
            else:
                room = f"home-{cls}" if group else need
            raw["teachers"][teacher] = dict(available=SLOTS)
            raw["tariff"].append(dict(course=key, group=group, teacher=teacher, hours=1))
            assign.append(dict(course=key, group=group, teacher=teacher, room=room))
        if delivery == "async":
            raw["series"].update({f"{key}-{a['group']}": dict(count=1, assignments=[a]) for a in assign})
        else:
            raw["series"][key] = dict(count=1, assignments=assign)
    return School.model_validate(raw)


def placement(*pairs):
    return Timetable(slots=dict(pairs))


@pytest.mark.solver
def test_schoolwide_scope_and_timeout():
    data, baseline = synthetic(legacy=True)
    report = audit(data)
    counts = Counter(data.classes[course.class_id].grade for course in data.curriculum.values())
    assert list(sorted(counts)) == [7, 8, 9, 10, 11]
    assert len(data.classes) == 15 and len(data.rooms) == 20
    assert report["class_lessons"] == 490 and report["group_and_whole_assignments"] == 519
    seed = json.loads((Path(__file__).parent / "fixtures/school_v2_slots.json").read_text())
    slots = {f"{key}:{i}": slot for key, values in seed.items() for i, slot in enumerate(values, 1)}
    assert validate(data, Timetable(slots=slots))["valid"]
    fixed = {block: slot for block, slot in slots.items() if not block.endswith("-math:1")}
    data.fixed = fixed
    result = solve(data, time_limit=2, workers=1, reference=Timetable(slots=slots))
    assert result["status"] in {"OPTIMAL", "FEASIBLE"} and result["validation"]["valid"]
    assert result["model"]["blocks"] == 490 and len(result["timetable"]["slots"]) == 490
    small = school([("a", 23, "ordinary", "whole", ["t"])])
    assert solve(small, time_limit=0.000001, workers=1)["status"] == "UNKNOWN"
    assert not validate(data, Timetable(slots={}))["valid"]
    assert float(measure(data, baseline)["F_decimal"]) > 0


@pytest.mark.parametrize("subject,exclusive", [("english", "free"), ("informatics", "computer")])
@pytest.mark.solver
def test_split_threshold_sync_and_shared_room(subject, exclusive):
    data = school([("a", 23, subject, "whole", ["x"]),
                   ("b", 24, subject, "sync", ["t1", "t2"]),
                   ("c", 24, subject, "sync", ["t3", "t4"])])
    assert audit(data)["class_lessons"] == 3
    assert len(data.series[f"b-{subject}"].assignments) == 2
    assert data.series[f"b-{subject}"].assignments[0].room == exclusive
    assert data.series[f"b-{subject}"].assignments[1].room == "home-b"
    clash = placement((f"a-{subject}:1", "D1P2"), (f"b-{subject}:1", "D1P1"), (f"c-{subject}:1", "D1P1"))
    assert "room_conflict" in {x["code"] for x in validate(data, clash)["errors"]}
    result = solve(data, workers=1, time_limit=1)
    assert result["status"] == "OPTIMAL" and result["validation"]["valid"]


def test_home_room_labor_and_reference_validation():
    data = school([("a", 23, "ordinary", "whole", ["t"]), ("a", 23, "labor", "sync", ["b", "g"])])
    good = placement(("a-ordinary:1", "D1P1"), ("a-labor:1", "D1P2"))
    report = validate(data, good)
    assert report["valid"] and report["class_lessons"] == 2 and not report["approvable"]
    assert [item.room for item in data.series["a-labor"].assignments] == ["boys", "girls"]
    data.series["a-ordinary"].assignments[0].room = "free"
    assert "room_policy" in {x["code"] for x in validate(data, good)["errors"]}


@pytest.mark.solver
def test_asynchronous_different_subject_groups():
    data = school([("a", 24, "english", "async", ["x", "y"]),
                   ("a", 24, "informatics", "async", ["t1", "t2"])])
    possible = placement(("a-english-g1:1", "D1P1"), ("a-english-g2:1", "D1P2"),
                         ("a-informatics-g1:1", "D1P2"), ("a-informatics-g2:1", "D1P1"))
    assert validate(data, possible)["valid"]
    assert audit(data)["class_lessons"] == 2
    # The two subjects split the pupils differently so simultaneous g1/g2 can now overlap.
    group = data.curriculum["a-informatics"].groups
    group["g1"][0], group["g2"][0] = group["g2"][0], group["g1"][0]
    assert "pupil_conflict" in {x["code"] for x in validate(data, possible)["errors"]}
    assert solve(data, workers=1, time_limit=1)["validation"]["valid"]
    data.fixed = possible.slots
    assert solve(data, workers=1, time_limit=1)["status"] == "INFEASIBLE"


@pytest.mark.solver
def test_gym_capacity_teacher_conflicts_and_joint_blocks():
    data = school([("a", 23, "pe", "whole", ["t1"]), ("b", 23, "pe", "whole", ["t2"]),
                   ("c", 23, "pe", "whole", ["t1"])])
    good = placement(("a-pe:1", "D1P1"), ("b-pe:1", "D1P1"), ("c-pe:1", "D1P2"))
    assert validate(data, good)["valid"]
    bad = Timetable(slots=dict.fromkeys(good.slots, "D1P1"))
    assert {x["code"] for x in validate(data, bad)["errors"]} == {
        "teacher_conflict", "room_conflict", "room_pupil_capacity"}
    data.fixed = bad.slots
    result = solve(data, workers=1, time_limit=1)
    assert result["status"] == "INFEASIBLE" and any("room_conflict" in x for x in result["diagnostics"])
    assert result["timetable"] is None
    data.fixed = {}
    del data.series["c-pe"]
    series = data.series["a-pe"]
    series.assignments.append(series.assignments[0].model_copy(update={"course": "c-pe"}))
    series.joint_pe = True
    together = placement(("a-pe:1", "D1P1"), ("b-pe:1", "D1P2"))
    assert validate(data, together)["valid"] and audit(data)["class_lessons"] == 3
    export = timetable_xlsx(data, together, validate(data, together))
    rows = list(load_workbook(BytesIO(export))["Нагрузка"].values)
    assert ("Преподаватель", "t1", 1) in rows and ("Кабинет", "gym", 3) in rows
    data.rooms["gym"].pupil_capacity = 45
    assert "room_pupil_capacity" in {x["code"] for x in validate(data, together)["errors"]}


@pytest.mark.solver
def test_independent_constraints_and_model_agree():
    data = school([("a", 23, "ordinary", "whole", ["x"]), ("a", 23, "pe", "whole", ["y"])])
    data.rules.pupil_gaps = False
    data.rules.start_at_first = True
    data.teachers["x"].available = ["D1P1"]
    data.rooms["gym"].available = ["D1P3"]
    data.fixed["a-pe:1"] = "D1P3"
    bad = placement(("a-ordinary:1", "D1P2"), ("a-pe:1", "D1P1"))
    assert {"teacher_availability", "room_availability", "fixed_lesson"} <= {
        x["code"] for x in validate(data, bad)["errors"]}
    assert solve(data, workers=1, time_limit=1)["status"] == "INFEASIBLE"


def test_workbook_layout_reconciliation_refuses_guesses(tmp_path):
    tariff, timetable = tmp_path / "Tariff.xlsx", tmp_path / "Schedule.xlsx"
    classes = [f"{grade}{suffix}" for grade in range(7, 12) for suffix in "абв"]
    workbook = Workbook()
    source = workbook.active
    source.title = "Лист1"
    source.append(("№", "Мұғалім", "пәні", *classes))
    source.append((1, "Sensitive teacher A", "ағыл", 2))
    source.append((2, "Sensitive teacher B", "ағылш", 1))
    source.append((3, "Sensitive teacher C", None, 2))
    source.append((4, None, "инфор", 1))
    workbook.save(tariff)
    workbook = Workbook()
    source = workbook.active
    source.title = "Устаревшее имя"
    source.append(("Сабақ кестесі 2026-2027. 28.09",))
    source.append((None, "уақыты", *classes))
    for day in ("Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма"):
        source.append((day, 1, "ағыл" if day in ("Дүйсенбі", "Сейсенбі") else None))
    workbook.save(timetable)
    report = audit_workbooks(tariff, timetable, "S1-R3")
    assert report["selected"]["date"] == "2026-09-28"
    assert len(report["selected"]["lessons"]) == 2
    assert {x["code"] for x in report["issues"]} >= {"missing_teacher", "missing_subject", "multiple_tariff_rows",
                                                    "class_tariff_hours_differ"}
    assert "Sensitive" not in str(report)
    assert [x["source"]["cell"] for x in report["rows"]] == ["D2", "D3", "D4", "D5"]
    assert review_template(report)["curriculum"]["7а-english"]["delivery"] is None
    assert "Келісу" in load_workbook(BytesIO(review_xlsx(report, "kk"))).sheetnames
    with pytest.raises(ValueError, match="Unknown schedule edition"):
        audit_workbooks(tariff, timetable, "guess")


def test_production_missing_and_invalid_schema():
    data = school([("a", 23, "ordinary", "whole", ["t"])])
    data.mode = "production"
    assert not audit(data)["valid"]
    assert not validate(data, placement(("a-ordinary:1", "D1P1")))["approvable"]
    assert approval_errors(data, None) == ["Workbook audit must match the approved file fingerprints and edition"]
    raw = data.model_dump()
    raw["classes"]["a"]["size"] = "23"
    with pytest.raises(ValidationError) as detail:
        School.model_validate(raw)
    assert schema_errors(detail.value)[0]["location"] == "classes.a.size"


def test_versions_manual_xlsx_roundtrip_export_and_restore(tmp_path):
    data = school([("a", 23, "ordinary", "whole", ["x"]), ("a", 23, "pe", "whole", ["y"])])
    tt = placement(("a-ordinary:1", "D1P1"), ("a-pe:1", "D1P2"))
    store = Versions(tmp_path / "versions.db")
    first = store.save(data, tt, parent=None, action="solve")
    with pytest.raises(InvalidPlacement):
        store.revise(first, {"a-pe:1": "D1P1"})
    assert store.get()["id"] == first
    locked = store.revise(first, {"a-pe:1": "D1P3"}, {"a-pe:1": True})
    with pytest.raises(InvalidPlacement):
        store.revise(locked, {"a-pe:1": "D1P2"})
    with pytest.raises(StaleVersion):
        store.restore(first, first)
    with pytest.raises(InvalidPlacement):
        store.approve(locked, "Record")
    revision = store.restore(first, locked)
    assert store.get(revision)["timetable"] == tt.model_dump()
    metrics = measure(data, tt)
    assert {"AD", "B", "Z", "F", "peak", "fairness"} <= metrics.keys()
    for lang, titles in (("ru", ("Школа", "Изменения", "Сравнение")), ("kk", ("Мектеп", "Өзгерістер", "Салыстыру"))):
        workbook = load_workbook(BytesIO(timetable_xlsx(data, tt, validate(data, tt), metrics, language=lang)))
        assert set(titles) <= set(workbook.sheetnames)
        workbook[titles[1]]["B3"] = "D1P3"
        stream = BytesIO()
        workbook.save(stream)
        stream.seek(0)
        edited, fixed = import_placements(stream, data)
        assert edited.slots["a-pe:1"] == "D1P3"
        assert validate(data, edited)["valid"] and not fixed


def test_source_fingerprint_and_all_review_issues_are_required():
    data = school([("a", 23, "ordinary", "whole", ["t"])])
    data.evidence = data.evidence.model_copy(update=dict(kind="workbooks", tariff_hash="a"*64,
                                                          timetable_hash="b"*64, edition="S1-R3"))
    report = dict(tariff_hash="a"*64, timetable_hash="b"*64, issues=[{"id": "review"}],
                  selected={"id": "S1-R3", "lessons": [{"class_id": "a", "subject": "ordinary"}]},
                  rows=[{"class_id": "a", "subject": "ordinary", "teacher": "t", "hours": 1}])
    assert approval_errors(data, report) == ["review"]
    data.evidence.resolved_issue_ids.append("review")
    assert approval_errors(data, report) == []
    report["rows"][0]["teacher"] = "different"
    assert approval_errors(data, report) == ["confirm-tariff-deviations"]


def test_approved_fixture_locks_official_times_and_keeps_approval_history(tmp_path):
    from school.schema import CONFIRMATIONS

    draft = school([("a", 23, "ordinary", "whole", ["t"])])
    raw = draft.model_dump()
    for slot in raw["slots"].values():
        slot["start"] = 480 + 50*(slot["period"]-1)
        slot["end"] = slot["start"] + 45
    raw["rules"]["norms"]["source"] = "Synthetic policy record for the test"
    raw.update(mode="production", assumptions=[], confirmations=dict.fromkeys(CONFIRMATIONS, "Test record"),
               fixed={"a-ordinary:1": "D1P1"},
               evidence=dict(kind="workbooks", tariff_hash="a"*64, timetable_hash="b"*64,
                             edition="S1-R3", approval_record="Test source approval"))
    data = School.model_validate(raw)
    report = dict(tariff_hash="a"*64, timetable_hash="b"*64, issues=[],
                  selected={"id": "S1-R3", "lessons": [{"class_id": "a", "subject": "ordinary"}]},
                  rows=[{"class_id": "a", "subject": "ordinary", "teacher": "t", "hours": 1}])
    timetable = placement(("a-ordinary:1", "D1P1"))
    assert validate(data, timetable, report)["approvable"]
    store = Versions(tmp_path / "versions.db")
    first = store.save(data, timetable, parent=None, action="solve", source=report)
    approved = store.approve(first, "Test school approval")
    with pytest.raises(ValueError, match="school fixed"):
        store.revise(approved, {"a-ordinary:1": "D1P2"}, {"a-ordinary:1": False})
    restored = store.restore(first, approved)
    assert store.get(restored)["approved"] == 0
    assert store.get(approved=True)["id"] == approved


def dynamic_school(requirements, source_fixed=None, restrict_free=True):
    data = school(requirements, source_fixed)
    data.rules.dynamic_language_rooms = True
    data.rules.split_threshold = None
    data.rules.split_matrix = {subject: {cls: any(c.class_id == cls and c.subject == subject and c.delivery != "whole"
                                                 for c in data.curriculum.values())
                                         for cls in data.classes}
                               for subject in ("english", "russian", "informatics")}
    for series in data.series.values():
        for binding in series.assignments:
            if data.curriculum[binding.course].subject in ("english", "russian") and binding.group == "g1":
                binding.room = None
    if restrict_free:
        data.rooms["free"].available = []
    return data


@pytest.mark.solver
@pytest.mark.parametrize(("subject", "delivery", "teachers", "owner_time", "guest_time", "expected"),
                         [("ordinary", "whole", ["b"], "D1P1", "D1P1", False),
                          ("ordinary", "whole", ["b"], "D1P2", "D1P1", False),
                          ("ordinary", "whole", ["b"], "D1P1", "D1P2", True),
                          ("pe", "whole", ["b"], "D1P1", "D1P1", True),
                          ("labor", "sync", ["b", "c"], "D1P1", "D1P1", True),
                          ("informatics", "sync", ["b", "c"], "D1P1", "D1P1", False)])
def test_dynamic_room_release_matches_cp_sat(subject, delivery, teachers, owner_time, guest_time, expected):
    times = {"a-english:1": guest_time, f"b-{subject}:1": owner_time}
    data = dynamic_school([("a", 24, "english", "sync", ["x", "y"]),
                           ("b", 24, subject, delivery, teachers)], times)
    proposed = Timetable(slots=times, rooms={"a-english:1": "home-b"})
    report = validate(data, proposed)
    assert report["valid"] is expected
    if not expected:
        assert "home_not_released" in {item["code"] for item in report["errors"]}
    result = solve(data, workers=1, time_limit=1)
    assert (result["status"] in ("OPTIMAL", "FEASIBLE")) is expected
    if expected:
        assert result["model"]["room_choice_variables"] > 0
        assert result["timetable"]["rooms"] == proposed.rooms
        assert result["validation"]["valid"]
    else:
        assert result["status"] == "INFEASIBLE"


@pytest.mark.solver
def test_permanent_free_room_and_no_double_booking_or_class_window():
    courses = [("a", 24, "english", "sync", ["a1", "a2"]),
               ("b", 23, "ordinary", "whole", ["b1"]),
               ("b", 23, "pe", "whole", ["b2"]),
               ("c", 24, "russian", "sync", ["c1", "c2"])]
    data = dynamic_school(courses, restrict_free=False)
    timetable = Timetable(slots={"a-english:1": "D1P2", "c-russian:1": "D1P3",
                                "b-ordinary:1": "D1P1", "b-pe:1": "D1P3"},
                          rooms={"a-english:1": "free", "c-russian:1": "home-b"})
    assert validate(data, timetable)["valid"]
    assert not validate(data, timetable.model_copy(update={"rooms": timetable.rooms | {"a-english:1": "home-b"}}))["valid"]
    same_time = timetable.model_copy(update={"slots": timetable.slots | {"a-english:1": "D1P3"},
                                            "rooms": timetable.rooms | {"a-english:1": "home-b"}})
    assert "room_conflict" in {item["code"] for item in validate(data, same_time)["errors"]}
    data.fixed = same_time.slots
    for room in data.rooms.values():
        if room.kind in ("home", "free"):
            room.pupil_capacity = None
    result = solve(data, workers=1, time_limit=1)
    assert result["validation"]["valid"]
    assert result["model"]["language_room_mode"] == "aggregate"
    assert isinstance(result["model"]["build_seconds"], float)
    json.dumps(result)
    assert len(set(result["timetable"]["rooms"].values())) == 2
    data.rooms["free"].available = []
    assert solve(data, workers=1, time_limit=1)["status"] == "INFEASIBLE"


@pytest.mark.solver
def test_dynamic_rooms_follow_reoptimization_and_xlsx_roundtrip(tmp_path):
    data = dynamic_school([("a", 24, "english", "sync", ["x", "y"]),
                           ("b", 24, "pe", "whole", ["b"])], restrict_free=False)
    draft = Timetable(slots={"a-english:1": "D1P1", "b-pe:1": "D1P1"}, rooms={"a-english:1": "home-b"})
    assert validate(data, draft)["valid"]
    store = Versions(tmp_path / "dynamic.db")
    version = store.save(data, draft, parent=None, action="solve")
    with pytest.raises(InvalidPlacement):
        store.revise(version, {"b-pe:1": "D1P2"})
    data.pins = {"a-english:1": "D1P1", "b-pe:1": "D1P2"}
    result = solve(data, reference=draft, workers=1, time_limit=1, stability_first=True)
    assert result["validation"]["valid"] and result["timetable"]["rooms"] == {"a-english:1": "free"}
    updated = Timetable.model_validate(result["timetable"])
    blob = timetable_xlsx(data, updated, result["validation"])
    parsed, pins = import_placements(BytesIO(blob), data)
    assert parsed == updated and pins == data.pins
    with pytest.raises(InvalidPlacement):
        store.approve(version, "Test")


@pytest.mark.solver
def test_async_offsite_requires_all_tracks():
    data = dynamic_school([("a", 24, "english", "sync", ["x", "y"]),
                           ("b", 24, "labor", "async", ["b1", "b2"])])
    times = {"a-english:1": "D1P2", "b-labor-boys:1": "D1P2", "b-labor-girls:1": "D1P3"}
    draft = Timetable(slots=times, rooms={"a-english:1": "home-b"})
    assert not validate(data, draft)["valid"]
    data.fixed = times
    assert solve(data, workers=1, time_limit=1)["status"] == "INFEASIBLE"
    data.fixed["b-labor-girls:1"] = "D1P2"
    assert solve(data, workers=1, time_limit=1)["validation"]["valid"]


def test_approved_matrix_and_legacy_are_size_independent():
    data, _ = synthetic()
    assert audit(data)["valid"]
    assert all(item.size is None for item in data.classes.values())
    for subject in ("english", "russian", "informatics"):
        assert {cls for cls, split in data.rules.split_matrix[subject].items() if not split} == {"11а", "11б"}
        assert sum(data.rules.split_matrix[subject].values()) == 13
    altered = data.model_copy(deep=True)
    altered.rules.split_matrix["russian"]["7а"] = False
    errors = {item["code"] for item in audit(altered)["errors"]}
    assert {"split_policy", "school_split_matrix"} <= errors


def test_curriculum_follows_weekly_plan():
    data, reference = synthetic()
    totals = Counter()
    for course in data.curriculum.values():
        totals[course.class_id] += course.hours
    expected = {cls: 34 if cls in ("10а", "11а") else 32 if cls.startswith("9") else 31 for cls in data.classes}
    assert totals == Counter(expected)
    assert not {s for s in data.subjects if s == "safety" or s.endswith("_special")}
    # Off-grid lessons free their periods; the 35-slot week itself is unchanged.
    assert len(data.slots) == 35
    assert all(block.rsplit(":", 1)[0] in data.series for block in reference.slots)
    assert audit(data)["valid"]
    altered = data.model_copy(deep=True)
    altered.curriculum["7а-math"].hours += 1
    altered.series["7а-math"].count += 1
    altered.tariff = [t.model_copy(update={"hours": t.hours + 1}) if t.course == "7а-math" else t
                      for t in altered.tariff]
    errors = [item for item in audit(altered)["errors"] if item["code"] == "curriculum_plan"]
    assert [item["location"] for item in errors] == ["7а"]


def test_experiment_takes_unambiguous_tariff_teachers():
    def item(subject, state, *teachers):
        return dict(class_id="7а", subject=subject, state=state,
                    candidates=[dict(teacher=teacher) for teacher in teachers])

    lessons = read_historical(HISTORICAL)
    source = dict(selected=dict(lessons=lessons), assignments=[
        item("math", "confirmed", "T001"), item("english", "restored", "T003", "T002"),
        item("history", "ambiguous", "T004")])
    data, _ = synthetic(source=source)

    def teachers(key):
        return [assignment.teacher for assignment in data.series[key].assignments]

    assert teachers("7а-math") == ["T001"]
    assert teachers("7а-english") == ["T002", "T003"]
    assert teachers("7а-history") == ["history-0-all"]
    assert "T004" not in data.teachers
    hours = data.curriculum["7а-math"].hours + 2*data.curriculum["7а-english"].hours
    assert f"for {hours} of " in data.assumptions[0]
    assert "are synthetic" in synthetic()[0].assumptions[0]



def test_experiment_splits_bundled_tariff_rows():
    def item(cls, subject, *rows):
        return dict(class_id=cls, subject=subject, state="ambiguous" if rows else "missing", candidates=[
            dict(teacher=teacher, hours=hours, teacher_source=dict(cell=cell)) for teacher, hours, cell in rows])

    lessons = [dict(lesson, class_id="10б") for lesson in read_historical(HISTORICAL) if lesson["class_id"] == "7а"]
    counts = Counter((row["class_id"], row["subject"]) for row in lessons)
    counts["10б", "law"] = 1
    history = counts["10б", "history"]
    source = dict(assignments=[
        item("10б", "history", ("T010", history+1, "B12")), item("10б", "law"),
        item("10б", "technology", ("T039", counts["10б", "technology"], "B44")),
        item("10б", "kazakh", ("T005", 4, "B8"), ("T007", 4, "B10"))])
    result = aggregate_teachers(source, counts, {"10б-kazakh": dict(tariff_teacher_cell="B10")})
    assert result["10б", "history"] == result["10б", "law"] == ["T010"]
    assert result["10б", "technology"] == ["labor-boys-unknown", "T039"]
    assert result["10б", "kazakh"] == ["T007"]
    counts["10б", "law"] = 2
    assert ("10б", "law") not in aggregate_teachers(source, counts, None)

@pytest.mark.solver
def test_priorities_run_after_unproven_stages(monkeypatch):
    """Real schools never prove a stage optimal; teacher gaps must still be optimized."""
    from ortools.sat.python import cp_model
    original = cp_model.CpSolver.status_name

    def unproven(self, status=None):
        name = original(self, status)
        return "FEASIBLE" if name == "OPTIMAL" else name

    monkeypatch.setattr(cp_model.CpSolver, "status_name", unproven)
    data = school([("a", 23, "special", "whole", ["t"]), ("b", 23, "special", "whole", ["t"])])
    data.objective.priorities = ["peak", "teacher_gaps"]
    result = solve(data, workers=1, time_limit=3)
    assert [stage["stage"] for stage in result["stages"]][-3:] == ["cognitive", "peak", "teacher_gaps"]
    assert all(stage["status"] == "FEASIBLE" for stage in result["stages"][-3:])
    assert result["status"] == "FEASIBLE" and result["validation"]["valid"]
    assert result["metrics"]["teacher_gaps"] == 0


def test_legacy_pilot_keeps_historical_lessons():
    data, _ = synthetic(legacy=True)
    assert sum(course.hours for course in data.curriculum.values()) == 490
    assert "safety" in data.subjects


def test_exact_russian_recovery_and_merged_teacher_cells(tmp_path):
    from school.reconciliation import review_assignments

    classes = [f"{grade}{suffix}" for grade in range(7, 12) for suffix in "абв"]
    tariff, timetable = tmp_path / "Tariff.xlsx", tmp_path / "Schedule.xlsx"
    book = Workbook()
    page = book.active
    page.append(("№", "Мұғалім", "пәні", *classes))
    page.append((1, "Synthetic language teacher A", "орыс тілі", *([1]*15)))
    page.append((2, "Synthetic language teacher B", None, *(1 if cls not in ("11а", "11б") else None for cls in classes)))
    page.append((3, "Synthetic STEM teacher", "физика", 1))
    page.append((None, None, "инфор", 1))
    page.merge_cells("B4:B5")
    book.save(tariff)
    book = Workbook()
    page = book.active
    page.append(("Сабақ кестесі 2026-2027. 28.09",))
    page.append((None, "уақыты", *classes))
    page.append(("Дүйсенбі", 1, *(["орыс т"]*15)))
    for day in ("Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма"):
        page.append((day, 1))
    book.save(timetable)
    report = audit_workbooks(tariff, timetable, "S1-R3")
    reviewed = report["rows"]
    assert next(row for row in reviewed if row["subject"] == "informatics")["teacher_source"]["cell"] == "B4"
    review_assignments(report)
    russian = [row for row in report["assignments"] if row["subject"] == "russian"]
    assert sum(row["state"] == "restored" for row in russian) == 13
    assert "Synthetic language teacher" not in str(report)


@pytest.mark.solver
def test_two_language_classes_cannot_release_each_others_home_rooms():
    data = dynamic_school([("a", 24, "english", "sync", ["a1", "a2"]),
                           ("b", 24, "russian", "sync", ["b1", "b2"])])
    times = {"a-english:1": "D1P1", "b-russian:1": "D1P1"}
    data.fixed = times
    draft = Timetable(slots=times, rooms={"a-english:1": "home-b", "b-russian:1": "home-a"})
    assert sum(error["code"] == "home_not_released" for error in validate(data, draft)["errors"]) == 2
    assert solve(data, workers=1, time_limit=1)["status"] == "INFEASIBLE"


def _stale_store(tmp_path):
    """A store whose head moved on while a search ran from parent=None."""
    data = school([("a", 23, "ordinary", "whole", ["x"])])
    store = Versions(tmp_path / "versions.db")
    store.save(data, placement(("a-ordinary:1", "D1P1")), parent=None, action="solve")
    return data, store


@pytest.mark.solver
def test_cli_search_keeps_result_when_store_is_stale(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("school_cli", Path(__file__).parents[1] / "school.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    data, store = _stale_store(tmp_path)
    out = tmp_path / "out"
    args = SimpleNamespace(output=out, time_limit=1, workers=1, seed=17, log_search=False, command="solve")
    assert cli.run_search(args, data, None, None, store, parent=None) == 3
    result = json.loads((out / "result.json").read_text())
    assert "revision" not in result and "changed" in result["revision_error"]
    assert json.loads((out / "timetable.json").read_text())["slots"]
    assert (out / "timetable-ru.xlsx").exists() and len(store.list()) == 1


@pytest.mark.solver
def test_admin_search_keeps_result_when_store_is_stale(tmp_path):
    import time
    from school.admin import Workspace
    data, store = _stale_store(tmp_path)
    workspace = Workspace(store)
    workspace.begin({"input": data.model_dump(), "parent": None, "workers": 1, "limit": 1})
    for _ in range(200):
        state = workspace.status()
        if state["status"] != "RUNNING":
            break
        time.sleep(0.05)
    assert state["status"] == "STALE" and "revision" not in state
    saved = json.loads(Path(state["unsaved"]).read_text())
    assert saved["timetable"]["slots"] and len(store.list()) == 1


def test_approval_record_must_be_text(tmp_path):
    data, store = _stale_store(tmp_path)
    with pytest.raises(ValueError):
        store.approve(1, 123)


def test_workbook_size_is_measured_after_decompression():
    from base64 import b64encode
    from zipfile import ZIP_DEFLATED, ZipFile
    from school.admin import MAX_UNCOMPRESSED, workbook_bytes
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as package:
        with package.open("xl/bomb.bin", "w", force_zip64=True) as member:
            chunk = bytes(1024 * 1024)
            for _ in range(MAX_UNCOMPRESSED // len(chunk) + 1):
                member.write(chunk)
    with pytest.raises(ValueError, match="100 MiB"):
        workbook_bytes(b64encode(buffer.getvalue()))
