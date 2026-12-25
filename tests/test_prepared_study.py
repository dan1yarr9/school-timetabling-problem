"""Prepared group design and necessary capacities, without timetable search."""
from copy import deepcopy
from pathlib import Path
import hashlib
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'src'))
from config import read,digest
from validator import input_errors
from resource_audit import audit_resources,distinct_resources
SPLIT_CATEGORIES={'foreign_language','informatics'}


def prepared(template='S6',seed=101):
    return read(ROOT/f'data/groups_study_v2/instances/{template}_{seed}.json')


def test_distinct_resources_requires_a_matching():
    assert distinct_resources({'A':['R1','R2'],'B':['R1']})
    assert not distinct_resources({'A':['R1'],'B':['R1']})
    assert not distinct_resources({'A':[],'B':['R1']})


@pytest.mark.parametrize('template',['S6','S12','S24'])
@pytest.mark.parametrize('seed',[101,202,303])
def test_inputs_and_preserved_curriculum(template,seed):
    d=prepared(template,seed)
    assert not input_errors(d)
    assert d['policies']=={'same_teacher':False,'contiguous':True}
    for c,cl in d['classes'].items():
        assert cl['size']==24
        assert set(cl['lower'].values())=={6} and set(cl['upper'].values())=={7}
        assert cl['available']==[f'{day}:P{i}' for day in d['days'] for i in range(1,8)]
        assert sum(v['h'] for v in d['curriculum'][c].values())==30
        for s,v in d['curriculum'][c].items():
            if d['subjects'][s]['category'] in SPLIT_CATEGORIES:assert v['groups']=={'G1':12,'G2':12}
            else:assert 'groups' not in v


@pytest.mark.parametrize('template,rooms,teachers',[('S6',8,18),('S12',16,36),('S24',32,72)])
def test_resource_bounds_after_and_before_expansion(template,rooms,teachers):
    d=prepared(template);report=audit_resources(d)
    assert report['status']=='PASS_NECESSARY_CHECKS'
    assert report['room_count']==rooms and report['teacher_count']==teachers
    assert report['resource_assignments']==35*len(d['classes'])
    assert report['room_weekly_capacity']==rooms*35
    assert report['teacher_weekly_capacity']==teachers*20
    assert report['feasibility']=='NOT_TESTED' and not report['solver_called']
    assert all(row['groups']==2 for row in report['simultaneous_group_checks'] if row['subject'] in ('S3','S12'))
    old=deepcopy(d)
    for r in old['study_design']['added_rooms']:old['rooms'].pop(r)
    # Removing expansion rooms only proves shortage at S6. At larger scales,
    # pooled room capacity can pass necessary checks without proving feasibility.
    old_report = audit_resources(old)
    assert old_report['status'] == ('RESOURCE_SHORTAGE' if template == 'S6' else 'PASS_NECESSARY_CHECKS')
    assert old_report['feasibility'] == 'NOT_TESTED'
    # A genuine simultaneous split-group shortage must fail at every scale.
    computer = [r for r, item in old['rooms'].items() if 'computers' in item['equipment']]
    for r in computer[1:]:
        old['rooms'].pop(r)
    assert audit_resources(old)['status'] == 'RESOURCE_SHORTAGE'


def test_missing_second_computer_room_is_detected():
    d=prepared()
    computer=[k for k,v in d['rooms'].items() if 'computers' in v['equipment']]
    d['rooms'].pop(computer[-1])
    report=audit_resources(d)
    assert any(r['check']=='simultaneous_group_resources' and r['subject']=='S12' for r in report['failures'])


def test_teacher_capacity_and_availability_shortage():
    d=prepared()
    for t in d['teachers'].values():
        if ['C01','S3'] in t['qualified']:t['weekly_cap']=0
    assert any(r['check']=='teachers_subset_capacity' for r in audit_resources(d)['failures'])
    d=prepared()
    for t in d['teachers'].values():
        if ['C01','S3'] in t['qualified']:t['available']=[]
    assert any(r['check']=='simultaneous_group_resources' and r['subject']=='S3' for r in audit_resources(d)['failures'])
