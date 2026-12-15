"""Malformed inputs and damaged worker state must fail without taking down services."""
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from config import read
from live_api import PRESETS, Run, RunManager
from test_live_api import service, request
from validator import input_errors, validate

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('field,value', [
    ('days', []), ('classes', None), ('teachers', []), ('policies', []),
    ('days', {'D1': []}), ('days', {'D1': 'P1'}),
    ('bells', {'D1:P1': []}), ('curriculum', {'C01': []}),
    ('subjects', {'S1': None}), ('fixed', [None]),
])
def test_invalid_json_shapes_return_schema_errors(field, value):
    data = deepcopy(read(ROOT/'data/example_tiny.json'))
    data[field] = value
    assert 'schema' in {error['category'] for error in input_errors(data)}
    assert validate(data, [])['valid'] is False


@pytest.mark.parametrize('limit', ['nan', 'inf', '-inf'])
def test_cli_rejects_nonfinite_limits_before_creating_output(tmp_path, limit):
    out = tmp_path/'run'
    result = subprocess.run([
        sys.executable, str(ROOT/'run.py'), 'solve', '--input', str(ROOT/'data/example_tiny.json'),
        '--output', str(out), '--time-limit='+limit,
    ], capture_output=True, text=True)
    assert result.returncode == 2
    assert 'finite and positive' in result.stderr
    assert not out.exists()


def completed_run(manager):
    folder = manager.folder/'saved'
    folder.mkdir()
    run = Run('saved', dict(PRESETS['A'], preset='A', time_limit=1), folder)
    run.state = 'COMPLETED'
    run.persist()
    manager.runs[run.id] = run
    return run


@pytest.mark.parametrize('suffix', ['', '/events', '/cancel'])
def test_unknown_api_prefix_cannot_address_real_run(service, suffix):
    manager, base = service
    run = completed_run(manager)
    with pytest.raises(HTTPError) as error:
        request(base, '/api/other/'+run.id+suffix, {} if suffix == '/cancel' else None)
    assert error.value.code == 404


@pytest.mark.parametrize('payload', [b'\xff', b'{', b'[]'])
def test_bad_http_json_returns_400_and_service_stays_alive(service, payload):
    _, base = service
    req = Request(base+'/api/runs', data=payload, headers={'Content-Type': 'application/json'})
    with pytest.raises(HTTPError) as error:
        urlopen(req, timeout=3)
    assert error.value.code == 400
    assert error.value.headers['Connection'] == 'close'
    assert request(base, '/api/presets') == PRESETS


@pytest.mark.parametrize('body', [None, {'preset': 'A'}])
def test_cross_site_requests_are_rejected(service, body):
    _, base = service
    with pytest.raises(HTTPError) as error:
        request(base, '/api/runs', body, {'Sec-Fetch-Site': 'cross-site'})
    assert error.value.code == 403


def test_corrupt_metadata_does_not_hide_good_history(tmp_path):
    folder = tmp_path/'history'
    initial = RunManager(folder)
    completed_run(initial)
    initial.close()
    corrupt = folder/'broken'
    corrupt.mkdir()
    (corrupt/'metadata.json').write_text('{')
    with pytest.warns(RuntimeWarning, match='Cannot restore live history broken'):
        restored = RunManager(folder)
    try:
        assert set(restored.runs) == {'saved'}
    finally:
        restored.close()


def test_torn_event_tail_recovers_interrupted_run_and_repairs_journal(tmp_path):
    folder = tmp_path/'history'
    path = folder/'interrupted'
    path.mkdir(parents=True)
    run = Run(path.name, dict(PRESETS['A'], preset='A', time_limit=1), path)
    run.emit(dict(type='RUN', message='Кесте', elapsed=0))
    run.persist()
    with (path/'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write('{"id":2')
    with pytest.warns(RuntimeWarning, match='Ignoring torn final event'):
        restored = RunManager(folder)
    try:
        run = restored.runs[path.name]
        assert run.state == 'FAILED'
        journal = [json.loads(line) for line in (path/'events.jsonl').read_text().splitlines()]
        assert journal == run.events
        assert [event['id'] for event in journal] == [1, 2]
        assert journal[-1]['terminal']
    finally:
        restored.close()


def test_corrupt_worker_result_is_terminal_and_allows_next_run(tmp_path, monkeypatch):
    manager = RunManager(tmp_path/'live')
    run = completed_run(manager)
    run.state = 'RUNNING'
    run.process = SimpleNamespace(stdout=io.BytesIO(), stderr=io.BytesIO(), poll=lambda: 0, returncode=0)
    (run.folder/'result.json').write_text('{')
    try:
        manager._collect(run)
        assert run.state == 'FAILED'
        assert run.events[-1]['terminal']
        assert read(run.folder/'metadata.json')['state'] == 'FAILED'
        monkeypatch.setattr('live_api.subprocess.Popen', lambda *args, **kwargs: (_ for _ in ()).throw(OSError('test launch')))
        assert manager.start('A', 1).state == 'FAILED'
    finally:
        manager.close()


def test_nonobject_worker_message_does_not_kill_pipe_reader(tmp_path):
    manager = RunManager(tmp_path/'live')
    run = completed_run(manager)
    try:
        manager._read(run, io.BytesIO(b'[]\n{"type":"RUN","message":"ok"}\n'), 'stdout.log', True)
        assert [event['type'] for event in run.events] == ['ERROR', 'RUN']
    finally:
        manager.close()
