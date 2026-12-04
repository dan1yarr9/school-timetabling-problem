# School-wide scheduling architecture

## Entry points

Research mode uses `run.py`, the existing CP-SAT and SCIP formulations, datasets, validator, and dashboard. School-wide scheduling uses `school.py` and `src/school/`. It shares the exact arithmetic in `src/metrics.py` and the research difficulty lookup in `src/config.py`. Difficulty values and normative parameters in the school file receive separate approvals.

```mermaid
flowchart LR
    W[Private XLSX workbooks] --> A[Workbook adapter and reconciliation]
    A --> J[School review template]
    J --> N[Approved normalized school data]
    N --> C[Input audit]
    C --> S[Global CP-SAT]
    S --> V[Independent validation]
    E[Manual edit or imported placement] --> V
    V --> D[(Immutable SQLite versions)]
    V --> X[Russian and Kazakh XLSX]
    D --> E
    D --> S
    D --> X
```

## Input and time model

`workbooks.py` identifies schedule grids by weekday, class headers and row ranges. It reports the date, quarter and source coordinates when available. It translates local subject abbreviations, reconciles timetable and tariff rows, and pseudonymizes teacher identities in workbook order. Unresolved records remain issues. A selected workbook can seed curriculum counts and unique whole-class tariff matches in a review template. Confirmed curriculum, teacher hours and block bindings are independently represented in the normalized file. Explicit source deviations require recorded review.

`schema.py` checks types and prohibits extra fields. `audit.py` checks references, duplicates, room identity, pupil partitions, course and teacher totals, configuration, and readiness. `layout.py` derives time occupancy from course bindings and subgroups. Pupil tracks are groups of pupils who share all asynchronous group assignments. School-wide optimization treats one whole-class or synchronous session as one occurrence per represented class. Asynchronous sessions cover their subgroup and count toward each pupil's approved weekly plan. A joint PE block represents two classes and one teacher occurrence.

The model uses a Boolean per eligible series and time slot. Occurrences in an interchangeable series share time variables. Each fixed occurrence has a separate time decision restricted to its recorded slot. Teachers and specialized/whole-class rooms are constants in approved bindings. Only language group 1 can choose a different room. CP-SAT enforces exclusive teachers and pupil tracks, room concurrency, pupil capacity, availability, fixed blocks, lesson adjacency, and daily and weekly requirements. The independent validator traverses the input and each placed block without using CP-SAT or the solver's admissible-slot builder.

## Dynamic room availability

Let `x[b,s]` place a series occurrence at slot `s`. For owning class `c`, `O[c,s]` is true only if every pupil track occupies a PE or labor block at `s`. Let `A[c,s]` mean at least one track has a lesson earlier that day and `N[c,s]` mean some track has a lesson at `s` or later that day. The release is

```text
R[c,s] = O[c,s] OR (A[c,s] AND NOT N[c,s]).
```

In the explicit model, a dynamic language occurrence has one room variable for each eligible free or other home room at that slot. The variables sum to `x[b,s]`. Guest bookings are subject to the room's slot availability and pupil capacity. For a home room, every guest booking implies `R[c,s]`. Fixed and guest bookings share the same occupancy limit. School, teacher, room and grade limits are independent. A borrowed classroom cannot make its owner offsite, so simultaneous language groups cannot release each other's rooms.

For a uniform pool with no individual room calendars, capacities, limits or unrelated room use, the solver aggregates language bookings at the slot:

```text
sum(language x[b,s]) <= count(free rooms) + sum(R[c,s]).
```

For any placed borrower, its own home cannot be released at that slot, since it is currently attending a language lesson. All borrowers therefore have the same released pool. A maximum matching reconstructs and persists the concrete room for each occurrence. The independent validator recomputes release using the final actual per-track placements and checks the resulting assignments. Any room-specific eligibility switches the solver to explicit assignment automatically.

## Objective and search

AD is the sum of daily absolute deviations from each track's share of weekly difficulty. B is the difficulty-weighted period penalty. Z counts consecutive pairs with both scores at least 9. With whole and synchronous classes, each class contributes once, preserving the research formulation. With asynchronous classes, the same formula is evaluated over distinct pupil tracks. Each track contributes once. Comparisons require identical track partitions and difficulty mappings. This is a modelled index.

The primary objective is the existing exact integer objective `I = U × F`, with configurable AD/B/Z weights. Optional secondary criteria are solved in the configured order, with previous criteria fixed at attained values. Secondary search can follow a primary `FEASIBLE` incumbent and remains conditional on that incumbent. A secondary search stops the sequence if its optimum is unproven. Reoptimization places changes first among secondary criteria. Changes count comparable block occurrences whose time slot changes. The extracted occurrence IDs retain existing times where interchangeable placements permit it.

The solver applies availability and fixed times before creating variables. It uses a short feasibility stage when no valid reference exists, then optimizes with reference hints and a shared search budget. A valid incumbent from an earlier stage is retained across timeouts. Results distinguish the overall status, individual stage statuses, primary bound and primary gap. With multiple workers, the seed alone does not guarantee repeatability.

## Outputs and state

`validation.py` checks full placements regardless of origin. `excel.py` exports school and class schedules, teacher and room views, separate load totals, validation, a baseline comparison and an editable placement sheet. The editable sheet is bound to the normalized input fingerprint and stores an explicit `room_id` for dynamic language occurrences. Teachers and pupils use pseudonymous identifiers. Failed manual edits leave the previous version intact. `versions.py` uses SQLite transactions, parent checks and immutable snapshots for edits, approval, restoration and reoptimization. A new revision of an approved version requires its own approval.

The optional admin service binds to loopback and serves its static interface from `frontend/admin/`. It delegates to the same import, solver, validator, version store and exporter as the CLI. The research frontend build is independent.
