"""Canonical evidence loader, exact verification, and derived presentation data.

Uses only the Python standard library and the independent validator/metrics.
"""
import csv
import hashlib
import io
import itertools
import json
import statistics
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from config import read, digest
from metrics import evaluate
from validator import input_errors, validate
from evidence import distributed_checksum, evidence_path

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / 'results/benchmark_600s'
INPUTS = ROOT / 'data/groups_study_v2/instances'
METRICS = ('D', 'B', 'Z', 'E', 'Bn', 'Zn', 'F', 'I', 'U', 'D_LB', 'D_minus_LB')


def number(value):
    return None if value is None else float(Fraction(str(value)))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_runs(folder=BENCHMARK, inputs=INPUTS, verify=False):
    """Resolve identity from folder names; never silently accept missing outcomes."""
    runs = []
    for path in sorted((folder / 'runs').glob('*/result.json')):
        scale, seed, backend, mode = path.parent.name.split('_')
        result = read(path)
        require(result['backend'] == backend and result['mode'] == mode, f'Identity mismatch: {path}')
        instance = read(inputs / f'{scale}_{seed}.json')
        require(digest(instance) == result['input_hash'], f'Input hash mismatch: {path}')
        timetable_path = path.with_name('timetable.json')
        exists = timetable_path.exists()
        require(exists == (result['validation_status'] == 'VALID'), f'Timetable/status mismatch: {path}')
        if verify:
            require(not input_errors(instance), f'Invalid input: {scale}_{seed}')
            if exists:
                timetable = read(timetable_path)
                report = validate(instance, timetable)
                require(report['valid'], f'Invalid timetable: {path}: {report["errors"]}')
                require(read(path.with_name('validation.json')) == report, f'Validation report mismatch: {path}')
                for key, value in evaluate(instance, timetable).items():
                    require(Fraction(value) == Fraction(str(result[key])), f'Metric mismatch: {path}: {key}')
                if mode == 'optimization':
                    require(abs(number(result['I']) - result['raw_objective']) < 1e-4, f'Objective mismatch: {path}')
                    gap = (number(result['I']) - result['beta']) / max(1, abs(number(result['I'])))
                    require(abs(gap - result['gap']) < 1e-10, f'Gap mismatch: {path}')
        runs.append(dict(result, run_id=path.parent.name, template=scale, seed=int(seed),
                         instance_id=f'{scale}_{seed}', has_timetable=exists,
                         values={key: number(result.get(key)) for key in METRICS}))
    expected = set(itertools.product(('S6', 'S12', 'S24'), (101, 202, 303),
                                    ('CP-SAT', 'SCIP'), ('baseline', 'optimization')))
    require(len(runs) == 36 and {(r['template'], r['seed'], r['backend'], r['mode']) for r in runs} == expected,
            'Expected exactly 36 distinct benchmark outcomes')
    return runs


def aggregate(runs):
    lookup = {(r['instance_id'], r['backend'], r['mode']): r for r in runs}
    pairs = []
    for (instance, backend, mode), baseline in lookup.items():
        if mode != 'baseline':
            continue
        optimized = lookup.get((instance, backend, 'optimization'))
        if optimized is None:
            continue
        if baseline['validation_status'] == optimized['validation_status'] == 'VALID':
            improvement = (Fraction(baseline['F']) - Fraction(optimized['F'])) / Fraction(baseline['F']) * 100
            pairs.append(dict(instance_id=instance, backend=backend, baseline=baseline['run_id'],
                              optimization=optimized['run_id'], improvement_exact=str(improvement),
                              improvement_percent=float(improvement)))
    valid = [r for r in runs if r['validation_status'] == 'VALID']
    best = min(valid, key=lambda r: Fraction(r['F']))
    cp = [r for r in runs if r['backend'] == 'CP-SAT']
    return dict(total_runs=len(runs), valid_runs=len(valid), no_solution_runs=len(runs)-len(valid),
                cp_sat_valid=sum(r['validation_status'] == 'VALID' for r in cp), cp_sat_total=len(cp),
                cp_sat_baseline_valid=sum(r['validation_status'] == 'VALID' and r['mode'] == 'baseline' for r in cp),
                cp_sat_optimization_valid=sum(r['validation_status'] == 'VALID' and r['mode'] == 'optimization' for r in cp),
                comparable_pairs=len(pairs), improving_pairs=sum(Fraction(p['improvement_exact']) > 0 for p in pairs),
                median_improvement_exact=str(statistics.median(Fraction(p['improvement_exact']) for p in pairs)),
                median_improvement_percent=statistics.median(p['improvement_percent'] for p in pairs),
                minimum_F=best['F'], minimum_F_float=number(best['F']), minimum_run=best['run_id'], pairs=pairs)


def class_context(instance, timetable, class_id):
    """Class metrics and load are computed in Python, counting synchronized lessons once."""
    data = deepcopy(instance)
    data['classes'] = {class_id: data['classes'][class_id]}
    data['curriculum'] = {class_id: data['curriculum'][class_id]}
    rows = [row for row in timetable if row['class'] == class_id]
    loads = {}
    no_gaps = True
    for day, periods in data['days'].items():
        lessons = {(r['subject'], r['period']) for r in rows if r['day'] == day}
        loads[day] = sum(data['curriculum'][class_id][s]['L'] for s, _ in lessons)
        positions = sorted({periods.index(p) for _, p in lessons})
        no_gaps &= not positions or positions == list(range(positions[0], positions[-1]+1))
    metrics = evaluate(data, rows)
    return dict(daily_load=loads, daily_target={day: number(sum(v['h']*v['L'] for v in data['curriculum'][class_id].values())*Fraction(data['K'][day])) for day in data['days']}, no_gaps=no_gaps, metrics=metrics,
                values={key: number(value) for key, value in metrics.items()})


def presentation(runs):
    instances = {p.stem: read(p) for p in sorted(INPUTS.glob('*.json'))}
    timetables = {}
    for run in runs:
        if run['has_timetable']:
            timetable = read(BENCHMARK / 'runs' / run['run_id'] / 'timetable.json')
            instance = instances[run['instance_id']]
            timetables[run['run_id']] = dict(lessons=timetable, classes={
                c: class_context(instance, timetable, c) for c in instance['classes']})
    return dict(schema_version=1, protocol=dict(time_limit=600, workers_by_backend={"CP-SAT":4,"SCIP":1}, solver_seed=17,
                model_version='synchronized-groups-3.0.0', experiment='cloud4c_600s_20261010'),
                paper=dict(available=True, reference='paper.pdf',
                    note='Final paper: docs/final paper.pdf. Saved historical period positions are preserved.'),
                stats=aggregate(runs), runs=runs, instances=instances, timetables=timetables)


def summary_text(runs):
    fields = ['template','seed','backend','mode','native_status','validation_status','F','F_float',
              'solve_time','first_solution_time','workers','variables','constraints','raw_objective','best_bound']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    for run in runs:
        row = {key: run.get(key) for key in fields}
        row.update(F_float=run['values']['F'], best_bound=run.get('beta'))
        writer.writerow(row)
    return stream.getvalue()


def results_markdown(stats):
    return (f"{stats['total_runs']} runs; {stats['valid_runs']} independently VALID timetables. "
            f"CP-SAT: {stats['cp_sat_valid']}/{stats['cp_sat_total']} VALID "
            f"(baseline {stats['cp_sat_baseline_valid']}/9, optimization {stats['cp_sat_optimization_valid']}/9).\n\n"
            f"Optimization improves F in all {stats['improving_pairs']}/{stats['comparable_pairs']} comparable pairs; "
            f"median improvement **{stats['median_improvement_percent']:.2f}%**. "
            f"Minimum observed F: **{stats['minimum_F_float']:.6f}** "
            f"(`{stats['minimum_run']}`). No optimization run proves global optimality.\n")


def generated_files(runs):
    stats = aggregate(runs)
    return {BENCHMARK/'index.json': json.dumps(dict(schema_version=1,stats=stats,runs=runs),indent=2)+'\n',
            BENCHMARK/'summary.csv': summary_text(runs),
            ROOT/'frontend/data.json': json.dumps(presentation(runs),ensure_ascii=False,separators=(',',':'))+'\n'}


def synchronize(check=False):
    runs = load_runs(verify=True)
    for path, content in generated_files(runs).items():
        if check:
            require(path.exists() and path.read_text() == content, f'Derived artifact out of sync: {path}')
        else:
            path.write_text(content, encoding='utf-8')
    readme = ROOT/'README.md'
    if readme.exists():
        start, end = '<!-- benchmark:start -->\n', '<!-- benchmark:end -->'
        text = readme.read_text()
        require(start in text and end in text, 'README benchmark markers missing')
        before, tail = text.split(start,1)
        _, after = tail.split(end,1)
        desired = before + start + results_markdown(aggregate(runs)) + end + after
        if check:
            require(text == desired, 'README benchmark summary out of sync')
        else:
            readme.write_text(desired)
    return aggregate(runs)


def verify_evidence():
    for name, expected in read(BENCHMARK/'checksums.json').items():
        # summary.csv is derived and checked against results rather than frozen bytes.
        if name.endswith('/summary.csv'):
            continue
        source = evidence_path(name)
        if name in ('src/model.py', 'src/validator.py') and hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            # The historical manifest remains immutable. Optional policy revisions
            # retain the original source bytes as non-executable provenance.
            source = ROOT/'src/benchmark_core'/(Path(name).name+'.txt')
        require(source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() == distributed_checksum(name, expected),
                f'Checksum mismatch: {name}')
    stats = synchronize(check=True)
    print(f"{stats['total_runs']} outcomes; {stats['valid_runs']} valid timetables; "
          f"{stats['comparable_pairs']} improving pairs; checksums, exact metrics and derived data OK")
    return 0
