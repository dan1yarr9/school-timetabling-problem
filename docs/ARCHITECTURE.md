# Architecture

Two entry points share the exact arithmetic in `src/metrics.py`:

- `run.py`: the research model, benchmark, evidence checks and web interface.
- `school.py`: the scheduler for a whole school, see [SCHOOL.md](SCHOOL.md).

## Objective

```text
F = wD · D / (2W)  +  wB · B / (W · Mmax)  +  wZ · Z / J
```

| Symbol | Meaning |
| --- | --- |
| `D` | Sum over classes and days of the absolute deviation from the target daily load |
| `B` | Sum of lesson difficulty × period penalty; `Mmax` is the largest penalty |
| `Z` | Adjacent lesson pairs where both difficulties are at least 9 |
| `W` | Total weekly difficulty of all lessons |
| `J` | Classes × adjacent period pairs in the week |
| `w` | 819/2425 for D, 803/2425 for B and Z, from the survey |

The solver minimizes the integer `I = U · F`, where `U` clears all denominators.
Metrics use fractions, so no result depends on floating-point rounding.

## Research flow

```mermaid
flowchart LR
    I[Input JSON] --> S[model.py: CP-SAT or SCIP]
    S --> T[Timetable]
    T --> V[validator.py]
    V --> M[metrics.py]
    M --> R[results/]
    R --> W[Web interface and assistant]
```

`validator.py` does not import the solver model. It checks an exported timetable
against the input, so a modelling error cannot validate itself.

`baseline` mode stops at the first feasible timetable. `optimization` mode
minimizes F until the time limit.

| Status | Meaning |
| --- | --- |
| `OPTIMAL` | Proven minimum. In baseline mode it only means a feasible timetable was found |
| `FEASIBLE` | Valid timetable, optimality not proven |
| `NO_SOLUTION` | Nothing found in time. This does not prove infeasibility |

## Archived results

Files under `results/` are evidence. Do not edit them by hand.

- `school_pilot_2026-09-28/`: the main experiment. `src/pilot_evidence.py` derives
  the numbers used by the site and the assistant.
- `benchmark_600s/`: 36 synthetic runs. `run.py sync-results` regenerates
  `frontend/data.json` and the summary in the README.
- `start_p1_study/`: six runs with every day starting at period 1.
- `src/benchmark_core/`: the model and validator versions used for the archived runs.
