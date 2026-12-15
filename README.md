# School Timetabling Problem

**English** · [Қазақша](README.kk.md) · [Русский](README.ru.md)

Generate school timetables with CP-SAT or SCIP, verify constraints independently,
and compare schedules using exact workload metrics. The web interface and the
optional Gemini assistant use Kazakh.

## Quick start

Use Python 3.12 or later, Node.js 24, and npm on Linux, macOS, or WSL.

```bash
git clone https://github.com/dan1yarr9/school-timetabling-problem.git
cd school-timetabling-problem
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
.venv/bin/python run.py serve
```

Open http://127.0.0.1:8000. The server checks the data and builds the interface.
In Codespaces, pass `--host 0.0.0.0` and forward port 8000.

To enable chat, copy `.env.example` to `.env` and set `GEMINI_API_KEY`. The
solver and saved evidence work without Gemini. Chat requests can send the
question, conversation history, selected research data, the school pilot
summary, the paper's section index and excerpts from up to four pages of the
paper to the Google API.

## Research at a glance

The paper ([`docs/final paper.pdf`](docs/final%20paper.pdf), version
RKNP_11B_QR, 18 pages) has one main experiment and supplementary ones.
Every number below is recomputed from the archived evidence by
`scripts/verify_research_claims.py`; [docs/RESEARCH_EVIDENCE.md](docs/RESEARCH_EVIDENCE.md)
maps each claim to its page, source file and check.

**Main experiment: the school pilot (paper sections 2.1–2.3).** The school's
real timetable of 28 September 2026 for six grade 10–11 classes was
re-optimized with CP-SAT. All 197 occupied lesson slots and the weekly hours
of every subject were kept; 63 lessons were fixed and 98 slots received a
different subject.

| Metric (lower is better) | Original | Optimized |
| --- | ---: | ---: |
| F, weighted objective | 0.252984 | 0.205616 (−18.72%) |
| D_K, deviation from the daily target profile | 142.8 | 116.8 |
| B, period penalty of difficult subjects | 1538 | 1532 |
| Z, adjacent pairs of difficult lessons | 47 | 23 |

CP-SAT (45 s limit, 8 workers) returned `OPTIMAL` with objective = best bound
= 166937860 (U = 811890000, so F = 8346893/40594500). Equality of the two
numbers proves that no timetable satisfying the pilot model has a lower F.
The proof covers the pilot model (fixed lessons, notional laboratory rooms,
class-level counting), not the school's complete timetable. About 93.2% of the
F reduction comes from Z. The largest relative reduction is in 11 «Б»
(F 0.261525 → 0.184700, −29.38%; Z 10 → 3), where B rose from 214 to 228: the
falls in D_K and Z outweigh that increase.

**Supplementary experiments: synthetic schools S6/S12/S24 (section 2.4).**
36 runs (3 sizes × 3 seeds × CP-SAT/SCIP × baseline/optimization), 22 VALID
(CP-SAT 17/18, SCIP 5/18). Optimization lowered F in all 10 comparable pairs
over 8 instances: median 30.41%, mean 29.19%, minimum F 0.192574
(S6_202, CP-SAT optimization). These pairs compare a first feasible timetable
with a 600 s optimization, so the median is not comparable with the pilot's
18.72%. No synthetic optimization run proves a global optimum; the SCIP gaps
for S6_101 and S6_202 are 0.729% and 0.886%.

Weights wD = 819/2425 and wB = wZ = 803/2425 come from 225 survey responses
(six unique items, Cronbach α = 0.917687). F is a modelled index: a lower F
does not demonstrate reduced fatigue or any health effect.

## School pilot

The home page leads with the pilot: key results, the optimality certificate,
and the original and optimized timetables side by side for each class (11 «Б»
by default), with the changed slots highlighted. The synthetic experiments
are a separate section at `/#overview`.

[Anonymized input extracts](docs/pilot/) use consistent teacher codes to preserve
assignment and overlap checks. The review kit includes both grids, model
inputs, validation results, and exact metrics.

```bash
.venv/bin/python scripts/verify_research_claims.py   # read-only, exit 1 on any mismatch
(cd results/school_pilot_2026-09-28 && sha256sum -c SHA256SUMS)
.venv/bin/python scripts/run_school_pilot.py --output outputs/pilot-new
```

`results/school_pilot_2026-09-28/verify_metrics.py` is part of the checksummed
review kit. It rewrites `metrics_exact.json` and `metrics_by_class.csv` when
run, so run it only in a copy of the kit (on Windows it writes CRLF line endings,
which break the checksums). The archived pilot and a fresh run can have different
timetables with the same objective value.

## Paper and provenance

`docs/final paper.pdf` is the anonymized public copy of RKNP_11B_QR, exported
by Microsoft Word; [results/provenance/papers.json](results/provenance/papers.json)
records its SHA-256, the conversion, the anonymization and the superseded copy.
`scripts/prepare_paper.py` extracts the page text for the assistant and checks
each table-of-contents entry against the heading in the PDF; interface page
links come from that index. The historical checksum manifests retain the
original hashes, and the historical PDFs have
[their own checksums](results/provenance/anonymized-papers.json).

## Benchmark results

<!-- benchmark:start -->
36 runs; 22 independently VALID timetables. CP-SAT: 17/18 VALID (baseline 9/9, optimization 8/9).

Optimization improves F in all 10/10 comparable pairs; median improvement **30.41%**. Minimum observed F: **0.192574** (`S6_202_CP-SAT_optimization`). No optimization run proves global optimality.
<!-- benchmark:end -->

The separate P1 study has five valid timetables from six runs. Its best
archived result is S6_303 / CP-SAT / optimization with F = 0.192986.
A feasible result satisfies the validated constraints. A no-solution result
means the run produced no timetable within its budget.

## Checks

```bash
.venv/bin/python scripts/verify_research_claims.py
.venv/bin/python -m pytest -q
.venv/bin/python run.py verify-evidence
.venv/bin/python scripts/check_offline.py
npm run check --prefix frontend
npm test --prefix frontend
npm run build --prefix frontend
```

For browser tests, start the server in another terminal and run
`npx --prefix frontend playwright install chromium` followed by
`npm run test:browser --prefix frontend`. Set `TIMETABLE_FULL_REPRO=1` to
include the 600-second solver test.
