"""Exercise HTTP/SSE, artifact isolation and actual subprocess cancellation."""
import json
import os
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

import pytest
from live_api import PRESETS, Run, RunManager, make_handler, TERMINAL


@pytest.fixture
def service(tmp_path):
    manager = RunManager(tmp_path/'live')
    server = ThreadingHTTPServer(('127.0.0.1',0), make_handler(manager,tmp_path))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    yield manager, base
    manager.close()
    server.shutdown()
    server.server_close()
    thread.join()


def request(base, path, body=None, headers=None):
    payload = None if body is None else json.dumps(body).encode()
    req = Request(base+path, data=payload, headers=dict({'Content-Type':'application/json'},**(headers or {})))
    with urlopen(req,timeout=10) as response:
        return json.load(response)


@pytest.mark.parametrize('preset',['A','B'])
@pytest.mark.solver
def test_real_subprocess_events_and_replay(service,preset):
    manager, base = service
    run = request(base,'/api/runs',{'preset':preset,'time_limit':1})
    identity = run['id']
    events=[]
    with urlopen(base+f'/api/runs/{identity}/events',timeout=20) as stream:
        for raw in stream:
            if raw.startswith(b'data: '):
                events.append(json.loads(raw[6:]))
    assert events[-1]['terminal']
    assert {'RUN','MODEL','SOLVER','VALIDATION','RESULT'} <= {e['type'] for e in events}
    assert all(e['elapsed'] >= 0 for e in events)
    metadata=request(base,f'/api/runs/{identity}')
    assert metadata['state'] in {'COMPLETED','NO_SOLUTION'}
    assert metadata['instance'] == ('S6_202' if preset=='A' else 'S6_101')
    assert metadata['workers'] == (4 if preset=='A' else 1)
    result=request(base,f'/api/runs/{identity}/result')
    assert result['result']['start_at_first_period'] is True
    assert result['result']['model_version']=='synchronized-groups-3.1.0-start-p1'
    assert (result['timetable'] is not None) == (result['result']['validation_status']=='VALID')
    assert {'stdout.log','stderr.log','events.jsonl','result.json'} <= set(metadata['artifacts'])
    with urlopen(base+f'/api/runs/{identity}/artifacts/events.jsonl') as response:
        retained=[json.loads(line) for line in response.read().splitlines()]
    assert retained==events
    resumed=[]
    req=Request(base+f'/api/runs/{identity}/events', headers={'Last-Event-ID':str(events[-2]['id'])})
    with urlopen(req,timeout=10) as stream:
        for raw in stream:
            if raw.startswith(b'data: '):resumed.append(json.loads(raw[6:]))
    assert resumed==events[-1:]


@pytest.mark.solver
def test_duplicate_rejected_and_process_group_cancelled(service):
    manager,base=service
    first=request(base,'/api/runs',{'preset':'A','time_limit':600})
    run=manager.runs[first['id']]
    assert os.getpgid(run.process.pid)==run.process.pid
    with pytest.raises(HTTPError) as error:
        request(base,'/api/runs',{'preset':'B','time_limit':60})
    assert error.value.code==409
    request(base,f'/api/runs/{run.id}/cancel',{})
    deadline=time.monotonic()+5
    while run.state not in TERMINAL and time.monotonic()<deadline:time.sleep(.05)
    assert run.state=='CANCELLED'
    assert run.process.poll() is not None
    assert (run.folder/'metadata.json').is_file()
    with pytest.raises(HTTPError) as error:
        request(base,f'/api/runs/{run.id}/result')
    assert error.value.code==404


@pytest.mark.solver
def test_disconnect_lease_and_restart_history(service):
    manager,base=service
    record=request(base,'/api/runs',{'preset':'B','time_limit':600})
    run=manager.runs[record['id']]
    run.last_client=time.monotonic()-13
    deadline=time.monotonic()+5
    while run.state not in TERMINAL and time.monotonic()<deadline:time.sleep(.05)
    assert run.state=='CANCELLED'
    restored=RunManager(manager.folder)
    try:
        assert restored.runs[run.id].state=='CANCELLED'
        assert restored.runs[run.id].events[-1]['terminal']
    finally:restored.close()


def test_invalid_requests_and_origin_are_rejected(service):
    _,base=service
    for body in ({'preset':'C'},{'preset':'A','time_limit':601},{'preset':'A','time_limit':True}):
        with pytest.raises(HTTPError) as error:request(base,'/api/runs',body)
        assert error.value.code==400
    with pytest.raises(HTTPError) as error:
        request(base,'/api/runs',{'preset':'A'},headers={'Origin':'https://example.invalid'})
    assert error.value.code==403
    with pytest.raises(HTTPError) as error:request(base,'/api/runs/nope/artifacts/../result.json')
    assert error.value.code==404


def test_failed_process_launch_is_terminal_and_retains_error(service,monkeypatch):
    _,base=service
    def fail(*args,**kwargs):
        raise OSError('Cannot launch solver')
    monkeypatch.setattr('live_api.subprocess.Popen',fail)
    run=request(base,'/api/runs',{'preset':'A','time_limit':60})
    assert run['state']=='FAILED'
    events=[]
    with urlopen(base+f'/api/runs/{run["id"]}/events',timeout=5) as stream:
        for raw in stream:
            if raw.startswith(b'data: '):events.append(json.loads(raw[6:]))
    assert events[-1]['terminal'] and events[-1]['type']=='ERROR'
    assert 'Cannot launch solver' in events[-1]['message']


@pytest.mark.parametrize('status,state', [('VALID','COMPLETED'), ('NO_SOLUTION','NO_SOLUTION')])
def test_result_is_published_only_when_final_metadata_is_available(service,status,state):
    manager, base = service
    folder = manager.folder/'delayed-exit'
    folder.mkdir()
    run = Run(folder.name, dict(PRESETS['A'], preset='A', time_limit=60), folder)
    manager.runs[run.id] = run
    worker = '''import json,sys
from pathlib import Path
folder=Path(sys.argv[1]); status=sys.argv[2]
result={'validation_status':status}
(folder/'result.json').write_text(json.dumps(result))
(folder/'ui-result.json').write_text(json.dumps({'result':result,'timetable':None}))
print(json.dumps({'type':'RESULT','message':status,'stage':'result','elapsed':0}),flush=True)
print(json.dumps({'type':'RUN','message':'Waiting for process exit','elapsed':0}),flush=True)
sys.stdin.readline()
sys.exit(0 if status=='VALID' else 2)
'''
    run.process = subprocess.Popen(
        [sys.executable, '-u', '-c', worker, str(folder), status],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
    )
    collector = threading.Thread(target=manager._collect, args=(run,))
    collector.start()
    try:
        with run.condition:
            ready = run.condition.wait_for(
                lambda: any(e.get('message') == 'Waiting for process exit' for e in run.events),
                timeout=5,
            )
            assert ready
            assert all(e['type'] != 'RESULT' for e in run.events)
        assert request(base, f'/api/runs/{run.id}')['state'] == 'RUNNING'
        with pytest.raises(HTTPError) as error:
            request(base, f'/api/runs/{run.id}/result')
        assert error.value.code == 409
        run.process.stdin.write(b'exit\n')
        run.process.stdin.flush()
        collector.join(timeout=5)
        assert not collector.is_alive()
        assert request(base, f'/api/runs/{run.id}')['state'] == state
        assert request(base, f'/api/runs/{run.id}/result')['result']['validation_status'] == status
        assert [e['type'] for e in run.events][-2:] == ['RESULT','RUN']
        assert run.events[-1]['terminal']
    finally:
        manager.cancel(run)
        run.process.stdin.close()
        collector.join(timeout=5)


def test_interrupted_history_recovers_with_terminal_event(tmp_path):
    from live_api import Run, PRESETS
    folder=tmp_path/'live'
    path=folder/'interrupted'
    path.mkdir(parents=True)
    run=Run('interrupted',dict(PRESETS['A'],preset='A',time_limit=60),path)
    run.persist()
    manager=RunManager(folder)
    try:
        restored=manager.runs['interrupted']
        assert restored.state=='FAILED'
        assert restored.events[-1]['terminal']
        assert json.loads((path/'metadata.json').read_text())['state']=='FAILED'
    finally:manager.close()
