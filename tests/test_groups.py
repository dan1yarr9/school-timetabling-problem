"""Hand-built fixtures and constraint inspection only; no solver searches."""
from copy import deepcopy
from pathlib import Path
import sys
import subprocess
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from config import read, save, with_groups, lesson_groups
from validator import input_errors,validate
from metrics import evaluate
from model import build,export


def fixture():
    d=read(ROOT/'data/example_tiny.json')
    d=with_groups(d,{'C01':{'S1':{'A':9,'B':9}}})
    # Rooms too small for the whole class are sufficient for one group.
    d['rooms']['R03']=deepcopy(d['rooms']['R02'])
    d['rooms']['R01']['capacity']=9;d['rooms']['R02']['capacity']=9
    tt=[dict(class_='C01',subject='S1',group='A',teacher='T001',room='R01',day='D1',period='P1'),
        dict(class_='C01',subject='S1',group='B',teacher='T002',room='R02',day='D1',period='P1'),
        dict(class_='C01',subject='S4',teacher='T001',room='R03',day='D2',period='P1')]
    for row in tt:row['class']=row.pop('class_')
    return d,tt


def categories(d,tt):return {e['category'] for e in validate(d,tt)['errors']}


def test_handwritten_groups_and_pupil_load():
    d,tt=fixture();report=validate(d,tt)
    assert report['valid'],report
    assert report['lesson_count']==3 and report['class_lesson_count']==2
    old=read(ROOT/'data/example_tiny.json')
    whole=[dict(tt[0]),dict(tt[2])];whole[0].pop('group');whole[1]['room']='R02'
    assert evaluate(d,tt)==evaluate(old,whole)
    assert 'class_splitting' not in report['not_checked']


@pytest.mark.parametrize('groups',[{}, {'A':18}, {'A':8,'B':9}, {'A':0,'B':18},
    {'A':True,'B':17}, {'A':9.0,'B':9}, {'':9,'B':9}, ['A','B'], None])
def test_invalid_partitions(groups):
    d,_=fixture();d['curriculum']['C01']['S1']['groups']=groups
    assert 'group_partition' in {e['category'] for e in input_errors(d)}


@pytest.mark.parametrize('case,expected',[
    ('missing','group_synchronization'),('late','group_synchronization'),
    ('teacher','teacher_conflict'),('room','room_conflict'),('capacity','room_capacity'),
    ('duplicate','group_synchronization'),('unknown','group_reference'),
    ('missing_id','group_reference'),('unsplit_id','group_reference'),
    ('overlap','class_conflict'),('daily','class_daily_bound'),
    ('teacher_hours','teacher_daily_cap'),('unavailable','teacher_availability')])
def test_invalid_group_schedules(case,expected):
    d,tt=fixture()
    if case=='missing':tt.pop(1)
    elif case=='late':tt[1]['period']='P2'
    elif case=='teacher':tt[1]['teacher']=tt[0]['teacher']
    elif case=='room':tt[1]['room']=tt[0]['room']
    elif case=='capacity':d['rooms']['R01']['capacity']=8
    elif case=='duplicate':tt.append(dict(tt[0]))
    elif case=='unknown':tt[1]['group']='C'
    elif case=='missing_id':tt[1].pop('group')
    elif case=='unsplit_id':tt[2]['group']='A'
    elif case=='overlap':tt[2]['day']='D1'
    elif case=='daily':d['classes']['C01']['upper']['D1']=0
    elif case=='teacher_hours':d['teachers']['T002']['daily_cap']['D1']=0
    elif case=='unavailable':d['teachers']['T002']['available'].remove('D1:P1')
    assert expected in categories(d,tt)


def test_same_teacher_is_per_group():
    d,tt=fixture();d['policies']['same_teacher']=True
    d['curriculum']['C01']['S1']['h']=2
    more=[dict(r,day='D2',period='P2') for r in tt[:2]];tt+=more
    d['teachers']['T001']['daily_cap']['D2']=3
    assert validate(d,tt)['valid']
    tt[-2]['teacher'],tt[-1]['teacher']=tt[-1]['teacher'],tt[-2]['teacher']
    assert 'same_teacher' in categories(d,tt)


def test_fixed_group_resources():
    d,tt=fixture();d['fixed']=[dict(tt[0])]
    assert validate(d,tt)['valid']
    d['fixed'][0].pop('group')
    assert 'fixed_group' in {e['category'] for e in input_errors(d)}
    d['fixed']=[{k:tt[0][k] for k in ('class','subject','day','period')}]
    assert validate(d,tt)['valid']  # Fixes the shared lesson, not an arbitrary group.


def candidate(model,decisions,tt,backend):
    """Assign a known timetable to variables, without asking a solver to find one."""
    cp=backend=='CP-SAT'
    variables=model.proto.variables if cp else model.variables()
    values={i:0 for i in range(len(variables))}
    idx=lambda v:v.index if cp else v.index()
    x,teachers,rooms=decisions
    events={(r['class'],r['subject'],r['day'],r['period']) for r in tt}
    selected={(*key,r.get('group')):r for r in tt for key in [(r['class'],r['subject'],r['day'],r['period'])]}
    for key,v in x.items():values[idx(v)]=int(key in events)
    for choices,field in [(teachers,'teacher'),(rooms,'room')]:
        for key,options in choices.items():
            for resource,v in options:
                values[idx(v)]=int(key in selected and selected[key][field]==resource)
    names={v.name if cp else v.name():i for i,v in enumerate(variables)}
    for c,s,day,p in events:values[names[f'o_{c}_{day}_{p}']]=1
    # Fixtures with contiguous blocks start at the first occupied period.
    for name,i in names.items():
        if name.startswith('v_'):
            _,c,day,p=name.split('_');pos=int(p[1:]);occupied={int(r['period'][1:]) for r in tt if r['class']==c and r['day']==day}
            values[i]=int(pos in occupied and pos-1 not in occupied)
        if name.startswith('y_'):
            _,c,s,g,t=name.split('_')
            values[i]=int(any(r['class']==c and r['subject']==s and str(r.get('group'))==g and r['teacher']==t for r in tt))
    return values,idx


def satisfies(model,values,backend):
    if backend=='SCIP':
        variables=model.variables()
        return all(ct.lb()-1e-8<=sum(ct.GetCoefficient(v)*values[v.index()] for v in variables)<=ct.ub()+1e-8 for ct in model.constraints())
    for v,value in zip(model.proto.variables,values.values()):
        domain=list(v.domain)
        if not any(a<=value<=b for a,b in zip(domain[::2],domain[1::2])):return False
    for ct in model.proto.constraints:
        if ct.has_linear():
            value=sum(a*values[i] for i,a in zip(ct.linear.vars,ct.linear.coeffs))
            domain=list(ct.linear.domain)
            if not any(a<=value<=b for a,b in zip(domain[::2],domain[1::2])):return False
        elif ct.has_bool_or():
            if not any(values[i] if i>=0 else 1-values[-i-1] for i in ct.bool_or.literals):return False
        else:raise AssertionError('Unexpected constraint in baseline fixture')
    return True


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
def test_built_constraints_and_export_without_search(backend):
    d,tt=fixture();d['policies'].update(same_teacher=True,contiguous=True)
    d['fixed']=[dict(tt[0])]
    m,decisions,info=build(d,backend,False)
    values,idx=candidate(m,decisions,tt,backend)
    assert satisfies(m,values,backend)
    result=export(decisions,lambda v:values[idx(v)])
    assert validate(d,result)['valid']
    assert {tuple(sorted(r.items())) for r in result}=={tuple(sorted(r.items())) for r in tt}
    assert info['formulation']=='synchronized_groups_v3' and info['group_assignment_count']==3
    bad=deepcopy(tt);bad[1]['teacher']=bad[0]['teacher']
    bad_values,_=candidate(m,decisions,bad,backend)
    assert not satisfies(m,bad_values,backend)
    bad=deepcopy(tt);bad[1]['room']=bad[0]['room']
    bad_values,_=candidate(m,decisions,bad,backend)
    assert not satisfies(m,bad_values,backend)
    bad=deepcopy(tt);bad[1]['period']='P2'
    bad_values,_=candidate(m,decisions,bad,backend)
    assert not satisfies(m,bad_values,backend)


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
def test_objective_builds_without_search(backend):
    d,_=fixture();m,_,info=build(d,backend,True)
    assert info['variables']>0 and info['hint_count']==0
    if backend=='CP-SAT':assert not m.validate()


def test_three_groups_and_unequal_sizes():
    d,tt=fixture();d['curriculum']['C01']['S1']['groups']={'A':5,'B':6,'C':7}
    d['teachers']['T003']=deepcopy(d['teachers']['T002'])
    tt.insert(2,dict(tt[0],group='C',teacher='T003',room='R03'))
    assert validate(d,tt)['valid']
    d['rooms']['R03']['capacity']=6
    assert 'room_capacity' in categories(d,tt)


def test_prepare_cli_is_input_only(tmp_path):
    groups=tmp_path/'groups.json';out=tmp_path/'input.json'
    save(groups,{'C01':{'S1':{'A':9,'B':9}}})
    original=(ROOT/'data/example_tiny.json').read_bytes()
    command=[sys.executable,str(ROOT/'run.py'),'prepare-groups','--input',str(ROOT/'data/example_tiny.json'),
             '--groups',str(groups),'--output',str(out)]
    r=subprocess.run(command,cwd=tmp_path,capture_output=True)
    assert r.returncode==0,r.stderr
    assert not input_errors(read(out)) and 'no solver' in r.stdout.decode()
    assert (ROOT/'data/example_tiny.json').read_bytes()==original
    assert subprocess.run(command,cwd=tmp_path,capture_output=True).returncode==2
