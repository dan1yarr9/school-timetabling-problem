"""Prepare, execute and independently verify the isolated six-run start-P1 study."""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import time
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from config import read, save, digest
from validator import validate, input_errors
from metrics import evaluate
from evidence import distributed_checksum, evidence_path

STUDY = ROOT/'results/start_p1_study'
INPUTS = ROOT/'data/start_p1_study/instances'
FINAL = [('S6_202','CP-SAT','baseline'), ('S6_202','CP-SAT','optimization'),
         ('S6_101','SCIP','baseline'), ('S6_101','SCIP','optimization'),
         ('S6_101','CP-SAT','optimization'), ('S6_303','CP-SAT','optimization')]
SMOKE = [('S6_202','CP-SAT','optimization'), ('S6_101','SCIP','optimization')]
CORE = ('src/model.py','src/validator.py','src/metrics.py')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def environment():
    import ortools
    from ortools.linear_solver import pywraplp
    return dict(python=platform.python_version(), ortools=ortools.__version__,
                scip=pywraplp.Solver.CreateSolver('SCIP').SolverVersion(),
                platform=platform.platform(), machine=platform.machine(),
                logical_cpu_count=os.cpu_count(), cpu_affinity_count=len(os.sched_getaffinity(0)),
                cpu_quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip() if Path('/sys/fs/cgroup/cpu.max').exists() else None,
                source_sha256={name:hash_file(ROOT/name) for name in CORE})


def protected_check(check_ui=True):
    """Freeze UI during computation; later UI passes may audit evidence alone.

    The original provenance manifest is never rewritten.
    """
    manifest=read(STUDY/'provenance/protected-files.json')
    checked={name:expected for name,expected in manifest.items() if check_ui or not name.startswith('frontend/')}
    failures=[name for name,expected in checked.items()
              if not evidence_path(name).is_file() or hash_file(evidence_path(name))!=distributed_checksum(name, expected)]
    benchmark_files={str(p.relative_to(ROOT)) for p in (ROOT/'results/benchmark_600s').rglob('*') if p.is_file()}
    expected_files={name for name in manifest if name.startswith('results/benchmark_600s/')}
    require(not failures and benchmark_files==expected_files,
            f'Protected evidence changed: {failures}; added/removed benchmark files: {benchmark_files^expected_files}')
    return dict(files_verified=len(checked), historical_benchmark_byte_identical=True,
                canonical_inputs_byte_identical=True,
                paper_byte_identical=hash_file(evidence_path("sctp.pdf")) == manifest["sctp.pdf"],
                ui_sources_byte_identical=not any(not (ROOT/name).is_file() or hash_file(ROOT/name)!=expected for name,expected in manifest.items() if name.startswith('frontend/')))


def prepare():
    INPUTS.mkdir(parents=True, exist_ok=True)
    for seed in (101,202,303):
        original=read(ROOT/f'data/groups_study_v2/instances/S6_{seed}.json')
        revised=deepcopy(original)
        revised['policies']['start_at_first_period']=True
        destination=INPUTS/f'S6_{seed}.json'
        if destination.exists():
            require(read(destination)==revised, 'Revised input differs from policy-only copy')
        else:
            save(destination,revised)
        require(not input_errors(revised), 'Invalid revised input')
    protocol=dict(policy={'start_at_first_period':True}, constraint='o[c,d,P1] = 1 for every class and active day',
                  solver_seed=17, workers={'CP-SAT':4,'SCIP':1}, final_time_limit=600,
                  baseline='stop at first feasible solution, maximum 600 seconds',
                  final_runs=[dict(instance=i,backend=b,mode=m) for i,b,m in FINAL],
                  inputs={p.stem:dict(path=str(p.relative_to(ROOT)),input_hash=digest(read(p)),
                                    canonical_parent_hash=digest(read(ROOT/'data/groups_study_v2/instances'/p.name)))
                          for p in sorted(INPUTS.glob('*.json'))}, environment=environment())
    path=STUDY/'protocol.json'
    if path.exists():
        require(read(path)==protocol,'Study protocol/source changed; do not mix versions')
    else:
        save(path,protocol)
    protected_check()


def start_p1_check(data, lessons):
    """Experiment-level occupancy audit, independent of the validator verdict."""
    sessions={(r['class'],r['day'],r['period']) for r in lessons}
    days=[]
    for c in data['classes']:
        for d, periods in data['days'].items():
            if not periods:
                continue
            bits=[(c,d,p) in sessions for p in periods]
            positions=[i for i,b in enumerate(bits) if b]
            days.append(dict(class_id=c,day=d,pattern=''.join('1' if b else '0' for b in bits),
                             p1_occupied=(c,d,'P1') in sessions,
                             p1_to_p6_occupied_p7_empty=periods==[f'P{i}' for i in range(1,8)] and bits==[True]*6+[False],
                             no_internal_gaps=not positions or positions==list(range(positions[0],positions[-1]+1))))
    actual=Counter((r['class'],r['subject'],r['day'],r['period'],r.get('group')) for r in lessons)
    split_valid=True
    for c,s,d,p in {(r['class'],r['subject'],r['day'],r['period']) for r in lessons}:
        groups=data['curriculum'][c][s].get('groups',{None:data['classes'][c]['size']})
        split_valid &= {g:n for (cc,ss,dd,pp,g),n in actual.items() if (cc,ss,dd,pp)==(c,s,d,p)} == {g:1 for g in groups}
    all_start=all(row['p1_occupied'] for row in days)
    all_pattern=all(row['p1_to_p6_occupied_p7_empty'] for row in days)
    no_gaps=all(row['no_internal_gaps'] for row in days)
    return dict(start_at_first_period=data['policies'].get('start_at_first_period',False),
                valid=bool(days) and all_start and all_pattern and no_gaps and split_valid,
                class_day_count=len(days), p1_occupied_count=sum(row['p1_occupied'] for row in days),
                all_start_at_P1=all_start, all_occupancy_1111110=all_pattern,
                no_internal_gaps=no_gaps, synchronized_groups=split_valid,class_days=days)


def audit_run(folder, instance, backend, mode):
    data=read(INPUTS/f'{instance}.json')
    result=read(folder/'result.json')
    require(result['backend']==backend and result['mode']==mode, f'Identity mismatch: {folder}')
    require(result['input_hash']==digest(data), f'Input hash mismatch: {folder}')
    require(result.get('start_at_first_period') is True, f'Missing policy metadata: {folder}')
    require(result['solver_seed']==17 and result['requested_workers']==(4 if backend=='CP-SAT' else 1), 'Protocol mismatch')
    if result['validation_status']=='VALID':
        timetable=read(folder/'timetable.json')
        report=validate(data,timetable)
        require(report['valid'] and report==read(folder/'validation.json'),f'Independent validation failed: {folder}')
        exact=evaluate(data,timetable)
        require(all(Fraction(result[k])==Fraction(v) for k,v in exact.items()),f'Exact metric mismatch: {folder}')
        check=start_p1_check(data,timetable)
        require(check['valid'],f'Explicit P1/pattern/group check failed: {folder}')
        if (folder/'start_p1_check.json').exists():
            require(read(folder/'start_p1_check.json')==check,'Saved P1 check mismatch')
        else:
            save(folder/'start_p1_check.json',check)
        if mode=='optimization':
            objective=float(Fraction(exact['I']))
            require(abs(objective-result['raw_objective'])<1e-4,'Native/exact objective mismatch')
            gap=(objective-result['beta'])/max(1,abs(objective))
            require(abs(gap-result['gap'])<1e-10,'Gap mismatch')
        return check
    require(not (folder/'timetable.json').exists(), 'Unexpected unvalidated timetable')
    return None


def execute(instance,backend,mode,limit,folder):
    if (folder/'result.json').exists():
        print(f'RETAINED {folder.name}',flush=True)
        return read(folder/'result.json')
    require(not folder.exists() or not any(folder.iterdir()),f'Incomplete directory preserved: {folder}')
    folder.mkdir(parents=True,exist_ok=True)
    # run.py rejects nonempty directories: its solver writes into a fresh child,
    # then we promote artifacts after preserving stdout/stderr alongside them.
    work=folder/'solver-output'
    command=[sys.executable,str(ROOT/'run.py'),'solve','--input',str(INPUTS/f'{instance}.json'),
             '--output',str(work),'--backend',backend,'--mode',mode,'--time-limit',str(limit),
             '--seed','17','--workers','4' if backend=='CP-SAT' else '1']
    started=time.perf_counter()
    metadata=dict(instance=instance,input_seed=int(instance.split('_')[1]),backend=backend,mode=mode,
                  time_limit=limit,start_at_first_period=True,started_utc=utc(),command=command,
                  environment=environment())
    save(folder/'execution.json',metadata)
    print(f'START {folder.name} / {limit} s / {metadata["started_utc"]}',flush=True)
    with (folder/'stdout.log').open('wb') as stdout, (folder/'stderr.log').open('wb') as stderr:
        process=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True)
        try:
            code=process.wait()
        except BaseException:
            import signal
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait()
            raise
    metadata.update(returncode=code,finished_utc=utc(),wall_seconds=time.perf_counter()-started)
    save(folder/'execution.json',metadata)
    if work.exists():
        for artifact in work.iterdir():
            artifact.rename(folder/artifact.name)
        work.rmdir()
    require((folder/'result.json').exists(),f'Solver failed before result: {folder}; inspect stderr.log')
    if backend=='SCIP':
        log=folder/'solver.log'
        log.write_bytes((folder/'stdout.log').read_bytes()+log.read_bytes())
    result=read(folder/'result.json')
    if result['validation_status']!='VALID':
        save(folder/'failure.json',dict(native_status=result['native_status'],validation_status=result['validation_status'],
                                       solve_time=result['solve_time'],reason='No feasible timetable was exported within this run budget; no infeasibility proof is inferred.'))
    check=audit_run(folder,instance,backend,mode)
    print(f'END {folder.name}: {result["native_status"]} / {result["validation_status"]} / F={result.get("F")} / wall={metadata["wall_seconds"]:.3f} s / P1={bool(check)}',flush=True)
    return result


def wall_seconds(metadata):
    return (datetime.fromisoformat(metadata['finished_utc'])-
            datetime.fromisoformat(metadata['started_utc'])).total_seconds()


def native_scip_observation(folder, unit, mode="optimization"):
    log=(folder/'stdout.log').read_text()
    bounds=re.findall(r'^Dual Bound\s*:\s*([+\-0-9.eE]+)',log,re.MULTILINE)
    gaps=re.findall(r'^Gap\s*:\s*(.+)$',log,re.MULTILINE)
    statuses=re.findall(r'^SCIP Status\s*:\s*(.+)$',log,re.MULTILINE)
    times=re.findall(r'^Solving Time \(sec\)\s*:\s*([0-9.]+)',log,re.MULTILINE)
    if not bounds:
        return {}
    bound=Fraction(bounds[-1])
    return dict(native_log_best_bound=float(bound), native_log_best_bound_exact=str(bound),
                native_log_best_bound_F=float(bound/Fraction(unit)) if mode=='optimization' else None,
                native_log_objective='I = U*F' if mode=='optimization' else 'feasibility only (constant zero)',
                native_log_gap=gaps[-1].strip() if gaps else None,
                native_log_status=statuses[-1].strip() if statuses else None,
                native_log_solve_time=float(times[-1]) if times else None)


FIELDS=('run_id','instance','seed','backend','mode','native_status','validation_status','solve_time','first_solution_time',
        'F','F_float','D','B','Z','E','Bn','Zn','I','U','variables','constraints','raw_objective','best_bound','best_bound_F',
        'gap','gap_percent','native_log_best_bound','native_log_best_bound_exact','native_log_best_bound_F','native_log_gap','native_log_status','native_log_objective','native_log_solve_time','workers','effective_workers','time_limit','start_at_first_period','p1_check_valid','wall_seconds','monotonic_elapsed_seconds')


def summary_data():
    rows=[]
    for instance,backend,mode in FINAL:
        name=f'{instance}_{backend}_{mode}'
        folder=STUDY/'runs'/name
        r=read(folder/'result.json')
        require(r['time_limit']==600,'Final experiment budget must be 600 seconds')
        check=audit_run(folder,instance,backend,mode)
        row={k:r.get(k) for k in FIELDS}
        row.update(run_id=name,instance=instance,seed=int(instance.split('_')[1]),
                   F_float=float(Fraction(r['F'])) if r.get('F') else None,
                   U=r.get('U',r['scale']['U']),
                   best_bound=r.get('beta'),best_bound_F=float(Fraction(str(r['beta']))/Fraction(r.get('U',r['scale']['U']))) if r.get('beta') is not None else None,
                   gap_percent=r['gap']*100 if r.get('gap') is not None else None,
                   p1_check_valid=check['valid'] if check else None,
                   wall_seconds=wall_seconds(read(folder/'execution.json')),
                   monotonic_elapsed_seconds=read(folder/'execution.json')['wall_seconds'])
        if backend=='SCIP':
            row.update(native_scip_observation(folder,row['U'],mode))
        rows.append(row)
    comparisons=[]
    for instance,backend in [('S6_202','CP-SAT'),('S6_101','SCIP')]:
        base=next(r for r in rows if r['instance']==instance and r['backend']==backend and r['mode']=='baseline')
        opt=next(r for r in rows if r['instance']==instance and r['backend']==backend and r['mode']=='optimization')
        comparison=dict(instance=instance,backend=backend,baseline_run=base['run_id'],optimization_run=opt['run_id'],baseline_F=base['F'],optimization_F=opt['F'],available=base['validation_status']==opt['validation_status']=='VALID')
        if comparison['available']:
            improvement=(Fraction(base['F'])-Fraction(opt['F']))/Fraction(base['F'])*100
            comparison.update(baseline_F=base['F'],optimization_F=opt['F'],improvement_percent_exact=str(improvement),improvement_percent=float(improvement),
                              changes={k:dict(baseline=base[k],optimization=opt[k],delta_exact=str(Fraction(opt[k])-Fraction(base[k]))) for k in ('D','B','Z')})
        if not comparison['available']:
            comparison.update(improvement_percent=None,unavailable_reason='No VALID optimization timetable; no paired F/D/B/Z comparison is possible.')
        comparisons.append(comparison)
    executions=[(p,read(p)) for p in STUDY.glob('**/execution.json')]
    return dict(policy={'start_at_first_period':True},protocol=read(STUDY/'protocol.json'),runs=rows,comparisons=comparisons,
                successful_runs=sum(r['validation_status']=='VALID' for r in rows),all_successful_runs_pass_p1=all(r['p1_check_valid'] for r in rows if r['validation_status']=='VALID'),
                timing=dict(clock_sources={'computation_wall_seconds':'execution UTC timestamps', 'monotonic_elapsed_seconds':'execution perf_counter', 'CP-SAT solve_time':'native solver wall_time', 'SCIP solve_time':'Python perf_counter around Solve()', 'SCIP native_log_solve_time':'native final log'},
                            computation_wall_seconds=sum(wall_seconds(e) for _,e in executions),
                            computation_monotonic_seconds=sum(e['wall_seconds'] for _,e in executions),
                            study_elapsed_wall_seconds=(max(datetime.fromisoformat(e['finished_utc']) for _,e in executions)-min(datetime.fromisoformat(e['started_utc']) for _,e in executions)).total_seconds(),
                            final_wall_seconds=sum(r['wall_seconds'] for r in rows),
                            sanity_wall_seconds=sum(wall_seconds(e) for p,e in executions if 'sanity' in p.relative_to(STUDY).parts)),
                protection=protected_check())


def artifacts(summary):
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=FIELDS,lineterminator='\n');writer.writeheader();writer.writerows(summary['runs'])
    env=summary['protocol']['environment']
    text=f'''# Start-at-P1 study\n\nOptional policy `start_at_first_period=true`; default behavior is unchanged.\nFor every class and active school day, both backends add `o[c,d,P1] = 1`.\nWith contiguous blocks, 30 weekly lessons and daily minimum six, this setup\nforces `1111110`. No timetable shifting or resource redesign is used.\n\nSix final runs use input copies in `data/start_p1_study/instances/`, solver seed 17,\nCP-SAT four / SCIP one worker. All have a 600-second maximum; baseline stops at\nthe first feasible solution without minimizing F. The final SCIP baseline also\nsupplied the extended feasibility check and was retained once. Additional sanity\ndiagnostics are preserved under `sanity/`.\n\nThe summaries retain both native-log and API bounds/times. Actual computation\nwall time is derived from execution UTC timestamps; raw monotonic times are retained.\n\nEnvironment: Python {env['python']}, OR-Tools {env['ortools']}, {env['scip']};\n{env['platform']}; CPU affinity {env['cpu_affinity_count']}, quota `{env['cpu_quota']}`.\n\n| Instance | Backend | Mode | Status | Validation | F | D | B | Z | gap % |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n'''
    for row in summary['runs']:
        values=[row[k] for k in ('instance','backend','mode','native_status','validation_status')]
        values += [f"{row['F_float']:.6f}" if row['F_float'] is not None else '—',
                   str(float(Fraction(row['D']))) if row['D'] is not None else '—',str(row['B'] or '—'),str(row['Z'] if row['Z'] is not None else '—'),
                   f"{row['gap_percent']:.3f}" if row['gap_percent'] is not None else '—']
        text+='| '+' | '.join(map(str,values))+' |\n'
    text+=f"\n{summary['successful_runs']}/6 final runs produced VALID timetables. Every successful\ntimetable (including the successful sanity output) passed the independent validator\nand explicit all-class/all-day P1,\n`1111110`, no-gap and synchronized-group checks. Details and rational metrics\nare in `summary.json`, `summary.csv`, and each run's `start_p1_check.json`.\n"
    return {'summary.json':json.dumps(summary,ensure_ascii=False,indent=2)+'\n','summary.csv':stream.getvalue(),'README.md':text}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['prepare','sanity','final','verify'])
    parser.add_argument('--limit',type=float,default=30)
    parser.add_argument('--tag',default='smoke_30s')
    parser.add_argument('--backend',choices=['CP-SAT','SCIP'],help='Restrict additional sanity diagnostics to one backend')
    parser.add_argument('--mode',choices=['baseline','optimization'],default='optimization',help='Additional sanity feasibility diagnostic')
    args=parser.parse_args()
    if args.phase=='verify':
        summary=summary_data()
        for name,content in artifacts(summary).items():require((STUDY/name).read_text()==content,f'Derived study artifact mismatch: {name}')
        save(STUDY/'qa.json',dict(verified_utc=utc(),final_run_count=6,successful_runs=summary['successful_runs'],
                                independent_validation=True,exact_metrics=True,explicit_p1_checks=True,
                                summaries_recomputed_from_raw=True,comparisons_exact=True,**protected_check()))
        print(json.dumps(dict(successful_runs=summary['successful_runs'],timing=summary['timing'],protection=summary['protection']),indent=2))
        return 0
    prepare()
    if args.phase=='prepare':return 0
    if args.phase=='sanity':
        successful=[]
        for i,b,m in SMOKE:
            if args.backend and b != args.backend:
                continue
            m=args.mode
            r=execute(i,b,m,args.limit,STUDY/'sanity'/args.tag/f'{i}_{b}_{m}')
            successful.append(r['validation_status']=='VALID')
        return 0 if all(successful) else 2
    for i,b,m in SMOKE:
        sanity=list((STUDY/'sanity').glob(f'*/{i}_{b}_*/result.json'))
        final_baseline=STUDY/'runs'/f'{i}_{b}_baseline'/'result.json'
        if final_baseline.exists():
            sanity.append(final_baseline)
        require(any(read(p)['validation_status']=='VALID' and audit_run(p.parent,i,b,read(p)['mode']) for p in sanity),f'No validated policy-feasibility sanity evidence for {i}/{b}')
    for i,b,m in FINAL:execute(i,b,m,600,STUDY/'runs'/f'{i}_{b}_{m}')
    summary=summary_data()
    for name,content in artifacts(summary).items():(STUDY/name).write_text(content)
    print('SIX FINAL EXPERIMENTS COMPLETE',flush=True)
    return 0


if __name__=='__main__':
    sys.exit(main())
