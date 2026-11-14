"""Verified revised-policy presentation, separate from frozen published evidence."""
from fractions import Fraction
from benchmark import (ROOT, METRICS, read, digest, require, number, aggregate,
                       class_context)
from validator import validate
from metrics import evaluate

STUDY = ROOT/'results/start_p1_study'
INPUTS = ROOT/'data/start_p1_study/instances'


def revised_bundle():
    if not (STUDY/'summary.json').exists():
        return None
    summary = read(STUDY/'summary.json')
    require(summary['policy']['start_at_first_period'] is True, 'Wrong revised policy')
    instances = {p.stem: read(p) for p in sorted(INPUTS.glob('*.json'))}
    runs, timetables = [], {}
    for stored in summary['runs']:
        identity = stored['run_id']
        folder = STUDY/'runs'/identity
        result = read(folder/'result.json')
        instance = instances[stored['instance']]
        require(instance['policies'].get('start_at_first_period') is True, f'P1 disabled: {identity}')
        require(result['input_hash'] == digest(instance), f'Wrong revised input: {identity}')
        for key in ('F','D','B','Z','native_status','validation_status','solve_time'):
            require(stored.get(key) == result.get(key), f'Revised summary mismatch: {identity}: {key}')
        exists = (folder/'timetable.json').exists()
        require(exists == (result['validation_status'] == 'VALID'), f'Timetable/status mismatch: {identity}')
        if exists:
            lessons = read(folder/'timetable.json')
            require(validate(instance, lessons)['valid'], f'Invalid revised timetable: {identity}')
            for c in instance['classes']:
                for day, periods in instance['days'].items():
                    occupied = {r['period'] for r in lessons if r['class'] == c and r['day'] == day}
                    require(''.join('1' if p in occupied else '0' for p in periods) == '1111110',
                            f'Wrong P1 occupancy: {identity}: {c}/{day}')
            for key, value in evaluate(instance, lessons).items():
                require(Fraction(value) == Fraction(str(result[key])), f'Revised metric mismatch: {identity}: {key}')
            timetables[identity] = dict(lessons=lessons, classes={
                c: class_context(instance, lessons, c) for c in instance['classes']})
        runs.append(dict(result, run_id=identity, instance_id=stored['instance'],
                         template='S6', seed=stored['seed'], dataset='revised', has_timetable=exists,
                         values={key: number(result.get(key)) for key in METRICS}))
    # Missing baselines are not comparison evidence.
    stats = aggregate(runs)
    complete = {r['run_id'] for r in runs} == {
        f'{row["instance"]}_{row["backend"]}_{row["mode"]}' for row in summary['protocol']['final_runs']}
    return dict(stats=stats, runs=runs, instances=instances, timetables=timetables,
                ready=complete and len(timetables) > 0,
                source='results/start_p1_study', policy=dict(start_at_first_period=True),
                paper=dict(available=True, reference='paper.pdf'))
