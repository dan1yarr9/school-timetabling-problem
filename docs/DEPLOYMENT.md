# Local installation and operation

Run from the repository root on Python 3.12 in WSL2.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
```

## Administration

```sh
.venv/bin/python school.py serve --db outputs/school/versions.sqlite --port 8001
```

Open `http://127.0.0.1:8001` on the local workstation. The admin assets need no bundler. The server is single-workspace and loopback-only. Store the private folder and database on a restricted local filesystem. Back up the version database and approved source files before a timetable release. Keep the service running while it searches and reopen the page to check status.

## CLI

```sh
.venv/bin/python school.py import \
  --tariff 'data/private/Тариф жоба.2026-2027ж.xlsx' \
  --timetable 'data/private/расписание 2025-2026.xlsx' \
  --edition S6-R144 --output outputs/school/review

.venv/bin/python school.py schema > outputs/school/schema.json
.venv/bin/python school.py audit --input outputs/school/review/review-template.json
```

Omit `--edition` for discovery. The example selects the confirmed second-quarter baseline S6-R144 from 28 September. It generates a focused workbook, baseline diagnostics, necessary resource checks and a production review template. Use a new output directory per operation.

```sh
.venv/bin/python school.py synthetic \
  --tariff 'data/private/Тариф жоба.2026-2027ж.xlsx' \
  --timetable 'data/private/расписание 2025-2026.xlsx' \
  --edition S6-R144 --output outputs/school/fixture
/usr/bin/time -v .venv/bin/python school.py solve \
  --input outputs/school/fixture/input.json \
  --reference outputs/school/fixture/reference.json \
  --time-limit 120 --workers 8 --seed 17 \
  --output outputs/school/benchmark --db outputs/school/versions.sqlite

.venv/bin/python school.py validate \
  --input outputs/school/fixture/input.json \
  --schedule outputs/school/benchmark/timetable.json
.venv/bin/python school.py versions --db outputs/school/versions.sqlite
.venv/bin/python school.py export --db outputs/school/versions.sqlite \
  --version 1 --language kk --output outputs/school/timetable-kk.xlsx
```

With workbook inputs, `synthetic` takes teachers from the tariff where the assignment is unambiguous and uses placeholders elsewhere. Without them every teacher is synthetic. The first line of the input's `assumptions` records the coverage.

Use the reviewed input with both original XLSX files and edition for production audit, solve and validate. Add `validate --from-edition` to independently check the raw reference grid after normalizing its recognized placements. The reference is derived from that edition unless `--reference` supplies explicit placements. Run `school.py <command> --help` for `edit`, `reoptimize`, `restore`, and `approve`. Use `--parent` with the latest SQLite revision when saving changes to an existing workspace. Pass `--approved` to export the last approved schedule. The default limit is 600 seconds. Each solver run uses 1–8 workers. Set `--log-search` for the native progress log.

## Research and verification

```sh
.venv/bin/python run.py verify-evidence
.venv/bin/python run.py serve --port 8000
.venv/bin/python -m pytest -q
npm test --prefix frontend
npm run check --prefix frontend
npm run build --prefix frontend
```
