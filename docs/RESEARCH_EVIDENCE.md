# Research evidence map

This document is for a reviewer opening the repository for the first time. It
maps each key claim of the paper to the page where it is stated, the file that
holds the evidence, and a command that checks it independently.

- Paper: [`docs/final paper.pdf`](final%20paper.pdf), version **RKNP_11B_QR**,
  18 pages, SHA-256 `93adce2573a94918103d4c367712a0cfb449eed082873db5066675cda2bbc8b7`
  (recorded in [`results/provenance/papers.json`](../results/provenance/papers.json)).
- One command checks every row below and exits with status 1 on any mismatch:

  ```bash
  .venv/bin/python scripts/verify_research_claims.py
  ```

  It is read-only. It recomputes the school pilot from the two grid CSVs with
  the functions of the archived review-kit validator, reads the CP-SAT log,
  reanalyses the survey CSV, reloads all 36 synthetic runs with checksum
  verification, and checks that the assistant's paper context matches the PDF.

Page numbers are those of the distributed PDF as rendered by Microsoft Word.
They are derived automatically by `scripts/prepare_paper.py`, which fails if a
table-of-contents entry and its heading disagree. The author's description
assumed 17 pages; in Word, section 2.2 ends with three paragraphs on page 14,
which moves the later sections by one page (see "Known differences" below).

## Main experiment: school pilot (28 September 2026)

`P` = `results/school_pilot_2026-09-28/`.

| Paper claim | Section, page | Source file | Independent check | Expected result |
| --- | --- | --- | --- | --- |
| 197 lessons in six classes (34, 32, 33, 34, 31, 33) | Annotation p. 3; 2.1 p. 13 | `P/original_grid.csv`, `P/optimized_grid.csv`, `P/evidence/instance.json` | Count occupied cells per class in both grids | 197 before and after; per class as stated |
| Occupied slots and weekly hours of every subject preserved | 2.1 p. 13; conclusion p. 17 | same grids | Compare the sets of occupied (class, day, period) and the (class, subject) counters | Identical sets and counters |
| 63 fixed lessons | 2.1 p. 13 | `P/evidence/instance.json` (`fixed`) | Count fixed entries; check each keeps its subject in both grids | 63; all kept |
| 98 slots with a changed subject | Site; `P/README.txt` | grids resolved to model subjects via `P/evidence/pilot_inputs.csv` | Count slots whose model subject differs | 98 (10а 21, 10б 16, 10в 9, 11а 20, 11б 16, 11в 16) |
| W = 1674, J = 180 | 2.2 p. 13 | `P/evidence/instance.json`, `P/evidence/result.json` (`scale`) | Sum of L·h; 6 classes × 30 adjacent period pairs | 1674; 180 |
| F 0.252984 → 0.205616 | Annotation p. 3; table 3 p. 13 | grids + `instance.json` (L, K, M, weights) | Exact rational recomputation of formulas (6)–(11) | `10269749/40594500` → `8346893/40594500` |
| F reduced by 18.72% | Annotation p. 3; conclusion p. 17 | same | (F₀ − F₁)/F₀ · 100 | 18.723496% |
| D_K 142.8 → 116.8, B 1538 → 1532 | Table 3 p. 13; conclusion p. 17 | same | Recomputation | 714/5 → 584/5; 1538 → 1532 |
| Adjacent difficult pairs 47 → 23 | Annotation p. 3; table 3 p. 13 | same | Count adjacent pairs with L ≥ 9 | 47 → 23 |
| About 93.2% of the gain comes from Z | 2.2 p. 14; conclusion p. 17 | same | w_Z·(Z₀ − Z₁)/J ÷ (F₀ − F₁) | 93.21% |
| CP-SAT status OPTIMAL | 2.2 p. 13 | `P/solver_excerpt.txt`, `P/evidence/result.json` | Parse `status:` in the log | OPTIMAL |
| Objective = best bound = 166 937 860 | 2.2 p. 13 | `P/solver_excerpt.txt` | Parse `objective:` and `best_bound:`; compare with U · F₁ | 166937860 = 166937860 = 811890000 · 8346893/40594500 |
| 45 s limit, 8 workers | 2.2 p. 13 | `P/evidence/result.json` | Read `time_limit`, `workers` | 45, 8 |
| Largest relative reduction in 11 «Б»: 29.38% | 2.3 p. 15 | grids | Relative F reduction of every class; take the maximum | 11б, 29.375920% |
| 11 «Б»: 31 lessons, 16 changed slots | 2.3 p. 15 (tables 4–5) | grids | Count | 31; 16 |
| 11 «Б»: F 0.261525 → 0.184700, D_K 26.48 → 13.44, B 214 → 228, Z 10 → 3 (−70%) | 2.3 p. 15; table 3 p. 13 | grids | Recomputation | as stated; B increases |
| F decreased in every class | Conclusion p. 17 | grids | Compare F per class | 6 of 6 |

The B increase in 11 «Б» is a genuine trade-off of the weighted objective: in
units of F, the B term grows by 0.008780 while the D_K and Z terms fall by
0.008341 and 0.077265, so the net change is −0.076825. The site shows these
contributions for each class.

**Scope of the optimality proof.** It holds for the pilot model: 63 fixed
lessons, one notional room each for physics, chemistry and biology, class-level
counting of group lessons, and the input weights and profiles. It is not a
proof of optimality for the school's complete timetable, and a lower F is a
modelled index, not a measured reduction of fatigue (conclusion, p. 17).

## Weights and survey

| Paper claim | Section, page | Source file | Independent check | Expected result |
| --- | --- | --- | --- | --- |
| 225 responses, six unique items (last column duplicates Q6) | 1.2 p. 10; table 2 p. 11 | `data/survey.csv` | `src/survey.py` `analyze()` | N = 225; 6 items; column 7 removed |
| Cronbach α = 0.917687 | 1.2 p. 10 | `data/survey.csv` | `analyze()` | 208939/227680 = 0.917687 |
| wD = 819/2425, wB = wZ = 803/2425 | Table 2 p. 11; formula (11) p. 10 | `data/survey.csv`, `src/survey_weights.json` | Means of Q3, Q2, Q1 divided by their sum | exact fractions; sum 1 |
| The pilot used these weights | 2.1 p. 13 | `P/evidence/instance.json` | Compare `weights` | identical |

The item-to-component mapping (Q1→Z, Q2→B, Q3→D) is a transparent heuristic
(p. 11). The weights are not estimated psychological coefficients.

## Supplementary experiments: synthetic schools S6/S12/S24

| Paper claim | Section, page | Source file | Independent check | Expected result |
| --- | --- | --- | --- | --- |
| 36 runs | 2.4 p. 16 | `results/benchmark_600s/` | `benchmark.load_runs(verify=True)` (checksums, re-validation) | 36 |
| 22 VALID | 2.4 p. 16 | same | Count `validation_status == VALID` | 22 |
| CP-SAT 17/18, SCIP 5/18 VALID | Table 6 p. 16 | same | Count by backend | 17/18; 5/18 |
| Improvement in all 10 comparable pairs, 8 instances | Conclusion p. 17 | same | Pair baseline and optimization of the same instance and backend; recompute (F_b − F_o)/F_b | 10 of 10 > 0; 8 instances |
| Median 30.41% (mean 29.19%, not stated in the paper) | Conclusion p. 17 | same | Exact median and mean of the 10 rational improvements | 30.41%; 29.19% |
| Minimum F = 0.192574 (S6_202) | 2.4 p. 16 | same | Minimum F among VALID runs | 36285233/188422500, S6_202_CP-SAT_optimization |
| SCIP gaps 0.729% and 0.886% | 2.4 p. 16 | same | `gap` of S6_101 and S6_202 SCIP optimization | 0.729%; 0.886% |
| No global optimum proven in the synthetic series | 2.4 p. 16 | same | No optimization run has native status OPTIMAL | true (FEASIBLE or no solution) |

Synthetic baseline runs stop at the first feasible timetable; their solver
status OPTIMAL refers to a feasibility model with objective 0 and proves
feasibility only. `first_solution_time` is measured by a Python clock and
`solve_time` by the CP-SAT wall clock, so a baseline's first-solution time can
exceed its solve time by a fraction of a second. NO_SOLUTION means no timetable
within the time limit, not a proof of infeasibility. VALID means the
independent validator accepted the exported timetable.

The separate P1 study (`results/start_p1_study/`, six runs) and the binary
day-pattern analysis are technical studies kept for reproducibility. They are
not part of the claims above.

## Paper, assistant context and site

| Claim | Source file | Independent check | Expected result |
| --- | --- | --- | --- |
| The public PDF is the recorded version | `docs/final paper.pdf`, `results/provenance/papers.json` | SHA-256 | matches `papers.json` |
| The assistant uses the current paper | `src/paper_context.json` | Hash equals the PDF; `scripts/prepare_paper.py --check` | identical |
| Interface page links match the PDF | `frontend/public/paper-index.json` (built) | Built from `paper_context.json` by `scripts/build_frontend.py` | sections and anchors as in this file |
| The site and assistant use the same pilot numbers | `src/pilot_evidence.py` | `verify_research_claims.py` compares its output with the recomputation | identical |
| No author in PDF metadata | `docs/final paper.pdf` | `pypdf` metadata | empty `/Author` |

## Known differences between the DOCX and this distribution

1. **Pagination.** The author's description assumes 17 pages. Microsoft Word
   renders the unchanged DOCX as 18 pages: 2.2 continues on page 14, 2.3 starts
   on page 15, 2.4 on page 16, the conclusion with both QR codes is on page 17
   and the references on page 18. The text was not reflowed to force 17 pages.
2. **Table-of-contents bookmark.** In the source DOCX the КІРІСПЕ entry points
   to the first essay paragraph, so Word prints page 5. The public copy moves
   the bookmark to the heading (page 6); no visible text changed.
3. **Anonymization.** The public copy removes the student's and supervisor's
   names from the cover page and the author from the document properties. The
   private DOCX is unchanged.
4. **QR codes.** One opens the canonical repository
   `https://github.com/dan1yarr9/school-timetabling-problem`. The other opens the
   public Google Forms summary of the survey. The form has six Likert items and
   no name or e-mail field, so it exposes no personal data, but it still accepts
   responses and offers a CSV download; new submissions would change its totals
   relative to the archived 225 responses.
