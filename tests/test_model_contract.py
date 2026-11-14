"""PDF equations checked on known assignments; never call a solver."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations, permutations, product
from pathlib import Path
import hashlib
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'src'))
from config import read,digest,slots
from model import build
from metrics import evaluate,scaling
from validator import input_errors,validate
from test_groups import fixture,candidate,satisfies


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
def test_pdf_objective_on_known_group_assignments(backend):
    d,template=fixture()
    d['weights']=['819/2425','803/2425','803/2425']
    m,decisions,info=build(d,backend,True)
    cp=backend=='CP-SAT'
    variables=m.proto.variables if cp else m.variables()
    names={v.name if cp else v.name():i for i,v in enumerate(variables)}
    def expr(e,values):return e.offset+sum(a*values[i] for i,a in zip(e.vars,e.coeffs))
    for first,second in permutations(slots(d),2):
        tt=deepcopy(template)
        for row in tt:
            row['day'],row['period']=(first if row['subject']=='S1' else second).split(':')
        assert validate(d,tt)['valid']
        values,_=candidate(m,decisions,tt,backend)
        loads={day:11*int(first.startswith(day+':'))+9*int(second.startswith(day+':')) for day in d['days']}
        deviation=sum(abs(loads[day]-20*F(d['K'][day])) for day in d['days'])
        B=11*d['M'][first]+9*d['M'][second]
        Z=int(first.split(':')[0]==second.split(':')[0])
        expected=F(819,2425)*deviation/40+F(803,2425)*F(B,20)+F(803,2425)*F(Z,2)
        for day,ps in d['days'].items():
            delta=abs(loads[day]-20*F(d['K'][day]))
            values[names[f'delta_C01_{day}']]=int(delta*info['scale']['Q']) if cp else float(delta)
            for p,pp in zip(ps,ps[1:]):
                values[names[f'b_C01_{day}_{p}']]=int({f'{day}:{p}',f'{day}:{pp}'}=={first,second})
        if cp:
            for ct in m.proto.constraints:
                if ct.has_linear():
                    val=sum(a*values[i] for i,a in zip(ct.linear.vars,ct.linear.coeffs))
                    domain=list(ct.linear.domain)
                    assert any(lo<=val<=hi for lo,hi in zip(domain[::2],domain[1::2]))
                elif ct.has_lin_max():
                    assert expr(ct.lin_max.target,values)==max(expr(e,values) for e in ct.lin_max.exprs)
                else:raise AssertionError('Unexpected constraint type')
            obj=m.proto.objective
            actual=(obj.offset+sum(a*values[i] for i,a in zip(obj.vars,obj.coeffs)))*obj.scaling_factor
        else:
            assert satisfies(m,values,backend)
            actual=m.Objective().offset()+sum(m.Objective().GetCoefficient(v)*values[v.index()] for v in variables)
        assert actual==pytest.approx(float(F(info['scale']['U'])*expected),abs=1e-6)
        metrics=evaluate(d,tt)
        assert F(metrics['D'])==deviation and F(metrics['F'])==expected
        assert F(metrics['B'])==B and F(metrics['Z'])==Z


def test_equation_18_equals_one_contiguous_block():
    # All 128 possible daily occupancy patterns, without schedule search.
    for bits in product((0,1),repeat=7):
        pdf=all(bits[i]+bits[k]-1<=bits[j] for i,j,k in combinations(range(7),3))
        starts=sum(b and (i==0 or not bits[i-1]) for i,b in enumerate(bits))
        assert pdf==(starts<=1)


@pytest.mark.parametrize('backend',['CP-SAT','SCIP'])
@pytest.mark.parametrize('hours,accepted',[(5,False),(6,True),(7,True),(8,False)])
def test_both_backends_enforce_six_to_seven(backend,hours,accepted):
    # One synthetic day, generous resource/subject caps: isolates (5).
    d,template=fixture();d['subjects'].pop('S4');d['curriculum']['C01'].pop('S4')
    d['days']={'D1':[f'P{i}' for i in range(1,9)]};available=slots(d)
    d['K']={'D1':'1'};d['M']=dict.fromkeys(available,0);d['bells']={}
    start=480
    for i,sl in enumerate(available,1):
        d['bells'][sl]=[start,start+45];start+=45+(15 if i in (2,4) else 5)
    for collection in ('classes','subjects','teachers','rooms'):
        for v in d[collection].values():v['available']=available.copy()
    cl=d['classes']['C01'];cl.update(lower={'D1':6},upper={'D1':7},eta={'D1':8})
    d['curriculum']['C01']['S1'].update(h=hours,daily_cap={'D1':8})
    for t in d['teachers'].values():
        t.update(qualified=[['C01','S1']],daily_cap={'D1':8},weekly_cap=8)
    d['policies']['contiguous']=True
    tt=[dict(row,day='D1',period=f'P{i}') for i in range(1,hours+1) for row in template[:2]]
    assert not input_errors(d)
    m,decisions,_=build(d,backend,False)
    values,_=candidate(m,decisions,tt,backend)
    assert satisfies(m,values,backend)==accepted
    assert validate(d,tt)['valid']==accepted
