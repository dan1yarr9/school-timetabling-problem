"""Exact arithmetic; no solver/model imports."""
from fractions import Fraction as F
from collections import Counter
from math import lcm,gcd,floor
from functools import reduce

def totals(data):
    return {c:sum(v['h']*v['L'] for v in cur.values()) for c,cur in data['curriculum'].items()}

def scaling(data):
    wc=totals(data); W=sum(wc.values());Q=lcm(*(F(v).denominator for v in data['K'].values()))
    M=max(data['M'].values(),default=0);J=len(wc)*sum(max(len(ps)-1,0) for ps in data['days'].values())
    wd,wb,wz=map(F,data['weights'])
    cs=[wd/(2*W*Q),wb/(W*M) if M else F(0),wz/J if J else F(0)]
    den=lcm(*(v.denominator for v in cs)); ints=[int(v*den) for v in cs]
    g=reduce(gcd,ints) or 1;coeff=[v//g for v in ints];U=F(den,g)
    bounds=[2*W*Q,W*M,J]
    if max([Q,W,2*W*Q,*coeff,*bounds,sum(a*b for a,b in zip(coeff,bounds))])>=2**63-1:
        raise OverflowError('exact objective exceeds signed 64-bit range')
    return {'Q':Q,'U':str(U),'coefficients':coeff,'component_upper_bounds':bounds,'W':W,'Mmax':M,'J':J}

def lower_bound(Wc,K):
    targets=[Wc*F(x) for x in K];fs=sorted((a-floor(a) for a in targets),reverse=True)
    m=Wc-sum(floor(a) for a in targets)
    return 2*(m-sum(fs[:m],F(0)))

def evaluate(data, lessons):
    wc=totals(data);W=sum(wc.values());load=Counter();occ={};B=0;counted=set()
    for r in lessons:
        c,s,d,p=(r[k] for k in ('class','subject','day','period'));L=data['curriculum'][c][s]['L']
        # The independent validator checks complete synchronized partitions.
        # Group teacher/room rows do not multiply a pupil's subject load.
        key=(c,s,d,p)
        if 'groups' in data['curriculum'][c][s]:
            if key in counted:continue
            counted.add(key)
        load[c,d]+=L;B+=L*data['M'][f'{d}:{p}'];occ[c,d,p]=L>=9
    D=sum((abs(load[c,d]-wc[c]*F(data['K'][d])) for c in wc for d in data['days']),F(0))
    Z=sum(bool(occ.get((c,d,a))) and bool(occ.get((c,d,b))) for c in wc for d,ps in data['days'].items() for a,b in zip(ps,ps[1:]))
    scale=scaling(data);E=D/(2*W);Bn=F(B,W*scale['Mmax']) if scale['Mmax'] else F(0)
    Zn=F(Z,scale['J']) if scale['J'] else F(0);f=sum(w*x for w,x in zip(map(F,data['weights']),(E,Bn,Zn)))
    I=F(scale['U'])*f
    assert I.denominator==1
    lb=sum((lower_bound(w,data['K'].values()) for w in wc.values()),F(0))
    return {k:str(v) for k,v in dict(D=D,B=B,Z=Z,E=E,Bn=Bn,Zn=Zn,F=f,I=I,U=scale['U'],D_LB=lb,D_minus_LB=D-lb).items()}

def sensitivity_values(e1,e2,n1,n2,rho):
    delta=F(e1)-F(e2);new=F(n1)-F(n2);rho=F(rho)
    def order(x): return 'tie' if x==0 else ('optimized_lower' if x>0 else 'baseline_lower')
    return dict(Delta=str(delta),abs_Delta=str(abs(delta)),rho=str(rho),guarantee=abs(delta)>rho,
                original_order=order(delta),new_order=order(new),new_Delta=str(new))
