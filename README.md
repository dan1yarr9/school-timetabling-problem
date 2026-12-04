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
question, conversation history, selected research data, and excerpts from up to
three pages of the paper to the Google API.

## School pilot

The home page compares the original and optimized timetables for six grade
10–11 classes from the September 28, 2026 pilot. The comparison preserves the
observed class slots and weekly subject hours. The model covers the resource
constraints documented in the review kit. Open `/#overview` for the synthetic
benchmarks.

[Anonymized input extracts](docs/pilot/) use consistent teacher codes to preserve
assignment and overlap checks. The review kit includes both grids, model
inputs, validation results, and exact metrics.

```bash
(cd results/school_pilot_2026-09-28 && sha256sum -c SHA256SUMS && python3 verify_metrics.py)
.venv/bin/python scripts/run_school_pilot.py --output outputs/pilot-new
```

The archived pilot and a fresh run can have different timetables with the same
objective value. The anonymized PDFs preserve the research text and page
numbering. The historical checksum manifests retain the original hashes and
the distributed PDFs have [their own checksums](results/provenance/anonymized-papers.json).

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
