# School Timetabling Problem

**English** · [Қазақша](README.kk.md) · [Русский](README.ru.md)

School timetable optimization with CP-SAT and SCIP. The solver keeps every
lesson and lowers a workload index: uneven days, difficult subjects in late
periods, and difficult subjects back to back.

## Result

Real timetable of 28 September 2026, six classes of grades 10–11, 197 lessons.
63 lessons were fixed, 98 slots changed subject.

| Lower is better | Original | Optimized |
| --- | ---: | ---: |
| **F**, workload index | 0.252984 | **0.205616 (−18.72%)** |
| D, deviation from the daily load profile | 142.8 | 116.8 |
| B, difficulty in late periods | 1538 | 1532 |
| Z, adjacent pairs of difficult lessons | 47 | 23 |

CP-SAT proved this optimal for the pilot model. The model uses notional
laboratory rooms and counts group lessons per class, so the proof does not
cover the school's complete timetable. F is a modelled index, not a
measurement of fatigue.

Synthetic schools with 6, 12 and 24 classes, 600 s per run:

<!-- benchmark:start -->
36 runs, 22 valid timetables. F fell in 10 of 10 comparable pairs, by a median of 30.41%.
Optimality was not proven for any of them.
<!-- benchmark:end -->

Source of each number: [docs/RESULTS.md](docs/RESULTS.md).

## Run

Python 3.12+, Node.js 24, Linux, macOS or WSL.

```bash
git clone https://github.com/dan1yarr9/school-timetabling-problem.git
cd school-timetabling-problem
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
.venv/bin/python run.py serve        # http://127.0.0.1:8000
```

Solve one instance and check the result without the solver:

```bash
.venv/bin/python run.py solve --input data/example_tiny.json --output outputs/tiny \
  --mode optimization --time-limit 30
.venv/bin/python run.py validate --input data/example_tiny.json --schedule outputs/tiny/timetable.json
```

Reproduce the pilot:

```bash
.venv/bin/python scripts/run_school_pilot.py --output outputs/pilot
```

A new run can return a different timetable with the same F.

The chat assistant is optional: copy `.env.example` to `.env` and set
`GEMINI_API_KEY`. It sends the question, chat history and research data to
the Google API.

## Layout

| Path | Contents |
| --- | --- |
| `run.py`, `src/` | Model, independent validator, exact metrics, web API |
| `school.py`, `src/school/` | Scheduler for a whole school, experimental: [docs/SCHOOL.md](docs/SCHOOL.md) |
| `frontend/` | Web interface, in Kazakh |
| `data/` | Synthetic instances and 225 anonymous survey responses |
| `results/` | Solver logs, timetables, validation reports, checksums |

The model and data flow are described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Test

```bash
.venv/bin/python -m pytest -q
.venv/bin/python run.py verify-evidence
.venv/bin/python scripts/verify_research_claims.py
npm run check --prefix frontend && npm test --prefix frontend
```

No license has been chosen yet.
