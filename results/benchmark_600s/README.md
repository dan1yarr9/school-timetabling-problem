# Canonical 600-second benchmark

`runs/<scale>_<input-seed>_<backend>_<mode>/` contains the original result metadata,
solver log, and (when present) timetable and independent validation report.
The 36 outcomes are the executed `cloud4c_600s_20261010` series.
All raw artifacts and canonical inputs retain their supplied bytes.

`index.json` and `summary.csv` derive from result JSON; exact fractions remain in the
index. `checksums.json` protects original evidence, inputs, survey metadata, reference
PDF and mathematical core. `summary.csv` is checked as derived data, rather than
against its original byte hash. Source logs remain alongside their associated run.

Verify with `python3 run.py verify-evidence`; regenerate presentation artifacts with
`python3 run.py sync-results`. See `docs/reproducibility.md` for the protocol and limits.
