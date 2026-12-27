"""Local editor server in process (P16-T06): access control, paths, moves, reset, one job at a time, cancel."""
import http.client
import json
import os
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.editor import server as editor_server
from fms.layout.move import move_arm, move_machine

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


class Running:
    def __init__(self, out):
        self.editor = editor_server.Editor(CELL, editor_server.check_out_dir(out))
        self.httpd = ThreadingHTTPServer((editor_server.HOST, 0), lambda *a: None)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.httpd.RequestHandlerClass = editor_server.make_handler(self.editor, self.port, lambda: None)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def request(self, method, path, body=None, token=True, host=None, raw=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        conn.putheader('Host', host or '127.0.0.1:%d' % self.port)
        if token:
            conn.putheader('X-FMS-Token', self.editor.token if token is True else token)
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            conn.putheader('Content-Length', str(len(data)))
        conn.endheaders(data)
        resp = conn.getresponse()
        payload = resp.read()
        conn.close()
        return resp.status, (json.loads(payload) if payload and resp.getheader('Content-Type', '').startswith(
            'application/json') else payload)

    def close(self):
        self.editor.cancel_all()
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def srv(tmp_path):
    running = Running(tmp_path / 'out')
    yield running
    running.close()


def test_access_control(srv):
    assert srv.request('GET', '/api/instance', token=False)[0] == 403
    assert srv.request('GET', '/', token=False)[0] == 403
    assert srv.request('GET', '/api/instance', token='x' * len(srv.editor.token))[0] == 403
    assert srv.request('GET', '/api/instance', host='evil.example:%d' % srv.port)[0] == 403
    assert srv.request('GET', '/api/instance', host='127.0.0.1:%d' % (srv.port + 1))[0] == 403
    assert srv.request('POST', '/api/reset', host='attacker.test')[0] == 403
    assert srv.request('GET', '/api/instance', host='localhost:%d' % srv.port)[0] == 200
    assert srv.request('GET', '/api/instance?token=%s' % srv.editor.token, token=False)[0] == 200
    status, page = srv.request('GET', '/?token=%s' % srv.editor.token, token=False)
    assert status == 200 and b'://' not in page


def test_token_is_random_per_session(tmp_path):
    a = editor_server.Editor(CELL, tmp_path / 'a')
    b = editor_server.Editor(CELL, tmp_path / 'b')
    assert len(a.token) >= 32 and a.token != b.token


def test_out_must_be_new_or_empty(tmp_path):
    busy = tmp_path / 'busy'
    busy.mkdir()
    (busy / 'x').write_text('x')
    with pytest.raises(ValueError):
        editor_server.check_out_dir(busy)
    (tmp_path / 'file').write_text('x')
    with pytest.raises(ValueError):
        editor_server.check_out_dir(tmp_path / 'file')
    assert editor_server.check_out_dir(tmp_path / 'new') == tmp_path / 'new'


@pytest.mark.parametrize('path', ['/api/jobs/..%2f..%2fetc%2fpasswd', '/api/jobs/../../etc/passwd',
                                  '/../../etc/passwd', '/api/jobs/%2e%2e', '/api/jobs/' + '0' * 32,
                                  '/api/jobs/nonexistent', '/api/nothing'])
def test_unknown_and_traversal_paths_are_404(srv, path):
    status, payload = srv.request('GET', path)
    assert status == 404 and b'root:' not in json.dumps(payload).encode()
    assert srv.request('POST', path + '/cancel')[0] == 404


@pytest.mark.parametrize('raw', [b'not json', b'[]', b'{"kind": "machine", "id": "M0"}',
                                 b'{"kind": "x", "id": "M0", "x": 1, "y": 1}',
                                 b'{"kind": "machine", "id": 3, "x": 1, "y": 1}',
                                 b'{"kind": "machine", "id": "M0", "x": true, "y": 1}'])
def test_malformed_move_is_400(srv, raw):
    assert srv.request('POST', '/api/move', raw=raw)[0] == 400


def test_moves_equal_layout_move_and_reset(srv):
    original = load_instance(CELL)
    current = original
    for body in ({'kind': 'machine', 'id': 'M2', 'x': 11.0, 'y': 11.0},
                 {'kind': 'machine', 'id': 'NOPE', 'x': 1.0, 'y': 1.0},
                 {'kind': 'arm', 'id': 'R0', 'x': 0.0, 'y': 0.0},
                 {'kind': 'machine', 'id': 'M0', 'x': 3.5, 'y': 10.0}):
        expected = (move_machine if body['kind'] == 'machine' else move_arm)(current, body['id'], [body['x'], body['y']])
        status, got = srv.request('POST', '/api/move', body)
        assert status == 200 and got == dict(status=expected['status'], reasons=expected['reasons'])
        if expected['status'] == 'ACCEPTED':
            current = expected['instance']
        assert srv.request('GET', '/api/instance')[1]['instance_hash'] == current.content_hash()
    assert current is not original
    doc = srv.request('GET', '/api/instance')[1]
    assert doc['instance'] == current.model_dump(mode='json')
    assert srv.request('POST', '/api/reset')[0] == 200
    doc = srv.request('GET', '/api/instance')[1]
    assert doc['instance_hash'] == original.content_hash() and doc['instance'] == original.model_dump(mode='json')


@pytest.mark.parametrize('body', [{'budget_seconds': 0}, {'budget_seconds': -1}, {'budget_seconds': 'x'},
                                  {'budget_seconds': True}, {}, [1]])
def test_invalid_budget_is_400(srv, body):
    assert srv.request('POST', '/api/compare', body)[0] == 400
    assert not (srv.editor.out / 'jobs').exists()


def test_one_job_at_a_time_and_cancel_kills_the_tree(srv):
    status, started = srv.request('POST', '/api/compare', {'budget_seconds': 120})
    assert status == 202
    job_id = started['job_id']
    job_dir = srv.editor.out / 'jobs' / job_id
    assert json.loads((job_dir / 'command.json').read_text())['argv'] == srv.editor.jobs[job_id].argv
    status, job = srv.request('GET', '/api/jobs/%s' % job_id)
    assert status == 200 and job['state'] == 'RUNNING' and job['exit_code'] is None
    assert srv.request('POST', '/api/compare', {'budget_seconds': 1})[0] == 409
    time.sleep(1.5)
    group = srv.editor.jobs[job_id].proc.pid
    assert srv.request('POST', '/api/jobs/%s/cancel' % job_id)[0] == 200
    assert srv.request('GET', '/api/jobs/%s' % job_id)[1]['state'] == 'CANCELLED'
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            break
        time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.killpg(group, 0)
    # after the cancel a new job may start
    status, second = srv.request('POST', '/api/compare', {'budget_seconds': 120})
    assert status == 202
    srv.editor.cancel_all()
    assert srv.request('GET', '/api/jobs/%s' % second['job_id'])[1]['state'] == 'CANCELLED'
