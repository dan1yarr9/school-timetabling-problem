# Start-at-P1 study

Optional policy `start_at_first_period=true`; default behavior is unchanged.
For every class and active school day, both backends add `o[c,d,P1] = 1`.
With contiguous blocks, 30 weekly lessons and daily minimum six, this setup
forces `1111110`. No timetable shifting or resource redesign is used.

Six final runs use input copies in `data/start_p1_study/instances/`, solver seed 17,
CP-SAT four / SCIP one worker. All have a 600-second maximum; baseline stops at
the first feasible solution without minimizing F. The final SCIP baseline also
supplied the extended feasibility check and was retained once. Additional sanity
diagnostics are preserved under `sanity/`.

The summaries retain both native-log and API bounds/times. Actual computation
wall time is derived from execution UTC timestamps; raw monotonic times are retained.

Environment: Python 3.12.3, OR-Tools 9.15.6755, SCIP 10.0.0 [LP solver: SoPlex 8.0.0];
Linux-6.18.40.1-microsoft-standard-WSL2-x86_64-with-glibc2.39; CPU affinity 12, quota `max 100000`.

| Instance | Backend | Mode | Status | Validation | F | D | B | Z | gap % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S6_202 | CP-SAT | baseline | OPTIMAL | VALID | 0.266547 | 213.34 | 1300 | 57 | — |
| S6_202 | CP-SAT | optimization | FEASIBLE | VALID | 0.194393 | 96.96 | 1294 | 25 | 34.946 |
| S6_101 | SCIP | baseline | OPTIMAL | VALID | 0.270377 | 241.72 | 1307 | 57 | — |
| S6_101 | SCIP | optimization | NOT_SOLVED | NO_SOLUTION | — | — | — | — | — |
| S6_101 | CP-SAT | optimization | FEASIBLE | VALID | 0.193257 | 77.68 | 1303 | 25 | 34.563 |
| S6_303 | CP-SAT | optimization | FEASIBLE | VALID | 0.192986 | 94.08 | 1301 | 24 | 34.472 |

5/6 final runs produced VALID timetables. Every successful
timetable (including the successful sanity output) passed the independent validator
and explicit all-class/all-day P1,
`1111110`, no-gap and synchronized-group checks. Details and rational metrics
are in `summary.json`, `summary.csv`, and each run's `start_p1_check.json`.
