"""Local HTTP/SSE service; each solver runs in an isolated process group."""
import json
import os
import math
from fractions import Fraction
import signal
import subprocess
import sys
import threading
import time
import uuid
import warnings
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from config import read, save
from assistant import Assistant, AssistantBusy, AssistantUnavailable

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / 'outputs/live'
PRESETS = {
    'A': dict(instance='S6_202', backend='CP-SAT', mode='optimization', seed=17, workers=4,
              published='S6_202_CP-SAT_optimization', start_at_first_period=True, dataset='revised'),
    'B': dict(instance='S6_101', backend='SCIP', mode='optimization', seed=17, workers=1,
              published='S6_101_SCIP_optimization', start_at_first_period=True, dataset='revised'),
}
ARTIFACTS = ('metadata.json', 'events.jsonl', 'stdout.log', 'stderr.log', 'solver.log',
             'result.json', 'validation.json', 'timetable.json', 'ui-result.json')
TERMINAL = {'COMPLETED', 'NO_SOLUTION', 'INVALID', 'FAILED', 'CANCELLED'}


class Run:
    def __init__(self, identity, config, folder):
        self.id, self.config, self.folder = identity, config, folder
        self.state, self.stage = 'RUNNING', 'data'
        self.created = time.time()
        self.started = time.monotonic()
        self.finished = None
        self.events = []
        self.latest = {}
        self.process = None
        self.pending_result = None
        self.condition = threading.Condition(threading.RLock())
        self.subscribers = 0
        self.last_client = time.monotonic()
        self.cancel_at = None
        self.cancel_reason = None

    def snapshot(self):
        with self.condition:
            return dict(id=self.id, **self.config, state=self.state, stage=self.stage,
                        created=self.created, elapsed=self.latest.get('final_elapsed', time.monotonic()-self.started),
                        latest=self.latest.copy(), artifacts=[n for n in ARTIFACTS if (self.folder/n).is_file()])

    def persist(self):
        save(self.folder/'metadata.json', self.snapshot())

    def emit(self, event):
        with self.condition:
            event = dict(event, id=len(self.events)+1)
            self.events.append(event)
            if event.get('stage'):
                self.stage = event['stage']
            for key in ('incumbent_F','bound_F','bound_I','gap','native_status','validation_status',
                        'variables','constraints','build_time','solve_time','U'):
                if key in event:
                    self.latest[key] = event[key]
            with (self.folder/'events.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(event, ensure_ascii=False)+'\n')
            self.condition.notify_all()


class RunManager:
    def __init__(self, folder=LIVE):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.runs = {}
        self.closed = False
        for path in folder.glob('*/metadata.json'):
            try:
                self._restore(path)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                warnings.warn(f'Cannot restore live history {path.parent.name}: {error}', RuntimeWarning)
        self.watchdog = threading.Thread(target=self._watch, daemon=True)
        self.watchdog.start()

    def _restore(self, path):
        meta = read(path)
        if (not isinstance(meta, dict) or meta.get('id') != path.parent.name or
            not isinstance(meta.get('latest', {}), dict) or
            not isinstance(meta.get('stage'), str) or not isinstance(meta.get('state'), str) or
            any(type(meta.get(key)) not in (int, float) or not math.isfinite(meta[key]) or meta[key] < 0
                for key in ('created', 'elapsed'))):
            raise ValueError('Invalid run metadata')
        config = {k: meta[k] for k in ('preset','instance','backend','mode','seed','workers','published','time_limit')}
        config.update(start_at_first_period=meta.get('start_at_first_period', False), dataset=meta.get('dataset', 'published'))
        run = Run(meta['id'], config, path.parent)
        run.created = meta['created']
        run.state = meta['state'] if meta['state'] in TERMINAL else 'FAILED'
        run.stage = meta['stage'] if meta['state'] in TERMINAL else 'error'
        run.latest = meta.get('latest', {})
        run.latest['final_elapsed'] = meta['elapsed']
        if (path.parent/'events.jsonl').exists():
            lines = (path.parent/'events.jsonl').read_text(encoding='utf-8').splitlines()
            for index, line in enumerate(lines):
                try:
                    event = json.loads(line)
                except ValueError:
                    if index != len(lines)-1:
                        raise
                    warnings.warn(f'Ignoring torn final event in {run.id}', RuntimeWarning)
                    # Repair the journal before appending restart events.
                    with (path.parent/'events.jsonl').open('w', encoding='utf-8') as stream:
                        for retained in run.events:
                            stream.write(json.dumps(retained, ensure_ascii=False)+'\n')
                    break
                if not isinstance(event, dict) or type(event.get('id')) is not int or event['id'] != len(run.events)+1:
                    raise ValueError('Invalid event journal')
                run.events.append(event)
        self.runs[run.id] = run
        if meta['state'] not in TERMINAL:
            run.emit(dict(type='ERROR', elapsed=meta['elapsed'], message='Алдыңғы процесс аяқталмай үзілді',
                          stage='error', state='FAILED', terminal=True))
            run.persist()

    def start(self, preset, limit):
        if not isinstance(preset, str) or preset not in PRESETS or type(limit) not in (int, float) or not 1 <= limit <= 600:
            raise ValueError('Preset немесе time limit жарамсыз (1–600 s)')
        with self.lock:
            if self.closed:
                raise ValueError('Қызмет тоқтатылған')
            active = next((r for r in self.runs.values() if r.state not in TERMINAL), None)
            if active:
                raise RuntimeError(active.id)
            identity = uuid.uuid4().hex
            config = dict(PRESETS[preset], preset=preset, time_limit=limit)
            path = self.folder/identity
            path.mkdir()
            run = Run(identity, config, path)
            self.runs[identity] = run
            input_path = ROOT/'data/start_p1_study/instances'/f'{config["instance"]}.json'
            command = [sys.executable, '-u', str(ROOT/'src/live_worker.py'), '--input', str(input_path),
                       '--output', str(path), '--backend', config['backend'], '--time-limit', str(limit)]
            run.persist()
            try:
                run.process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                               stderr=subprocess.PIPE, start_new_session=True)
            except Exception as error:
                run.state = 'FAILED'
                run.latest['final_elapsed'] = time.monotonic()-run.started
                run.emit(dict(type='ERROR', elapsed=0, message=str(error), stage='error', state='FAILED', terminal=True))
                run.persist()
                return run
            threading.Thread(target=self._collect, args=(run,), daemon=True).start()
            return run

    def _read(self, run, pipe, name, structured):
        columns = None
        last_incumbent = last_bound = None
        with (run.folder/name).open('wb') as artifact:
            for raw in iter(pipe.readline, b''):
                artifact.write(raw)
                artifact.flush()
                line = raw.decode('utf-8', errors='replace').rstrip()
                if not line:
                    continue
                if structured:
                    try:
                        event = json.loads(line)
                        if not isinstance(event, dict) or not isinstance(event.get('type'), str):
                            raise ValueError('Invalid worker event')
                    except ValueError:
                        event = dict(type='ERROR', elapsed=time.monotonic()-run.started, message=line)
                else:
                    event = dict(type='SOLVER', elapsed=time.monotonic()-run.started, message=line, raw=True)
                if structured and event['type'] == 'RESULT':
                    # Publish the result only after the supervisor confirms exit
                    # and makes final metadata and result artifacts available.
                    with run.condition:
                        run.pending_result = event
                    continue
                run.emit(event)
                # Only parse SCIP's explicitly labeled native table. Its rounded
                # bounds are provisional; final metrics come from exact validation.
                if not structured and run.config['backend'] == 'SCIP' and '|' in line:
                    cells = [cell.strip() for cell in line.split('|')]
                    if 'dualbound' in cells and 'primalbound' in cells:
                        columns = (cells.index('dualbound'), cells.index('primalbound'))
                    elif columns and len(cells) > max(columns) and run.latest.get('U'):
                        def finite(token):
                            try:
                                value = float(token)
                                return value if math.isfinite(value) and abs(value) < 1e19 else None
                            except ValueError:
                                return None
                        lower, objective = (finite(cells[i]) for i in columns)
                        unit = float(Fraction(run.latest['U']))
                        fields = {}
                        if lower is not None:
                            fields.update(bound_I=lower, bound_F=lower/unit)
                        if objective is not None:
                            fields.update(objective_I=objective, incumbent_F=objective/unit)
                        if lower is not None and objective is not None:
                            fields['gap'] = max(0, (objective-lower)/max(1, abs(objective)))
                        if lower is not None and lower != last_bound:
                            last_bound = lower
                            run.emit(dict(type='BOUND', elapsed=time.monotonic()-run.started,
                                          message='SCIP best bound жаңарды', **fields))
                        if objective is not None and objective != last_incumbent:
                            last_incumbent = objective
                            run.emit(dict(type='INCUMBENT', elapsed=time.monotonic()-run.started,
                                          message='SCIP шешімі жаңарды', **fields))
        pipe.close()

    def _collect(self, run):
        try:
            self._collect_result(run)
        except Exception as error:
            if run.process and run.process.poll() is None:
                self.cancel(run, 'Worker supervision failed')
                try:
                    run.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(run.process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    run.process.wait(timeout=2)
            with run.condition:
                run.state, run.stage = 'FAILED', 'error'
                run.finished = time.time()
                run.latest['final_elapsed'] = time.monotonic()-run.started
                run.emit(dict(type='ERROR', elapsed=run.latest['final_elapsed'], message=str(error),
                              state='FAILED', stage='error', terminal=True))
                run.persist()

    def _collect_result(self, run):
        readers = [threading.Thread(target=self._read, args=(run, run.process.stdout, 'stdout.log', True)),
                   threading.Thread(target=self._read, args=(run, run.process.stderr, 'stderr.log', False))]
        for reader in readers:
            reader.start()
        log_position = 0
        # CP-SAT diagnostic logs are produced by the existing log callback.
        while True:
            log = run.folder/'solver.log'
            if log.exists():
                with log.open(encoding='utf-8', errors='replace') as stream:
                    stream.seek(log_position)
                    chunk = stream.read()
                    log_position = stream.tell()
                for line in chunk.splitlines():
                    if line.strip():
                        run.emit(dict(type='SOLVER', elapsed=time.monotonic()-run.started, message=line, raw=True))
            if run.process.poll() is not None:
                break
            time.sleep(.12)
        for reader in readers:
            reader.join()
        with run.condition:
            result_file = run.folder/'result.json'
            if run.cancel_at is not None:
                state, stage = 'CANCELLED', 'cancelled'
            elif result_file.exists() and run.process.returncode in (0, 2):
                result = read(result_file)
                status = result['validation_status']
                if status not in ('VALID', 'INVALID', 'NO_SOLUTION'):
                    raise ValueError('Invalid worker result status')
                state = 'COMPLETED' if status == 'VALID' else status
                stage = (run.pending_result or {}).get('stage', run.stage)
            else:
                state, stage = 'FAILED', 'error'
            run.finished = time.time()
            run.latest['final_elapsed'] = time.monotonic()-run.started
            if state in ('COMPLETED', 'INVALID', 'NO_SOLUTION'):
                if run.pending_result is not None:
                    run.emit(run.pending_result)
            run.emit(dict(type='ERROR' if state == 'FAILED' else 'RUN',
                          elapsed=run.latest['final_elapsed'], message=run.cancel_reason or state,
                          state=state, stage=stage, terminal=True))
            # Publish terminal state after the complete journal and metadata are
            # durable, so history restoration cannot race final persistence.
            save(run.folder/'metadata.json', dict(run.snapshot(), state=state))
            run.state = state

    def cancel(self, run, reason='Іске қосу тоқтатылды'):
        with run.condition:
            if run.state in TERMINAL or run.cancel_at is not None:
                return
            run.cancel_at = time.monotonic()
            run.cancel_reason = reason
            run.emit(dict(type='RUN', elapsed=time.monotonic()-run.started, message=reason, stage='cancelling'))
            try:
                os.killpg(run.process.pid, signal.SIGTERM)
            except (ProcessLookupError, AttributeError):
                pass

    def _watch(self):
        while not self.closed:
            with self.lock:
                runs = list(self.runs.values())
            for run in runs:
                if run.state in TERMINAL:
                    continue
                now = time.monotonic()
                if run.cancel_at is not None and now-run.cancel_at > 2:
                    try:
                        os.killpg(run.process.pid, signal.SIGKILL)
                    except (ProcessLookupError, AttributeError):
                        pass
                elif run.subscribers == 0 and now-run.last_client > 12:
                    self.cancel(run, 'Қосылым үзілді; іске қосу тоқтатылды')
                elif now-run.started > run.config['time_limit']+90:
                    self.cancel(run, 'Процесс уақытының шегі аяқталды')
            time.sleep(.25)

    def close(self):
        self.closed = True
        with self.lock:
            runs = list(self.runs.values())
        for run in runs:
            self.cancel(run, 'Қызмет тоқтатылды')
        for run in runs:
            if run.process and run.process.poll() is None:
                try:
                    run.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(run.process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    run.process.wait(timeout=2)


def make_handler(manager, directory, assistant=None):
    assistant = assistant or Assistant(manager, PRESETS)

    class Handler(SimpleHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, fmt, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def json(self, status, value):
            payload = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.close_connection = True
            self.end_headers()
            self.wfile.write(payload)

        def find_run(self, parts):
            if len(parts) <= 3 or parts[:3] != ['', 'api', 'runs']:
                return None
            with manager.lock:
                return manager.runs.get(parts[3])

        def do_GET(self):
            if self.headers.get('Sec-Fetch-Site') == 'cross-site':
                return self.json(403, {'error':'Cross-site request rejected'})
            path = urlsplit(self.path).path
            if not path.startswith('/api/'):
                return super().do_GET()
            parts = path.split('/')
            if path == '/api/assistant/status':
                return self.json(200, assistant.status())
            if path == '/api/presets':
                return self.json(200, PRESETS)
            if path == '/api/runs':
                with manager.lock:
                    runs = [r.snapshot() for r in manager.runs.values()]
                return self.json(200, sorted(runs, key=lambda r: r['created'], reverse=True))
            run = self.find_run(parts)
            if not run:
                return self.json(404, {'error':'Іске қосу табылмады'})
            if len(parts) == 4:
                return self.json(200, run.snapshot())
            if len(parts) == 5 and parts[4] == 'events':
                return self.events(run)
            if len(parts) == 5 and parts[4] == 'result':
                if run.state not in TERMINAL:
                    return self.json(409, {'error':'Тексеру аяқталған жоқ'})
                artifact = run.folder/'ui-result.json'
                if artifact.exists() and run.state in ('COMPLETED','INVALID','NO_SOLUTION'):
                    return self.json(200, json.loads(artifact.read_text()))
                return self.json(404, {'error':'Нәтиже алынбады'})
            if len(parts) == 6 and parts[4] == 'artifacts' and parts[5] in ARTIFACTS:
                artifact = run.folder/parts[5]
                if not artifact.is_file():
                    return self.json(404, {'error':'Файл табылмады'})
                payload = artifact.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Disposition', f'attachment; filename="{artifact.name}"')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            self.json(404, {'error':'Жол табылмады'})

        def events(self, run):
            try:
                after = max(0, int(self.headers.get('Last-Event-ID', '0')))
            except ValueError:
                after = 0
            self.connection.settimeout(4)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            self.send_header('Cache-Control', 'no-cache, no-transform')
            self.send_header('Connection', 'close')
            self.send_header('X-Accel-Buffering', 'no')
            self.end_headers()
            self.close_connection = True
            with run.condition:
                run.subscribers += 1
                run.last_client = time.monotonic()
            try:
                while True:
                    with run.condition:
                        batch = [e for e in run.events if e['id'] > after]
                        terminal = run.state in TERMINAL
                        if not batch and not terminal:
                            run.condition.wait(timeout=1)
                    for event in batch:
                        self.wfile.write(f'id: {event["id"]}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n'.encode())
                        after = event['id']
                    if terminal:
                        break
                    self.wfile.write(b': heartbeat\n\n')
                    self.wfile.flush()
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
                pass
            finally:
                with run.condition:
                    run.subscribers -= 1
                    run.last_client = time.monotonic()

        def do_POST(self):
            if self.headers.get('Sec-Fetch-Site') == 'cross-site':
                return self.json(403, {'error':'Cross-site request rejected'})
            origin = self.headers.get('Origin')
            host = self.headers.get('Host', '')
            if origin and urlsplit(origin).netloc != host:
                return self.json(403, {'error':'Origin сәйкес емес'})
            if self.headers.get('Content-Type','').split(';')[0].strip().lower() != 'application/json':
                return self.json(415, {'error':'application/json қажет'})
            path = urlsplit(self.path).path
            try:
                size = int(self.headers.get('Content-Length', '0'))
                limit = 131072 if path == '/api/assistant/chat' else 4096
                if not 0 < size <= limit:
                    raise ValueError()
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError()
            except (ValueError, UnicodeError, TimeoutError, OSError):
                return self.json(400, {'error':'Сұрау жарамсыз'})
            if path == '/api/assistant/chat':
                try:
                    return self.json(200, assistant.chat(body))
                except ValueError as error:
                    return self.json(400, {'error':str(error)})
                except AssistantBusy as error:
                    return self.json(409, {'error':str(error)})
                except AssistantUnavailable as error:
                    return self.json(503, {'error':str(error), 'available':False})
            if path == '/api/runs':
                try:
                    run = manager.start(body.get('preset'), body.get('time_limit',60))
                except ValueError as error:
                    return self.json(400, {'error':str(error)})
                except RuntimeError as error:
                    return self.json(409, {'error':'Бір іске қосу орындалуда', 'active_run':str(error)})
                return self.json(201, run.snapshot())
            parts = path.split('/')
            if len(parts) == 5 and parts[4] == 'cancel':
                run = self.find_run(parts)
                if not run:
                    return self.json(404, {'error':'Іске қосу табылмады'})
                manager.cancel(run)
                return self.json(200, run.snapshot())
            self.json(404, {'error':'Жол табылмады'})
    return Handler


def serve(host, port, directory):
    manager = RunManager()
    server = ThreadingHTTPServer((host, port), make_handler(manager, directory))
    server.daemon_threads = True
    if threading.current_thread() is threading.main_thread():
        def terminate(signum, frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, terminate)
    print(f'Research instrument: http://{host}:{port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        manager.close()
        server.server_close()
