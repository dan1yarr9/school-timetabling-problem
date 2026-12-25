"""Focused optional-policy tests, independent of the published benchmark protocol."""
from copy import deepcopy
from pathlib import Path
from fractions import Fraction
import sys
import csv
import json
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT/'scripts'))
from config import read
from model import build, solve
from validator import input_errors, validate
from test_groups import fixture, candidate, satisfies
from start_p1_study import FINAL, INPUTS, STUDY, start_p1_check, audit_run, protected_check, summary_data, artifacts


def test_validator_accepts_p1_and_rejects_late_start():
    data, timetable=fixture()
    data['policies'].update(start_at_first_period=True,contiguous=True)
    assert validate(data,timetable)['valid']
    late=deepcopy(timetable)
    for row in late:
        if row['day']=='D1':row['period']='P2'
    report=validate(data,late)
    assert not report['valid']
    assert {'start_at_first_period'}=={e['category'] for e in report['errors']}
    assert any('P1 must be occupied' in e['detail'] for e in report['errors'])
    data['policies']['start_at_first_period']=False
    assert validate(data,late)['valid']
    data['policies'].pop('start_at_first_period')
    assert validate(data,late)['valid']


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
def test_model_constraint_rejects_late_start_without_search(backend):
    data, timetable=fixture()
    data['policies']['contiguous']=True
    late=deepcopy(timetable)
    for row in late:
        if row['day']=='D1':row['period']='P2'
    old_model,old_decisions,old_info=build(data,backend,False)
    values,_=candidate(old_model,old_decisions,late,backend)
    assert satisfies(old_model,values,backend)
    data['policies']['start_at_first_period']=True
    model,decisions,info=build(data,backend,False)
    good,_=candidate(model,decisions,timetable,backend)
    bad,_=candidate(model,decisions,late,backend)
    assert satisfies(model,good,backend)
    assert not satisfies(model,bad,backend)
    assert info['variables']==old_info['variables']
    assert info['constraints']==old_info['constraints']+len(data['classes'])*len(data['days'])
    assert info['start_at_first_period'] is True
    data['policies']['start_at_first_period']=False
    _,_,disabled_info=build(data,backend,False)
    assert disabled_info==old_info or {k:v for k,v in disabled_info.items() if k!='build_time'}=={k:v for k,v in old_info.items() if k!='build_time'}


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
@pytest.mark.solver
def test_real_tiny_policy_solver_and_unavailable_p1(backend):
    data,_=fixture();data['policies'].update(start_at_first_period=True,contiguous=True)
    result=solve(data,backend,'optimization',5,workers=1)
    assert result['native_status']=='OPTIMAL'
    assert validate(data,result['timetable'])['valid']
    assert all(any(row['day']==d and row['period']=='P1' for row in result['timetable']) for d in data['days'])
    data['classes']['C01']['available'].remove('D1:P1')
    assert not input_errors(data)
    failed=solve(data,backend,'optimization',5,workers=1)
    assert failed['native_status']=='INFEASIBLE' and failed['timetable'] is None


@pytest.mark.parametrize('value',[1,'true',None])
def test_policy_requires_boolean(value):
    data,_=fixture();data['policies']['start_at_first_period']=value
    assert 'schema' in {e['category'] for e in input_errors(data)}


def test_policy_only_revised_inputs():
    for seed in (101,202,303):
        source=read(ROOT/f'data/groups_study_v2/instances/S6_{seed}.json')
        revised=read(INPUTS/f'S6_{seed}.json')
        assert revised['policies'].pop('start_at_first_period') is True
        assert source==revised
    assert protected_check(check_ui=False)['historical_benchmark_byte_identical']


def test_saved_final_results_and_explicit_class_day_checks():
    if not all((STUDY/'runs'/f'{i}_{b}_{m}'/'result.json').exists() for i,b,m in FINAL):
        pytest.skip('Final computation is not complete yet')
    for i,b,m in FINAL:
        folder=STUDY/'runs'/f'{i}_{b}_{m}'
        result=read(folder/'result.json')
        check=audit_run(folder,i,b,m)
        if result['validation_status']=='VALID':
            assert check['class_day_count']==check['p1_occupied_count']==30
            assert check['all_occupancy_1111110'] and check['synchronized_groups'] and check['no_internal_gaps']
            assert {row['pattern'] for row in check['class_days']}=={'1111110'}
        else:assert not (folder/'timetable.json').exists()
    summary=read(STUDY/'summary.json')
    with (STUDY/'summary.csv').open(newline='') as stream:
        csv_rows=list(csv.DictReader(stream))
    assert len(csv_rows)==len(summary['runs'])==6
    for row,stored in zip(csv_rows,summary['runs']):
        result=read(STUDY/'runs'/row['run_id']/'result.json')
        for key in ('F','D','B','Z','E','Bn','Zn','I'):
            assert row[key]==str(result.get(key,''))
            assert stored[key]==result.get(key)
        assert row['native_status']==result['native_status']
        assert row['validation_status']==result['validation_status']
        assert float(row['solve_time'])==result['solve_time']
        assert row['start_at_first_period']=='True'
        assert stored['start_at_first_period'] is True
        assert float(row['time_limit'])==600
        assert int(row['workers'])==result['workers']
    assert summary['all_successful_runs_pass_p1']
    assert summary['timing']['computation_wall_seconds']==pytest.approx(
        summary['timing']['final_wall_seconds']+summary['timing']['sanity_wall_seconds'])
    # Native SCIP gap zero for baseline is not a minimum-F certificate.
    baseline=next(r for r in summary['runs'] if r['backend']=='SCIP' and r['mode']=='baseline')
    assert baseline['gap'] is None and baseline['native_log_best_bound_F'] is None

    for pair in summary['comparisons']:
        if pair['available']:
            expected=(Fraction(pair['baseline_F'])-Fraction(pair['optimization_F']))/Fraction(pair['baseline_F'])*100
            assert Fraction(pair['improvement_percent_exact'])==expected


def test_all_produced_sanity_timetables_are_independently_valid():
    for path in (STUDY/'sanity').glob('**/result.json'):
        result=read(path)
        execution=read(path.parent/'execution.json')
        if result['validation_status']=='VALID':
            check=audit_run(path.parent,execution['instance'],result['backend'],result['mode'])
            assert check['class_day_count']==check['p1_occupied_count']==30
            assert check['all_occupancy_1111110']
