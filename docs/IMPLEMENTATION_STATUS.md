# School-wide v2 implementation status

## Research paper and site (RKNP_11B_QR, 2026-12-15)

This section covers the research instrument, not the school-wide scheduler below.

- `docs/final paper.pdf` is the anonymized public copy of RKNP_11B_QR (18 pages in Microsoft Word, SHA-256 in `results/provenance/papers.json`). The previous copy is preserved byte for byte in Git history (`git show d206dc0:'docs/final paper.pdf'`).
- The home page leads with the school pilot: 197 preserved slots, F −18.72%, 47 → 23 adjacent difficult pairs, CP-SAT OPTIMAL with objective = best bound = 166937860. Each class shows its original and optimized timetables side by side; 11 «Б», the class with the largest relative reduction (−29.38%), is selected by default. The synthetic S6/S12/S24 results are a separate supplementary section; the published 36-run dataset is the default there, the P1 study stays available as a separate dataset.
- The assistant knows the pilot, survey and paper section index and distinguishes the main experiment from the supplementary ones. Regression tests cover typical reviewer questions without calling Gemini.
- `scripts/verify_research_claims.py` checks 106 claims; see `docs/RESEARCH_EVIDENCE.md`.
- Open: the author's 17-page layout differs from Word's 18-page rendering; the survey form behind the second QR code still accepts responses.

## Implemented

- Private workbook discovery by structure, edition selection, cell-level reconciliation, and bilingual review.
- Normalized schema, school profile, data audit and a readiness gate based on approvals and source fingerprints.
- Global sparse CP-SAT scheduling, independent validation, exact AD/B/Z and separate absolute operational measures.
- Russian and Kazakh timetable workbooks, XLSX reimport, manual movements and fixed slots, stability-aware reoptimization, approved and draft revisions, and restoration.
- Local administrative views for source review, policy review, search progress, school and resource schedules, metrics, and exports.
- Deterministic constraint fixtures and a 15-class integration test with a known synthetic feasible reference and most slots pinned. The standalone benchmark below allowed every block to move.

## Updated baseline and necessary resource checks

The confirmed grid `S6-R144` supplies 490 class periods across 35 weekly slots. There are 72 additional language-room visits, 36 English and 36 Russian. At least 37 visits must use another class's released room if all groups meet simultaneously. Under the concurrent scenario the original grid exposes 89 released home room slots over the week. A maximum per-slot matching covers 70 of 72 visits even with full room availability and without physical headcount limits. Relaxing all 35 nonteaching class slots to capacity gives a weekly upper bound of 124 visits, including the free room, 45 PE releases and 9 labor releases. This bound does not prove time-and-resource feasibility.

The computer room needs 16 slots for split groups and up to 19 with the two unsplit classes. Labor requires nine slots in each room. The gym needs 45 class slots versus a weekly ceiling of 70. In the source grid the observed peaks are one computer group, one booking in each labor room and two gym classes. Tariff class allocations after reconstruction have a highest documented individual load of 34 over 35 slots. Extra assignments and teacher availability are pending.

- Tuesday, period 5, `F155/J155/L155`: 8а Russian, 9б English and 10а English compete for one free room. All 15 classes are in session, none offsite. 11в is split for IT with group 2 at home. The simultaneous scenario is short two rooms.
- Wednesday, period 7, `E164/K164/N164`: 7в English and Russian for 9в and 10в fit across the free room and homes released after class. Owners already finished are 7а, 8а, 8в, 9б and 11б. The 9в and 10в Russian teacher conflict is separate and depends on synchronous delivery.
- Documented teacher overlaps span nine slots, five of which involve whole classes only. For example, Tuesday period 1 has the same mathematics teacher for 8а and 8б. Wednesday period 1 has an additional conditional physics/informatics overlap following the B29:B31 restoration. The updated baseline JSON records all source cells. No source lesson was moved.

## Run on the ҮОЖ 2026-2027 invariant load (synthetic teachers)

**This run does not show an improvement over the school timetable.** Every teacher in its input was a synthetic placeholder, which made the search much easier than the real problem. Replayed against the tariff teachers described in the next section, the optimized timetable has 81 teacher conflicts across 27 teachers. The source grid has 9.

The grid now holds 474 class lessons: 31 per week in grades 7–8, 32 in grade 9, 34 in 10а and 11а and 31 in the other classes. ЗжТ/ЖК and profile or olympiad hours stay outside it. The input came from `school.py synthetic` with edition S6-R144 and the same draft assumptions as the runs below. CP-SAT 9.15.6755 used eight workers, seed 17 and a 120-second search limit with the aggregate language-room pool.

| Measure | Observed |
| --- | ---: |
| Class lessons / blocks | 474 / 474 |
| Total variables / constraints before presolve | 16,212 / 23,914 |
| Search workflow | 116.489 s |
| Process wall time / peak RSS (GNU time) | 2:12.16 / 1,105,360 KiB |
| Status | FEASIBLE |
| Objective / best bound | 3,603,777,242 / 2,639,657,700 |
| Relative gap | 26.75% |
| Independent validation / XLSX round trip | VALID, 0 errors / VALID, 0 errors |

Stages: feasibility 13.86 s (UNKNOWN), primary index 60.21 s, daily peak 7.92 s, fairness 12.69 s, changes 12.64 s and teacher gaps 8.99 s, all FEASIBLE. Pupil gaps and preferences were skipped within the limit.

| Calculated metric | Source grid on the same load | Optimized |
| --- | ---: | ---: |
| AD | 433.42 | 304.58 |
| B | 3,556 | 3,561 |
| Z | 119 | 62 |
| F | 0.251172 | 0.204055 |
| Daily peak | 65 | 63 |
| Class peak spread | 8 | 4 |
| Changed blocks | — | 387 of 474 |

F decreased by 18.76% for the synthetic problem only. Teacher gaps and teacher conflicts from this run are omitted because they described placeholder teachers. Local artifacts are in `outputs/school-v2-plan/`.

## Tariff teachers in the experimental input

`school.py synthetic` with workbook inputs now takes a teacher from the tariff wherever reconciliation is unambiguous. On edition S6-R144 this covers 541 of 571 teaching hours with 37 teachers. Placeholders remain for 30 hours of technology, history, law and Kazakh. Group order within a tariff pair is arbitrary, which does not change teacher conflicts while groups are synchronous. The heaviest loads are 34 and 33 hours over 35 slots.

Checked on this input without a search, the source grid has 9 teacher conflicts, two language groups without a room on Tuesday period 5 and 134 teacher gaps. **The solver has not been run on this input**, so feasibility and any improvement are unknown.

## Updated experimental runs (490-lesson load, superseded)

Baseline class placements were used as a hint and all blocks were free to move. Teachers, availability, sync policy, bells and operational limits used the draft assumptions in the generated input. Each experiment used eight workers, seed 17 and a 120-second search limit.

| Measure | Explicit rooms | Interchangeable room pool |
| --- | ---: | ---: |
| Class lessons / blocks / assignments | 490 / 490 / 587 | 490 / 490 / 587 |
| Time variables | 6,860 | 6,860 |
| Room choice variables | 13,650 | 0 |
| Total variables before presolve | 29,752 | 17,452 |
| Constraints before presolve | 26,818 | 25,533 |
| Model construction | 0.290 s | 0.206 s |
| Search workflow | 119.231 s | 117.208 s |
| Peak process RSS | 1,556,996 KiB | 1,156,820 KiB |
| Status | FEASIBLE | FEASIBLE |
| Objective / best bound | 4,012,148,230 / 2,396,576,340 | 3,608,581,566 / 2,803,829,558 |
| Relative gap | 40.27% | 22.30% |
| Independent validation errors | 0 | 0 |

| Calculated metric | Actual baseline class grid | Aggregated experiment |
| --- | ---: | ---: |
| AD | 413.86 | 266.38 |
| B | 3,842 | 3,772 |
| Z | 122 | 51 |
| F | 0.258310 | 0.197352 |
| Daily peak | 65 | 66 |

The aggregate run assigned 50 language group occurrences to released home rooms and 22 to the permanent free room. Its F decreased by 23.60%. The calculated daily peak increased by one. Both the independent validator and XLSX round trip passed. The primary search was feasible and the peak stage ran at the fixed primary value. The outcomes are not mathematical optimality certificates or evidence of actual student outcomes.

The local updated artifacts are in `outputs/school-v2-update/for-school/` and `outputs/school-v2-update/final-run/`. See [DEPLOYMENT.md](DEPLOYMENT.md) for reproducible commands.

## Earlier school-scale benchmark before the updated split and room rules

Run on an Intel Core i5-13420H in WSL2 with approximately 7.6 GiB visible RAM. CP-SAT 9.15.6755 used eight workers, seed 17 and a 120-second search budget. The source was the anonymized 28 September grid for curriculum hours with synthetic teacher, room, group and policy attributes.

| Measure | Observed |
| --- | ---: |
| Classes / rooms | 15 / 20 |
| Class lessons / teaching blocks | 490 / 490 |
| Whole and subgroup resource assignments | 519 |
| Time variables / total variables | 6,860 / 15,502 |
| Constraints before presolve | 22,118 |
| Model construction | 0.157 s |
| Solve workflow | 117.151 s |
| Peak process RSS (GNU time) | 1,140,316 KiB |
| Overall result | FEASIBLE |
| Primary integer objective | 3,456,923,976 |
| Primary best bound | 2,781,486,270 |
| Primary relative gap | 19.54% |
| Independent placement validation | VALID, 0 errors |
| Production approval | unavailable for this draft |

Stage times were 15.149 s for initial feasibility (UNKNOWN), 78.077 s for the primary index (FEASIBLE), and 23.829 s for the secondary daily peak (FEASIBLE at fixed primary objective). The daily peak was 63 with a stage bound of 50. Secondary criteria below peak did not run within this search. GNU time recorded 130.09 s process wall time including startup, reporting and the testing environment. Detailed local artifacts are `outputs/school-v2/benchmark.json` and `outputs/school-v2/benchmark-memory.txt`. Use the benchmark command in [DEPLOYMENT.md](DEPLOYMENT.md) to repeat with the same scenario and solver parameters.

| Calculated metric | Historical slot reference | Synthetic optimized |
| --- | ---: | ---: |
| AD | 413.86 | 372.68 |
| B | 3,842 | 3,733 |
| Z | 122 | 36 |
| F | 0.258310 | 0.189058 |
| Daily peak | 65 | 63 |
| Class peak spread | 8 | 4 |
| Teacher gaps | 227 | 207 |
| Pupil track gaps | 0 | 0 |

The relative change in F is −26.81%. The comparison uses the same synthetic difficulty and resource mapping. The historical grid is a placement reference and may violate synthetic resource constraints. The index estimates modelled load. Student outcomes were outside this trial.
