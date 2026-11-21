Review kit for the 28 September 2026 timetable pilot

The two timetable CSVs show 35 day-period rows and six classes. Blank cells
indicate unoccupied slots. The original grid preserves the workbook cell labels.
The optimized grid uses the short Kazakh labels from the comparison export.
Both grids have 197 lessons with exactly the same occupied class slots and
weekly hours by class and subject. The optimized export places a different
subject in 98 slots. The six weekly totals are 34, 32, 33, 34, 31 and 33.

Evidence and verification

  original_grid.csv / optimized_grid.csv   Readable six-class grids
  evidence/before.json / after.json        Complete slot-level lesson exports
  evidence/source_grid.csv                Source extraction for grades 7–11
  evidence/grid_comparison.csv            Lesson changes and source cell references
  evidence/instance.json / result.json    Resolved input and archived solver result
  evidence/reconciliation.csv             Timetable-to-tariff mapping and exceptions
  evidence/reservations.csv               External and fixed candidate resource holds
  evidence/room_type_demand.csv           Subject-level demand before and after
  evidence/*teacher_overlaps.csv          Teacher overlap evidence before and after
  solver_excerpt.txt                      Contiguous excerpt of CP-SAT response
  metrics_exact.json / metrics_by_class.csv
                                          Exact recalculation from lesson exports
  remaining_conflicts.csv                 Class, day, lesson, resource and evidence
  paper_paragraph_kk.txt                  Kazakh paragraph for the paper
  SHA256SUMS                              Per-file integrity manifest

Run these commands from the extracted review_kit directory.

  sha256sum -c SHA256SUMS
  python3 verify_metrics.py

The verification script uses only the Python standard library. It computes
the observed weekly and daily loads, M-weighted period penalty, and adjacent
pairs of subjects with L >= 9 directly from both grid CSVs. It checks that
the occupied subject slots equal the corresponding lesson exports. It takes L,
K, M and objective weights from instance.json. It checks hours, slots and fixed
lessons against that instance. It then compares the resulting metrics with
result.json and compares the exact optimized objective with the solver log.

The per-class F uses the class's observed load W_c and 30 adjacency positions.
The global F uses W = 1674 and 180 adjacency positions. The column
global_F_contribution uses the global denominators and sums exactly to global F.
The six standalone F values use per-class denominators. D_K, B and Z sum
directly across classes. D_K is the D field in the project's metric output.
Decimal columns are rounded displays of the exact fractions.

CP-SAT reported OPTIMAL with objective and best bound both 166937860.
The objective is U * F, with U = 811890000. The resulting lower bound on F
is 8346893/40594500. This certificate applies to the partial pilot below.
The solver's log field "conflicts" describes SAT search, not school conflicts.

Sources and scope

The source is the 28.09 block on sheet "2026-2027 1-тоқсан" in
"расписание 2025-2026.xlsx", header G141 and class grid C144:Q178.
B154 has no period number. Its row position identifies Tuesday lesson 4.
Tariff mappings use "Тариф жоба.2026-2027ж.xlsx", sheet "Лист1".
The workbook hashes and the model profile hash are recorded in result.json.
The kit includes the extracted grids and mapped tariff evidence from the run.

Assumptions and limitations

- Occupancy is fixed to all observed class slots. All classes start at lesson 1
  and retain contiguous daily blocks. Exactly 63 lesson subjects are pinned.
  The model permits at most two sessions of each modeled subject per class
  and day. The hard-subject daily cap is seven. The nominal bell times are inherited from the project profile. Actual bell
  times and breaks were outside the pilot's verification scope.
- Weekly counts follow scheduled class sessions. Parallel teaching hours in the
  draft tariff may describe groups or alternative assignments. With ambiguous
  teachers, the pilot freezes the session and conservatively reserves candidate
  teachers. It uses one class-level record per lesson with no explicit split
  groups. Class and proxy-room sizes use a nominal unit of 1. Real class and
  group sizes, subgroup assignments, actual qualifications and full teacher
  availability or workloads are unverified. The nominal teacher caps of seven
  per day and 35 per week represent the period grid. Additional tariff hours
  may affect actual availability.
- All English and informatics lessons are fixed, as are PE, initial military
  training and other disputed assignments. For 11в, English is fixed at
  Tue 2 and Thu 6, and informatics at Tue 5 and Wed 1. The tariff mentions
  Undaganova and Sholdepbergenova for English and Ibragimova and Aiman for
  informatics. Their simultaneous group assignments are conditional. Under
  that interpretation, Ibragimova overlaps with physics in 7в on Wed 1.
- The pilot reserves grade 7–9 teacher slots from the timetable and draft
  tariff. It also reserves candidates from held ambiguous lessons. The ordinary
  history assignments for 10б and 10в, the allied law/safety entries, and the
  dual Russian assignment in 10в remain unsettled. See reconciliation.csv.
- Laboratory rules use one abstract room each for physics, chemistry and
  biology. A grade 7–9 lesson in that subject blocks the corresponding proxy
  at that slot. The pilot allows at most one of its own lessons per proxy and
  slot. This conservatively constrains like-subject use and assumes separate
  resources by subject. Actual room IDs, shared resources across subjects,
  room capacities and equipment are unverified.
- The PE and informatics slots retain the original demand by class. The sport
  and computer room inventories were unavailable. General room labels in the
  lesson export are placeholders. remaining_conflicts.csv records 13 cases
  of simultaneous PE demand, 15 cases of simultaneous grade 7–9 science
  demand, and the four 11в slots that would need separate assignments if the
  subjects are split. Demand and conditional requirements do not alone prove
  physical room conflicts.
- Instruction medium is modeled as Kazakh. The score for ЗжТ/ЖК is assumed to
  be L = 8, by analogy with the model's law and society category. It is fixed
  in both grids. The separate матем(с) sessions are fixed and use the
  mathematics score L = 11. The same scoring, K, M and metric weights apply
  before and after.
- Remaining teacher records comprise three inferred junior-only overlaps and
  two conditional junior/senior overlaps. A unique row in the draft tariff
  identifies a candidate, with actual assignments or joint lessons still
  requiring confirmation. The optimization and validation establish
  feasibility only for the modeled subset of resource constraints.
