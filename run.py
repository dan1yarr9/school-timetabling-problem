"""Portable entry point for whole-class and synchronized-group timetables."""
import argparse
import json
import math
import platform
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from config import read, save, digest, with_groups, VERSION
from validator import validate, input_errors
from metrics import evaluate


def run_solve(args):
    import ortools
    from model import solve
    data = read(args.input)
    errors = input_errors(data)
    if errors:
        raise ValueError(f'Invalid input: {errors}')
    out = Path(args.output)
    if out.exists() and any(out.iterdir()):
        raise ValueError('Output directory is not empty; choose a new directory.')
    out.mkdir(parents=True, exist_ok=True)
    result = solve(data, args.backend, args.mode, args.time_limit, seed=args.seed,
                   workers=args.workers, log_path=out/'solver.log', diagnostic=True)
    tt = result.pop('timetable')
    result.update(input_hash=digest(data), backend=args.backend, mode=args.mode, model_version=VERSION,
                  python=platform.python_version(), ortools=ortools.__version__)
    if data['policies'].get('start_at_first_period', False):
        result.update(start_at_first_period=True, model_version='synchronized-groups-3.1.0-start-p1')
    result['validation_status'] = 'NO_SOLUTION'
    if tt is not None:
        save(out/'timetable.json', tt)
        report = validate(data, read(out/'timetable.json'))
        save(out/'validation.json', report)
        result['validation_status'] = 'VALID' if report['valid'] else 'INVALID'
        if report['valid']:
            result.update(evaluate(data, tt))
            if args.mode == 'optimization':
                objective = float(Fraction(result['I']))
                if abs(objective - result['raw_objective']) > 1e-4:
                    raise ValueError('Exported objective differs from solver objective')
                result['gap'] = (objective-result['beta'])/max(1, abs(objective))
    save(out/'result.json', result)
    print(json.dumps({k:result.get(k) for k in
                     ('native_status','validation_status','F','solve_time')}, ensure_ascii=True))
    return 0 if result['validation_status'] == 'VALID' else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('solve', help='Solve one independent instance')
    p.add_argument('--input', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--backend', choices=['CP-SAT','SCIP'], default='CP-SAT')
    p.add_argument('--mode', choices=['baseline','optimization'], default='optimization')
    p.add_argument('--time-limit', type=float, default=600)
    p.add_argument('--workers', type=int, help='Default: CP-SAT 4, SCIP 1')
    p.add_argument('--seed', type=int, default=17)
    p = sub.add_parser('validate', help='Validate an exported timetable without solving')
    p.add_argument('--input', required=True, type=Path)
    p.add_argument('--schedule', required=True, type=Path)
    p = sub.add_parser('prepare-groups', help='Write a new grouped input without running a solver')
    p.add_argument('--input', required=True, type=Path)
    p.add_argument('--groups', required=True, type=Path, help='class -> subject -> group -> size JSON')
    p.add_argument('--output', required=True, type=Path)
    sub.add_parser('verify-evidence', help='Check all recorded schedules, metrics and hashes')
    sub.add_parser('sync-results', help='Regenerate index, dashboard data and README statistics')
    p = sub.add_parser('serve', help='Serve the built research dashboard locally')
    p.add_argument('--port', type=int, default=8000)
    p.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args(argv)
    if args.command == 'prepare-groups':
        if args.output.exists():
            parser.error('Output already exists; choose a new file')
        data = with_groups(read(args.input), read(args.groups))
        save(args.output, data)
        print('Grouped input prepared; no solver was started.')
        return 0
    if args.command == 'solve':
        if args.workers is None:
            args.workers = 4 if args.backend == 'CP-SAT' else 1
        if not math.isfinite(args.time_limit) or args.time_limit <= 0 or args.workers < 1:
            parser.error('time-limit must be finite and positive; workers must be positive')
        return run_solve(args)
    if args.command == 'validate':
        data = read(args.input)
        errors = input_errors(data)
        report = {'valid':False, 'errors':errors} if errors else validate(data,read(args.schedule))
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0 if report['valid'] else 2
    if args.command == 'verify-evidence':
        from benchmark import verify_evidence
        return verify_evidence()
    if args.command == 'sync-results':
        from benchmark import synchronize
        print(json.dumps(synchronize(), indent=2))
        return 0
    if args.command == 'serve':
        from scripts.build_frontend import build
        from live_api import serve
        build()
        serve(args.host, args.port, ROOT/'frontend/dist')
        return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        print(str(error).encode('ascii', 'backslashreplace').decode('ascii'), file=sys.stderr)
        sys.exit(2)
