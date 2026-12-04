"""Versioned school inputs and timetable exchange models."""

from fractions import Fraction
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Id = Annotated[str, StringConstraints(pattern=r"^[\w.-]{1,64}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Natural = Annotated[int, Field(strict=True, ge=0, le=10000)]
Positive = Annotated[int, Field(strict=True, gt=0, le=10000)]
Minute = Annotated[int, Field(strict=True, ge=0, le=1440)]
WeekHours = Annotated[int, Field(strict=True, gt=0, le=84)]
Fingerprint = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
BlockId = Annotated[str, StringConstraints(pattern=r"^[\w.-]{1,64}:[1-9][0-9]?$")]
RoomKind = Literal["home", "gym", "free", "computer", "labor_boys", "labor_girls"]
SubjectKind = Literal["ordinary", "english", "russian", "informatics", "labor", "pe", "special"]
Mode = Literal["draft", "production"]
Criterion = Literal["peak", "fairness", "teacher_gaps", "pupil_gaps", "changes", "preferences"]

CONFIRMATIONS = (
    "source_revision", "curriculum", "class_sizes", "tariff", "group_partitions",
    "group_synchrony", "teacher_availability", "room_availability", "class_availability",
    "fixed_lessons", "profile_rules", "double_lessons", "pupil_gaps", "room_capacities",
    "informatics_unsplit_room", "informatics_delivery_requirements", "room_exceptions", "individual_limits",
    "bell_schedule", "normative_rules", "difficulty_mapping",
)


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Slot(Shape):
    day: Id
    period: Annotated[int, Field(ge=1, le=16)]
    start: Minute | None
    end: Minute | None


class Limits(Shape):
    daily_min: dict[Id, Natural] = Field(default_factory=dict)
    daily_max: dict[Id, Natural] = Field(default_factory=dict)
    weekly_max: Natural | None = None


class Resource(Shape):
    available: list[Id] | None
    limits: Limits = Field(default_factory=Limits)


class Class(Resource):
    grade: Annotated[int, Field(ge=1, le=12)]
    size: Annotated[int, Field(gt=0, le=200)] | None
    home: Id
    pupil_gaps: bool | None = None


class Room(Resource):
    kind: RoomKind
    pupil_capacity: Positive | None
    simultaneous_classes: Literal[1, 2] = 1


class Subject(Shape):
    kind: SubjectKind
    ru: Text
    kk: Text
    difficulty: Annotated[int, Field(ge=0, le=100)]


class Course(Shape):
    class_id: Id
    subject: Id
    hours: WeekHours
    delivery: Literal["whole", "sync", "async"]
    groups: dict[Id, list[Positive]] = Field(default_factory=dict)
    difficulty: Annotated[int, Field(ge=0, le=100)] | None = None
    allowed_slots: list[Id] | None = None
    daily_max: dict[Id, Natural] = Field(default_factory=dict)
    room_exception: Id | None = None
    doubles: bool | None = None


class Binding(Shape):
    course: Id
    group: Id | None
    teacher: Id
    room: Id | None


class Series(Shape):
    count: WeekHours
    assignments: Annotated[list[Binding], Field(min_length=1, max_length=4)]
    joint_pe: bool = False
    allowed_slots: list[Id] | None = None


class Tariff(Shape):
    course: Id
    group: Id | None
    teacher: Id
    hours: WeekHours


class Norms(Shape):
    version: Id
    source: Text | None
    class_limits: dict[Id, Limits] = Field(default_factory=dict)
    heavy_daily_max: dict[Id, Natural] = Field(default_factory=dict)
    max_lesson_minutes: Positive | None = None
    min_break_minutes: Natural | None = None
    long_break_min_count: Natural | None = None
    long_break_minutes: Positive | None = None
    long_break_after: list[Positive] = Field(default_factory=list)


class SchoolRules(Shape):
    profile: Id
    split_threshold: Positive | None = 24
    split_matrix: dict[Id, dict[Id, bool]] | None = None
    dynamic_language_rooms: bool = False
    unsplit_informatics: Literal["home", "computer"] | None
    pupil_gaps: bool | None
    doubles: bool | None
    start_at_first: bool | None
    norms: Norms


class Preference(Shape):
    teacher: Id
    slot: Id
    penalty: Positive


class Objective(Shape):
    day_targets: dict[Id, Text]
    period_penalties: dict[Id, Natural]
    weights: Annotated[list[Text], Field(min_length=3, max_length=3)]
    priorities: list[Criterion] = Field(default_factory=list)


class Evidence(Shape):
    kind: Literal["workbooks", "historical_csv", "synthetic"]
    tariff_hash: Fingerprint | None = None
    timetable_hash: Fingerprint | None = None
    edition: Text | None = None
    approval_record: Text | None = None
    resolved_issue_ids: list[Id] = Field(default_factory=list)


class School(Shape):
    schema_version: Literal["school-v2"]
    mode: Mode
    evidence: Evidence
    assumptions: list[Text] = Field(default_factory=list)
    confirmations: dict[Id, Text] = Field(default_factory=dict)
    slots: dict[Id, Slot]
    classes: dict[Id, Class]
    teachers: dict[Id, Resource]
    rooms: dict[Id, Room]
    subjects: dict[Id, Subject]
    curriculum: dict[Id, Course]
    tariff: list[Tariff]
    series: dict[Id, Series]
    fixed: dict[BlockId, Id] = Field(default_factory=dict)
    pins: dict[BlockId, Id] = Field(default_factory=dict)
    rules: SchoolRules
    objective: Objective
    preferences: list[Preference] = Field(default_factory=list)


class Timetable(Shape):
    schema_version: Literal["school-timetable-v2"] = "school-timetable-v2"
    slots: dict[BlockId, Id]
    rooms: dict[BlockId, Id] = Field(default_factory=dict)


def days(data):
    grouped = {}
    for slot_id, slot in sorted(data.slots.items(), key=lambda entry: (entry[1].day, entry[1].period)):
        grouped.setdefault(slot.day, []).append(slot_id)
    return grouped


def occurrences(series_id, series):
    return [f"{series_id}:{index}" for index in range(1, series.count + 1)]


def difficulty(data, course_id):
    course = data.curriculum[course_id]
    return data.subjects[course.subject].difficulty if course.difficulty is None else course.difficulty


def rationals(values):
    result = [Fraction(value) for value in values]
    if any(value < 0 or value.denominator > 10000 for value in result) or sum(result) != 1:
        raise ValueError("Fractions must be nonnegative, sum to 1 and have denominators at most 10000")
    return result


def pupils(data, binding):
    course = data.curriculum[binding.course]
    return (course.groups[binding.group] if binding.group is not None
            else range(1, (data.classes[course.class_id].size or 1) + 1))


def schema_errors(error):
    return [{"code": "schema", "location": ".".join(map(str, item["loc"])), "detail": item["msg"]}
            for item in error.errors(include_url=False, include_context=False, include_input=False)]


def fixed_times(data):
    return data.pins | data.fixed


LANGUAGES = frozenset(("english", "russian"))
MATRIX_SUBJECTS = LANGUAGES | {"informatics"}


def split_required(rules, class_id, subject, size):
    if subject == "labor":
        return True
    if rules.split_matrix is not None:
        return rules.split_matrix.get(subject, {}).get(class_id, False)
    return subject in ("english", "informatics") and size is not None and size >= (rules.split_threshold or 24)


def binding_size(data, binding):
    course = data.curriculum[binding.course]
    if binding.group is None:
        return data.classes[course.class_id].size
    return len(course.groups[binding.group]) or None
