"""Subprocess-only instrumentation around the frozen research solver.

Instrumentation does not alter the mathematical formulation or validation rules.
Native SCIP output goes to stderr; stdout carries JSON Lines on a dedicated descriptor.
"""
import argparse
import json
import os
import sys
import signal
import threading
import time
from fractions import Fraction
from pathlib import Path

from config import read, save, digest, VERSION
from validator import input_errors, validate
from metrics import evaluate
from benchmark import class_context, number


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--backend', choices=['CP-SAT', 'SCIP'], required=True)
    parser.add_argument('--time-limit', type=float, required=True)
    args = parser.parse_args()
    # Also terminate if the supervisor disappears abruptly on Linux.
    if sys.platform.startswith('linux'):
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), 'PR_SET_PDEATHSIG failed')
        if os.getppid() == 1:
            return 1
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    stream = os.fdopen(os.dup(1), 'w', buffering=1)
    os.dup2(2, 1)  # Capture native C/C++ SCIP output without corrupting JSONL.
    lock = threading.Lock()
    started = time.perf_counter()

    def emit(kind, message, **fields):
        with lock:
            stream.write(json.dumps(dict(type=kind, elapsed=time.perf_counter()-started,
                                         message=message, **fields), ensure_ascii=False) + '\n')

    try:
        emit('RUN', 'Деректер оқылуда', stage='data')
        data = read(args.input)
        errors = input_errors(data)
        if errors:
            raise ValueError(str(errors))
        emit('RUN', 'Кіріс деректері тексерілді', stage='model', input_hash=digest(data))
        import ortools
        import model

        # Observe model construction; do not rebuild or change any constraints.
        original_build = model.build
        scale = {}

        def observed_build(*values, **options):
            built = original_build(*values, **options)
            info = built[2]
            scale.update(info['scale'])
            emit('MODEL', 'Үлгі құрылды', stage='model', variables=info['variables'],
                 constraints=info['constraints'], build_time=info['build_time'], U=scale['U'])
            return built

        model.build = observed_build

        class Monitor:
            def check(self):
                pass

            def observe_scip_threads(self):
                pass

            def solve_phase(self, stop, limit):
                emit('SOLVER', 'Іздеу басталды', stage='solver', time_limit=limit)
                if args.backend != 'CP-SAT':
                    return
                solver = stop.__self__
                original_solve = solver.solve
                unit = float(Fraction(scale['U']))
                last_bound = [None]

                def bound(value):
                    if value != last_bound[0]:
                        last_bound[0] = value
                        emit('BOUND', 'best bound жаңарды', bound_I=value, bound_F=value/unit)

                solver.best_bound_callback = bound

                def observed_solve(native_model, callback):
                    original_callback = callback.on_solution_callback

                    def incumbent():
                        original_callback()
                        objective = callback.objective_value
                        lower = callback.best_objective_bound
                        emit('INCUMBENT', 'Жаңа шешім', objective_I=objective,
                             incumbent_F=objective/unit, bound_I=lower, bound_F=lower/unit,
                             gap=(objective-lower)/max(1, abs(objective)))

                    callback.on_solution_callback = incumbent
                    return original_solve(native_model, callback)

                solver.solve = observed_solve

        workers = 4 if args.backend == 'CP-SAT' else 1
        result = model.solve(data, args.backend, 'optimization', args.time_limit,
                             seed=17, workers=workers, log_path=output/'solver.log',
                             diagnostic=True, monitor=Monitor())
        timetable = result.pop('timetable')
        result.update(input_hash=digest(data), backend=args.backend, mode='optimization',
                      model_version=VERSION, python=sys.version.split()[0], ortools=ortools.__version__,
                      validation_status='NO_SOLUTION')
        if data['policies'].get('start_at_first_period', False):
            result.update(start_at_first_period=True, model_version='synchronized-groups-3.1.0-start-p1')
        fields = dict(native_status=result['native_status'], solve_time=result['solve_time'])
        if result.get('raw_objective') is not None:
            unit = float(Fraction(scale['U']))
            objective = result['raw_objective']
            lower = result.get('beta')
            fields.update(incumbent_F=objective/unit, bound_F=lower/unit if lower is not None else None,
                          bound_I=lower, gap=(objective-lower)/max(1, abs(objective)) if lower is not None else None)
        emit('SOLVER', 'Іздеу аяқталды', stage='validation', **fields)
        payload = None
        if timetable is not None:
            save(output/'timetable.json', timetable)
            emit('VALIDATION', 'Тәуелсіз тексеру', stage='validation', validation_status='PENDING')
            report = validate(data, read(output/'timetable.json'))
            save(output/'validation.json', report)
            result['validation_status'] = 'VALID' if report['valid'] else 'INVALID'
            if report['valid']:
                exact = evaluate(data, timetable)
                if abs(float(Fraction(exact['I'])) - result['raw_objective']) > 1e-4:
                    raise ValueError('Exported objective differs from native objective')
                result.update(exact)
                result['gap'] = (float(Fraction(result['I']))-result['beta'])/max(1, abs(float(Fraction(result['I']))))
                payload = dict(lessons=timetable, classes={
                    c: class_context(data, timetable, c) for c in data['classes']})
            emit('VALIDATION', result['validation_status'], stage='result',
                 validation_status=result['validation_status'], errors=report['errors'])
        else:
            emit('VALIDATION', 'Кесте алынбады', stage='result', validation_status='NO_SOLUTION')
        save(output/'result.json', result)
        result['values'] = {k: number(result.get(k)) for k in ('F','D','B','Z','E','Bn','Zn','I','U')}
        save(output/'ui-result.json', dict(result=result, timetable=payload))
        emit('RESULT', result['validation_status'], stage='timetable' if payload else 'result',
             validation_status=result['validation_status'], **fields)
        return 0 if payload else 2
    except Exception as error:
        emit('ERROR', str(error), stage='error')
        return 1
    finally:
        stream.close()


if __name__ == '__main__':
    sys.exit(main())
