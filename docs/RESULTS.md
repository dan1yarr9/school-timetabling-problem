# Results and sources

One read-only command recomputes every number below and exits with 1 on a
mismatch:

```bash
.venv/bin/python scripts/verify_research_claims.py
```

## School pilot

Files are in `results/school_pilot_2026-09-28/`.

| Result | Source | Exact value |
| --- | --- | --- |
| 197 lessons; slots and weekly hours preserved | `original_grid.csv`, `optimized_grid.csv` | |
| 63 fixed lessons | `evidence/instance.json` | |
| 98 slots changed subject | both grids | |
| F reduced by 18.72% | grids, `evidence/instance.json` | 10269749/40594500 → 8346893/40594500 |
| D 142.8 → 116.8 | same | 714/5 → 584/5 |
| B 1538 → 1532 | same | |
| Z 47 → 23 | same | |
| 93.2% of the reduction comes from Z | same | 93.21% |
| Proven optimal: objective = best bound | `solver_excerpt.txt` | 166937860 |
| 45 s limit, 8 workers | `evidence/result.json` | |
| Largest reduction, 11 «Б»: 29.38% | grids | F 0.261525 → 0.184700 |

In 11 «Б» B rises from 214 to 228. The falls in D (26.48 → 13.44) and
Z (10 → 3) outweigh it.

## Survey weights

Source: `data/survey.csv`, 225 responses, six distinct questions.

| Result | Exact value |
| --- | --- |
| Cronbach's α = 0.917687 | 208939/227680 |
| wD, wB, wZ | 819/2425, 803/2425, 803/2425 |

Weights are normalized means of three questions. Which question belongs to which
component is the author's choice, not an estimated coefficient.

## Synthetic schools

Source: `results/benchmark_600s/`.

| Result | Value |
| --- | --- |
| Valid timetables | 22 of 36: CP-SAT 17/18, SCIP 5/18 |
| F fell in every comparable pair | 10 of 10, over 8 instances |
| Median reduction | 30.41% |
| Lowest F | 0.192574, S6_202 with CP-SAT |
| SCIP gap, S6_101 and S6_202 | 0.729%, 0.886% |

These pairs compare a first feasible timetable with 600 s of optimization, so
30.41% is not comparable with the pilot's 18.72%.
