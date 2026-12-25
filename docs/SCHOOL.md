# Whole-school scheduler

`school.py` schedules 15 classes with teachers, rooms and subgroups. It is
experimental: no timetable it produced has been approved or used by the school.

## Open problem

With the teachers from the school's staffing table and language groups taught
simultaneously, **no timetable exists**. Two Russian teachers together need at
least 36 slots in a 35-slot week. The groups must meet at different times, or
the staffing must change.

Runs with placeholder teachers do find valid timetables, but they do not show an
improvement for the school. One of them has 81 teacher conflicts when checked
against the real staffing; the original timetable has 9.

## Constraints

- Five days of seven periods. A teacher has at most one lesson per slot.
- 15 home rooms, one free room, one computer room, two labor rooms, one gym.
  The gym holds two classes, every other room one.
- 13 classes split into two groups for English, Russian and informatics.
  11а and 11б do not split.
- Language group 2 stays in the home room. Group 1 takes the free room or the
  home room of a class that is in PE or labor, or has finished for the day.
- Informatics group 1 uses the computer room, group 2 the home room.

`config/school/atyrau-v2.json` stores these rules.

## Search

CP-SAT finds a feasible timetable, minimizes F, then improves secondary criteria
(daily peak, fairness, number of changes, teacher gaps) without worsening the
earlier ones. `src/school/validation.py` checks every result independently.
Versions are stored in SQLite and never overwritten.

## Use

Keep the school's spreadsheets in `data/private/`, which Git ignores.

```bash
# compare the staffing table with the timetable
.venv/bin/python school.py import --tariff data/private/tariff.xlsx \
  --timetable data/private/timetable.xlsx --edition S6-R144 --output outputs/school/review

# build an experimental input and solve it
.venv/bin/python school.py synthetic --output outputs/school/fixture
.venv/bin/python school.py solve --input outputs/school/fixture/input.json \
  --reference outputs/school/fixture/reference.json --time-limit 120 --workers 8 \
  --output outputs/school/run --db outputs/school/versions.sqlite

# admin interface at http://127.0.0.1:8001, local access only
.venv/bin/python school.py serve --db outputs/school/versions.sqlite --port 8001
```

`import` without `--edition` lists the timetables found in the workbook.
`school.py schema` prints the input format. Other commands: `audit`, `validate`,
`versions`, `edit`, `reoptimize`, `restore`, `approve`, `export`.

## Before real use

`approve` rejects a timetable until the input records the school's decisions on:

- hours and teachers that differ between the staffing table and the timetable;
- which groups meet simultaneously, and which teacher takes which group;
- availability of teachers and rooms, fixed lessons, double lessons and gaps;
- bell times, sanitary limits and subject difficulty scores.

Alternating weeks and individual electives are not supported.
