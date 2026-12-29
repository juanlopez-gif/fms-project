"""Editor policy comparison (P17-T07b): request validation, argv, 409 on an edited layout, selectors, title."""
import http.client
import json
import re
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from fms.editor import page as editor_page
from fms.editor import report as editor_report
from fms.editor import server as editor_server
from fms.editor import strings

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/perturbations/portable_cell_d05.json'
PB = 'blocking_buffer_first:earliest_completion'


class Running:
    def __init__(self, out):
        self.editor = editor_server.Editor(CELL, editor_server.check_out_dir(out))
        self.httpd = ThreadingHTTPServer((editor_server.HOST, 0), lambda *a: None)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.httpd.RequestHandlerClass = editor_server.make_handler(self.editor, self.port, lambda: None)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        data = json.dumps(body).encode() if body is not None else None
        headers = {'X-FMS-Token': self.editor.token}
        if data is not None:
            headers['Content-Length'] = str(len(data))
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return resp.status, raw

    def post(self, path, body=None):
        status, raw = self.request('POST', path, body)
        return status, json.loads(raw)

    def close(self):
        self.editor.cancel_all()
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def srv(tmp_path):
    running = Running(tmp_path / 'out')
    yield running
    running.close()


def _jobs(srv):
    jobs = srv.editor.out / 'jobs'
    return list(jobs.iterdir()) if jobs.exists() else []


@pytest.mark.parametrize('extra', [
    dict(policy_b='foo'), dict(policy_b='oldest_request'), dict(policy_b='a:b:c'), dict(policy_b=''),
    dict(policy_b=3), dict(policy_b=['oldest_request:nearest_free']), dict(policy_b='nearest_free:oldest_request'),
    dict(policy_a='oldest_request:nearest_free'), dict(policy_a='oldest_request:nearest_free', policy_b=None),
    dict(policy_a='bad', policy_b=PB)])
def test_bad_policy_requests_are_400_without_job(srv, extra):
    status, body = srv.post('/api/compare', dict(budget_seconds=1, **extra))
    assert status == 400 and body['error']
    assert _jobs(srv) == []


def test_policy_job_argv_and_edited_layout_409(srv):
    status, body = srv.post('/api/compare', dict(budget_seconds=1, policy_a='oldest_request:nearest_free', policy_b=PB))
    assert status == 202
    job = srv.editor.jobs[body['job_id']]
    argv = job.argv
    assert argv[3:6] == ['compare', '--a', str(CELL)]
    assert argv[argv.index('--policy-a') + 1] == 'oldest_request:nearest_free'
    assert argv[argv.index('--policy-b') + 1] == PB
    assert '--b' not in argv and argv[-1] == '--html'
    assert not (srv.editor.out / 'jobs' / body['job_id'] / 'layout_b.json').exists()
    deadline = time.time() + 60
    while job.state == editor_server.RUNNING and time.time() < deadline:
        time.sleep(0.2)
    assert job.state == editor_server.DONE and job.exit_code == 0
    count = len(_jobs(srv))
    machine = srv.editor.original.machines[0]
    status, moved = srv.post('/api/move', dict(kind='machine', id=machine.id, x=machine.position[0] + 0.1,
                                               y=machine.position[1]))
    assert status == 200 and moved['status'] == 'ACCEPTED'
    assert srv.editor.current.content_hash() != srv.editor.original.content_hash()
    status, body = srv.post('/api/compare', dict(budget_seconds=1, policy_b=PB))
    assert status == 409 and body['error'] == strings.EDITOR_POLICY_NEEDS_ORIGINAL
    assert len(_jobs(srv)) == count
    srv.post('/api/reset')
    status, _ = srv.post('/api/compare', dict(budget_seconds=1, policy_b=None))
    assert status == 202


def test_page_selectors():
    page = editor_page.render_page()
    assert '://' not in page
    for ident in ('policy-a', 'policy-b'):
        m = re.search(r'<select\b[^>]*\bid="%s"[^>]*>(.*?)</select>' % ident, page, re.S)
        values = re.findall(r'<option\b[^>]*\bvalue="([^"]*)"', m.group(1))
        assert len(values) == 5 and values[0] == '' and all(v.count(':') == 1 for v in values[1:])
    assert 'policy_a: policyA, policy_b: policyB' in page


def _document(source):
    side = dict(source=source, validated=False, reasons=[], bounds=[],
                policy=dict(pick=dict(name='p', version=1), vehicle=dict(name='v', version=1)))
    return dict(sides=dict(A=dict(side, source='plan'), B=side),
                verdict=dict(verdict='NOT_COMPARABLE', sentence='s', missing=[], why_not_proven=[]))


def test_report_title_for_policy_and_layouts():
    policy = editor_report.render_report(_document('policy'), None)
    layouts = editor_report.render_report(_document('plan'), None)
    assert '<title>%s</title><style>' % strings.REPORT_POLICY_TITLE in policy
    assert '<h1>%s</h1>' % strings.REPORT_POLICY_TITLE in policy
    assert '<title>%s</title><style>' % strings.REPORT_TITLE in layouts
    assert strings.REPORT_POLICY_TITLE not in layouts
