import copy
import importlib.util
import itertools
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from config import read,slots,digest
from validator import validate,input_errors
from metrics import evaluate
from model import solve

def tiny():return read(ROOT/'data/example_tiny.json')
def hand():return [dict(zip(('class','subject','teacher','room','day','period'),row)) for row in
    [('C01','S1','T001','R01','D1','P1'),('C01','S4','T002','R02','D2','P1')]]

def test_valid_fixture():
    assert not input_errors(tiny())
    assert validate(tiny(),hand())['valid']

@pytest.mark.parametrize('case',['weekly_coverage','class_conflict','teacher_conflict','room_conflict','qualification','equipment'])
def test_invalid_assignments(case):
    d=tiny();tt=hand()
    if case=='weekly_coverage':tt.pop()
    elif case.endswith('_conflict'):
        tt[1].update(day='D1',period='P1')
        if case=='teacher_conflict':tt[1]['teacher']='T001'
        if case=='room_conflict':tt[1]['room']='R01'
    elif case=='qualification':d['teachers']['T001']['qualified']=[]
    else:d['rooms']['R02']['equipment']=[]
    assert case in {e['category'] for e in validate(d,tt)['errors']}

@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
@pytest.mark.solver
def test_exact_objective_against_exhaustive_search(backend):
    d=tiny();d['weights']=read(ROOT/'src/survey_weights.json')['vector_D_B_Z'];weights=list(map(F,d['weights']))
    best=None;count=0
    for positions in itertools.permutations(slots(d),2):
        for ts in itertools.product(d['teachers'],repeat=2):
            for rs in itertools.product(d['rooms'],repeat=2):
                tt=[]
                for s,sl,t,r in zip(('S1','S4'),positions,ts,rs):
                    day,p=sl.split(':');tt.append(dict(zip(('class','subject','teacher','room','day','period'),('C01',s,t,r,day,p))))
                assert validate(d,tt)['valid']
                load={day:sum((11 if x['subject']=='S1' else 9) for x in tt if x['day']==day) for day in d['days']}
                D=sum(abs(load[day]-20*F(d['K'][day])) for day in d['days'])
                B=sum((11 if x['subject']=='S1' else 9)*d['M'][x['day']+':'+x['period']] for x in tt)
                Z=int(tt[0]['day']==tt[1]['day'])
                expected=weights[0]*D/40+weights[1]*F(B,20)+weights[2]*F(Z,2)
                metrics=evaluate(d,tt)
                assert F(metrics['F'])==expected
                assert F(metrics['I'])==F(metrics['U'])*expected
                best=expected if best is None else min(best,expected);count+=1
    assert count==192
    r=solve(d,backend,'optimization',10,workers=1)
    assert r['native_status']=='OPTIMAL' and validate(d,r['timetable'])['valid']
    assert F(evaluate(d,r['timetable'])['F'])==best

def saved_example():
    return (read(ROOT/'data/groups_study_v2/instances/S6_202.json'),
            read(ROOT/'results/benchmark_600s/runs/S6_202_CP-SAT_optimization/timetable.json'))


def test_saved_example_all_classes():
    d,tt=saved_example()
    assert validate(d,tt)['valid']
    for c in d['classes']:
        for day in d['days']:
            periods=sorted({x['period'] for x in tt if x['class']==c and x['day']==day})
            assert periods in [[f'P{i}' for i in range(1,7)],[f'P{i}' for i in range(2,8)]]


def test_reject_internal_gap():
    d,tt=saved_example()
    for row in tt:
        if row['class']=='C05' and row['day']=='D1' and row['period']=='P3':row['period']='P7'
    report=validate(d,tt)
    assert not report['valid']
    assert 'contiguous' in {e['category'] for e in report['errors']}


def test_reject_missing_lesson():
    d,tt=saved_example();tt.pop()
    assert not validate(d,tt)['valid']


@pytest.mark.solver
def test_cli_from_different_directory(tmp_path):
    out=tmp_path/'тест'
    command=[sys.executable,str(ROOT/'run.py'),'solve','--input',str(ROOT/'data/example_tiny.json'),
             '--output',str(out),'--mode','optimization','--time-limit','10','--workers','1']
    first=subprocess.run(command,cwd=tmp_path,capture_output=True)
    assert first.returncode==0,first.stderr
    assert read(out/'result.json')['validation_status']=='VALID'
    original=(out/'result.json').read_bytes()
    second=subprocess.run(command,cwd=tmp_path,capture_output=True)
    assert second.returncode==2 and (out/'result.json').read_bytes()==original

def test_all_recorded_evidence():
    result=subprocess.run([sys.executable,str(ROOT/'run.py'),'verify-evidence'],cwd=ROOT,capture_output=True)
    assert result.returncode==0,(result.stdout,result.stderr)
