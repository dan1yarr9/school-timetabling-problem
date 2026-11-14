"""Equivalent factored formulation: lesson slot + teacher + room selection.

For any selected class/subject/time, every lesson group chooses one eligible
teacher and room. All groups share the class lesson variable x, so they attend
the same subject simultaneously. Unsplit subjects use one implicit whole class.
The two backends use the same loops, constraints and objective scale.
"""
from collections import defaultdict
from fractions import Fraction as F
import math, time
from ortools.sat.python import cp_model
from ortools.linear_solver import pywraplp
from config import slots, lesson_groups
from validator import input_errors
from metrics import scaling, totals


def binary(value):
    if not math.isfinite(value) or min(abs(value), abs(value - 1)) > 1e-6: raise ValueError(
        f'Nonbinary export: {value}')
    return int(value >= .5)


def build(data, backend, optimization, monitor=None):
    start = time.perf_counter();
    cp = backend == 'CP-SAT'
    m = cp_model.CpModel() if cp else pywraplp.Solver.CreateSolver('SCIP')
    if m is None: raise RuntimeError('SCIP unavailable')
    boolean = m.new_bool_var if cp else m.BoolVar;
    add = m.add if cp else m.Add

    def total(vs):
        return cp_model.LinearExpr.sum(vs) if cp else m.Sum(vs)

    def sparse_row(positive, negative=(), lower=0, upper=0):
        if cp:
            if lower == upper == 0 and len(negative) == 1:
                add(total(positive) == negative[0]);
                return
            if lower == upper == 0 and len(positive) == 1 and negative:
                add(positive[0] == total(negative));
                return
            expr = total(positive) if not negative else total(positive) - total(negative)
            if lower == upper:
                add(expr == lower)
            else:
                if lower is not None: add(expr >= lower)
                if upper is not None: add(expr <= upper)
        else:
            ct = m.RowConstraint(-m.infinity() if lower is None else lower,
                                 m.infinity() if upper is None else upper, '')
            coefficients = defaultdict(int)
            for v in positive: coefficients[v] += 1
            for v in negative: coefficients[v] -= 1
            for v, a in coefficients.items(): ct.SetCoefficient(v, a)

    x = {};
    o = {};
    teacher = {};
    room = {};
    t_slot = defaultdict(list);
    r_slot = defaultdict(list)
    t_day = defaultdict(list);
    t_week = defaultdict(list);
    assignments = 0
    avail = {g: {k: set(v['available']) for k, v in data[g].items()} for g in
             ('classes', 'subjects', 'teachers', 'rooms')}
    qualified = {t: set(map(tuple, v['qualified'])) for t, v in data['teachers'].items()}
    # Reverse qualification index and immutable room equipment sets. Same order,
    # variables, constraints and exact objective as the frozen formulation.
    eligible_teachers = defaultdict(list)
    for t in data['teachers']:
        for key in qualified[t]: eligible_teachers[key].append(t)
    room_equipment = {r: frozenset(v['equipment']) for r, v in data['rooms'].items()}
    eligible_rooms = {}
    for c, cl in data['classes'].items():
        for s, sub in data['subjects'].items():
            for g, size in lesson_groups(data, c, s).items():
                eligible_rooms[c, s, g] = [r for r, v in data['rooms'].items() if
                                           v['capacity'] >= size and set(sub['equipment']) <= room_equipment[r]]
    for c, cl in data['classes'].items():
        if monitor: monitor.check()
        for s, sub in data['subjects'].items():
            active = data['curriculum'][c].get(s, {}).get('h', 0) > 0
            eligible_t = eligible_teachers[c, s]
            for d, ps in data['days'].items():
                for p in ps:
                    key = (c, s, d, p);
                    sl = f'{d}:{p}';
                    x[key] = boolean('x_' + str(len(x)))
                    ts = [t for t in eligible_t if sl in avail['teachers'][t]]
                    for g in lesson_groups(data, c, s):
                        group_key = (*key, g);
                        teacher[group_key] = [];
                        room[group_key] = []
                        rs = [r for r in eligible_rooms[c, s, g] if sl in avail['rooms'][r]]
                        if active and sl in avail['classes'][c] and sl in avail['subjects'][s] and ts and rs:
                            assignments += len(ts) * len(rs)
                            for t in ts:
                                v = boolean('t_' + str(len(t_week[t])) + '_' + t);
                                teacher[group_key].append((t, v))
                                t_slot[t, sl].append(v);
                                t_day[t, d].append(v);
                                t_week[t].append(v)
                            for r in rs:
                                v = boolean('r_' + str(len(r_slot[r, sl])) + '_' + r + '_' + sl);
                                room[group_key].append((r, v));
                                r_slot[r, sl].append(v)
                        # Each group's assignments equal the SAME lesson variable.
                        sparse_row([v for _, v in teacher[group_key]], [x[key]])
                        sparse_row([v for _, v in room[group_key]], [x[key]])
            h = data['curriculum'][c].get(s, {}).get('h', 0)
            sparse_row([x[c, s, d, p] for d, ps in data['days'].items() for p in ps], lower=h, upper=h)
        for d, ps in data['days'].items():
            for p in ps:
                o[c, d, p] = boolean(f'o_{c}_{d}_{p}');
                sparse_row([o[c, d, p]], [x[c, s, d, p] for s in data['subjects']])
            if ps and data['policies'].get('start_at_first_period', False):
                add(o[c, d, 'P1'] == 1)
            daily = total([o[c, d, p] for p in ps]);
            add(daily >= cl['lower'][d]);
            add(daily <= cl['upper'][d])
            add(total([x[c, s, d, p] for s, v in data['curriculum'][c].items() if v['L'] >= 9 for p in ps]) <=
                cl['eta'][d])
            for s, v in data['curriculum'][c].items(): add(total([x[c, s, d, p] for p in ps]) <= v['daily_cap'][d])
            if data['policies']['contiguous']:
                prev = 0;
                starts = []
                for p in ps:
                    v = boolean(f'v_{c}_{d}_{p}');
                    cur = o[c, d, p]
                    add(v >= cur - prev);
                    add(v <= cur);
                    add(v <= 1 - prev);
                    prev = cur;
                    starts.append(v)
                add(total(starts) <= 1)
    for vs in (*t_slot.values(), *r_slot.values()): sparse_row(vs, lower=None, upper=1)
    for t, v in data['teachers'].items():
        sparse_row(t_week[t], lower=None, upper=v['weekly_cap'])
        for d in data['days']: sparse_row(t_day[t, d], lower=None, upper=v['daily_cap'][d])
    if data['policies']['same_teacher']:
        y = {}
        for c, cur in data['curriculum'].items():
            for s, v in cur.items():
                if not v['h']: continue
                ts = [t for t in data['teachers'] if (c, s) in qualified[t]]
                for g in lesson_groups(data, c, s):
                    for t in ts: y[c, s, g, t] = boolean(f'y_{c}_{s}_{g}_{t}')
                    add(total([y[c, s, g, t] for t in ts]) == 1)
        for (c, s, d, p, g), choices in teacher.items():
            for t, v in choices: add(v <= y[c, s, g, t])
    for fix in data['fixed']:
        key = tuple(fix[k] for k in ('class', 'subject', 'day', 'period'));
        add(x[key] == 1)
        for field, choices in [('teacher', teacher), ('room', room)]:
            if field in fix: add(total([v for k, v in choices[(*key, fix.get('group'))] if k == fix[field]]) == 1)
    scale = scaling(data)
    if optimization:
        wc = totals(data);
        Q = scale['Q'];
        deviations = [];
        B = [];
        pairs = []
        for c in data['classes']:
            for d, ps in data['days'].items():
                load = total([cur['L'] * x[c, s, d, p] for s, cur in data['curriculum'][c].items() for p in ps])
                if cp:
                    v = m.new_int_var(0, Q * wc[c], f'delta_{c}_{d}');
                    m.add_abs_equality(v, Q * load - wc[c] * int(Q * F(data['K'][d])))
                else:
                    v = m.NumVar(0, wc[c], f'delta_{c}_{d}');
                    target = float(wc[c] * F(data['K'][d]));
                    add(v >= load - target);
                    add(v >= target - load)
                deviations.append(v)
                z = {p: total([x[c, s, d, p] for s, cur in data['curriculum'][c].items() if cur['L'] >= 9]) for p in ps}
                for p, pp in zip(ps, ps[1:]):
                    b = boolean(f'b_{c}_{d}_{p}');
                    add(b <= z[p]);
                    add(b <= z[pp]);
                    add(b >= z[p] + z[pp] - 1);
                    pairs.append(b)
                for s, cur in data['curriculum'][c].items(): B.extend(
                    cur['L'] * data['M'][f'{d}:{p}'] * x[c, s, d, p] for p in ps)
        ad, bc, zc = scale['coefficients'];
        objective = ad * (1 if cp else Q) * total(deviations) + bc * total(B) + zc * total(pairs)
        m.minimize(objective) if cp else m.Minimize(objective)
    has_groups = any('groups' in v for cur in data['curriculum'].values() for v in cur.values())
    info = dict(implicit_admissible_q_count=assignments, actual_q_variables=0,
                formulation='synchronized_groups_v3' if has_groups else 'factored_equivalent_v1',
                group_assignment_count=sum(
                    len(lesson_groups(data, c, s)) * v['h'] for c, cur in data['curriculum'].items() for s, v in
                    cur.items()),
                variables=len(m.proto.variables) if cp else m.NumVariables(),
                constraints=len(m.proto.constraints) if cp else m.NumConstraints(),
                scale=scale, hint_count=len(m.proto.solution_hint.vars) if cp else 0,
                build_time=time.perf_counter() - start)
    if data['policies'].get('start_at_first_period', False):
        info.update(start_at_first_period=True,
                    start_at_first_period_constraints=len(data['classes'])*sum(bool(ps) for ps in data['days'].values()))
    if cp:
        err = m.validate()
        if err: raise ValueError('MODEL_INVALID: ' + err)
    return m, (x, teacher, room), info


def export(decisions, get):
    x, teachers, rooms = decisions;
    lessons = []
    for (c, s, d, p, g), choices in teachers.items():
        yes = binary(get(x[c, s, d, p]));
        ts = [t for t, q in choices if binary(get(q))];
        rs = [r for r, q in rooms[c, s, d, p, g] if binary(get(q))]
        if len(ts) != yes or len(rs) != yes: raise ValueError('Export linking mismatch')
        if yes:
            row = dict(zip(('class', 'subject', 'teacher', 'room', 'day', 'period'), (c, s, ts[0], rs[0], d, p)))
            if g is not None: row['group'] = g
            lessons.append(row)
    return lessons


def configure_scip_threads(model, requested, strict=False):
    """Return acceptance honestly. Unsupported requests fall back to one thread."""
    error = None
    try:
        accepted = bool(model.SetNumThreads(requested))
    except Exception as e:
        accepted = False;error = repr(e)
    if strict and not accepted: raise RuntimeError(
        f'STRICT_WORKERS_UNSUPPORTED: SCIP rejected {requested}; no single-thread fallback permitted')
    configured = requested if accepted else 1
    if not accepted and not model.SetNumThreads(1): raise RuntimeError('SCIP rejects single-thread fallback')
    return dict(requested_workers=requested, thread_setting_accepted=accepted,
                configured_workers=configured, effective_workers=None, thread_setting_error=error)


def solve(data, backend, mode, limit, seed=17, log_path=None, workers=8, monitor=None, diagnostic=False,
          strict_workers=True):
    errs = input_errors(data)
    if errs: raise ValueError('INPUT_INVALID: ' + str(errs))
    m, decisions, result = build(data, backend, mode == 'optimization', monitor)
    result.update(native_status=None, status_code=None, first_solution_time=None, raw_objective=None, beta=None,
                  timetable=None, workers=workers, requested_workers=workers, effective_workers=None, solver_seed=seed,
                  time_limit=limit, binary_export_tolerance=1e-6)
    log = open(log_path, 'w', encoding='utf-8', buffering=1) if log_path else None
    start = time.perf_counter()
    try:
        if backend == 'CP-SAT':
            solver = cp_model.CpSolver();
            p = solver.parameters;
            p.max_time_in_seconds = limit;
            p.num_search_workers = workers
            p.random_seed = seed;
            p.relative_gap_limit = 0;
            p.absolute_gap_limit = 0;
            p.stop_after_first_solution = mode == 'baseline'
            p.log_search_progress = False
            if diagnostic and log: p.log_search_progress = True;p.log_to_stdout = False;solver.log_callback = lambda \
                s: log.write(s + '\n')
            result['thread_setting_accepted'] = True;
            result['configured_workers'] = workers
            result['effective_workers'] = workers

            class First(cp_model.CpSolverSolutionCallback):
                def on_solution_callback(self):
                    if result['first_solution_time'] is None: result[
                        'first_solution_time'] = time.perf_counter() - start

            if monitor: monitor.solve_phase(solver.stop_search, limit)
            result['parameters'] = str(p);
            start = time.perf_counter();
            status = solver.solve(m, First());
            result.update(native_status=solver.status_name(status), status_code=int(status),
                          solve_time=solver.wall_time, response_stats=solver.response_stats())
            if mode == 'optimization': result.update(
                raw_objective=solver.objective_value if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None,
                beta=solver.best_objective_bound)
            get = solver.value
        else:
            result.update(configure_scip_threads(m, workers, strict_workers))
            if monitor: monitor.observe_scip_threads()
            params = f'randomization/randomseedshift = {seed}\nrandomization/permutationseed = {seed}\nrandomization/lpseed = {seed}\nlimits/gap = 0\nlimits/absgap = 0\nnumerics/feastol = 1e-6'
            if strict_workers: params += f'\nparallel/minnthreads = {workers}'
            if mode == 'baseline': params += '\nlimits/solutions = 1'
            if not m.SetSolverSpecificParametersAsString(params): raise RuntimeError('SCIP parameter setting rejected')
            m.SetTimeLimit(int(limit * 1000));
            result['parameters'] = params;
            result['feasibility_tolerance'] = 1e-6
            if diagnostic: m.EnableOutput()
            result['first_solution_note'] = 'MPSolver does not expose first-incumbent timing; kept null'
            if monitor: monitor.solve_phase(m.InterruptSolve, limit)
            start = time.perf_counter();
            status = m.Solve();
            result['solve_time'] = time.perf_counter() - start
            status_names = {getattr(pywraplp.Solver, n): n for n in
                            ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNBOUNDED', 'ABNORMAL', 'MODEL_INVALID',
                             'NOT_SOLVED')}
            result.update(native_status=status_names.get(status, str(status)), status_code=status)
            if mode == 'optimization': result.update(
                raw_objective=m.Objective().Value() if result['native_status'] in ('OPTIMAL', 'FEASIBLE') else None,
                beta=m.Objective().BestBound())
            get = lambda v: v.solution_value()
        result['solve_wall_time'] = time.perf_counter() - start
        if result['native_status'] in ('OPTIMAL', 'FEASIBLE'):
            export_start = time.perf_counter();
            result['timetable'] = export(decisions, get)
            result['export_time'] = time.perf_counter() - export_start
        if log: log.write(str({k: v for k, v in result.items() if k != 'timetable'}) + '\n')
    finally:
        if log: log.close()
    return result
