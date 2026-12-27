"""Editor page and report route (P16-T07): page structure, no verdict logic in the page, /report access rules."""
import http.client
import json
import re
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from fms.editor import page as editor_page
from fms.editor import server as editor_server
from fms.editor import strings

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'
VERDICT_CODES = ('PROVEN_BETTER', 'BEST_KNOWN_BETTER', 'BEST_KNOWN_EQUAL', 'BEST_KNOWN_WORSE',
                 'PROVEN_NOT_BETTER', 'NOT_COMPARABLE')


class Running:
    def __init__(self, out):
        self.editor = editor_server.Editor(CELL, editor_server.check_out_dir(out))
        self.httpd = ThreadingHTTPServer((editor_server.HOST, 0), lambda *a: None)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.httpd.RequestHandlerClass = editor_server.make_handler(self.editor, self.port, lambda: None)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def request(self, method, path, token=True):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        headers = {'Host': '127.0.0.1:%d' % self.port}
        if token:
            headers['X-FMS-Token'] = self.editor.token
        conn.request(method, path, headers=headers)
        resp = conn.getresponse()
        payload = resp.read()
        ctype = resp.getheader('Content-Type') or ''
        conn.close()
        return resp.status, ctype, payload

    def close(self):
        self.editor.cancel_all()
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def srv(tmp_path):
    running = Running(tmp_path / 'out')
    yield running
    running.close()


def has_element(page, tag, ident):
    return re.search(r'<%s\b[^>]*\bid="%s"' % (tag, re.escape(ident)), page) is not None


def test_page_structure_and_api_paths():
    page = editor_page.render_page()
    assert has_element(page, 'svg', 'plan') and has_element(page, 'button', 'compare')
    assert has_element(page, 'div', 'move-status') and has_element(page, 'section', 'ab-panel')
    assert has_element(page, 'button', 'reset') and has_element(page, 'button', 'cancel')
    assert has_element(page, 'input', 'budget')
    assert '<title>%s</title>' % strings.EDITOR_TITLE in page
    for path in ('/api/instance', '/api/move', '/api/reset', '/api/compare', '/api/jobs/', '/report', '/cancel'):
        assert path in page
    for key in editor_page.TEXT_KEYS:
        assert json.dumps(getattr(strings, key)) in page or getattr(strings, key) in page


def test_page_has_no_external_url_and_no_verdict_logic():
    page = editor_page.render_page()
    assert '://' not in page and 'xmlns' not in page
    links = re.findall(r'\b(?:src|href)="([^"]*)"', page)
    assert links and all(link.startswith('/api/jobs/') for link in links)  # only the report iframe
    for code in VERDICT_CODES:
        assert code not in page
    for sentence in strings.VERDICT_SENTENCES.values():
        assert sentence not in page
    for name in ('ub_a', 'ub_b', 'lb_a', 'lb_b'):
        assert not re.search(r'\b%s\b' % name, page)


def test_page_served_with_header_or_query_token(srv):
    status, ctype, page = srv.request('GET', '/')
    assert status == 200 and ctype.startswith('text/html')
    assert page.decode() == editor_page.render_page()
    assert srv.request('GET', '/?token=%s' % srv.editor.token, token=False)[2] == page
    assert srv.request('GET', '/', token=False)[0] == 403


@pytest.mark.parametrize('path', ['/api/jobs/%s/report' % ('0' * 32), '/api/jobs/../report', '/api/jobs/%2e%2e/report',
                                  '/api/jobs/zz/report', '/api/jobs/..%2f..%2fetc/report', '/api/jobs//report'])
def test_report_of_unknown_or_malformed_job_is_404(srv, path):
    assert srv.request('GET', path)[0] == 404


def _fake_job(srv, state, report=None):
    job_id = 'ab' * 16
    job = editor_server.Job(job_id, ['fms', 'compare'], None)
    job.state = state
    job.report_path = srv.editor.out / 'fake' / 'comparison.html'
    if report is not None:
        job.report_path.parent.mkdir(parents=True)
        job.report_path.write_bytes(report)
    srv.editor.jobs[job_id] = job
    return job_id


def test_report_of_done_job_is_the_file_bytes(srv):
    body = '<!DOCTYPE html><p data-verdict="X">caf\u00e9</p>'.encode('utf-8')
    job_id = _fake_job(srv, editor_server.DONE, body)
    status, ctype, payload = srv.request('GET', '/api/jobs/%s/report' % job_id)
    assert status == 200 and ctype.startswith('text/html') and payload == body
    assert srv.request('GET', '/api/jobs/%s/report' % job_id, token=False)[0] == 403
    status, _, payload = srv.request('GET', '/api/jobs/%s/report?token=%s' % (job_id, srv.editor.token), token=False)
    assert status == 200 and payload == body
    assert srv.request('POST', '/api/jobs/%s/report' % job_id)[0] == 404
    assert srv.request('GET', '/api/jobs/%s/cancel' % job_id)[0] == 404


def test_report_of_done_job_without_file_is_404(srv):
    job_id = _fake_job(srv, editor_server.DONE)
    assert srv.request('GET', '/api/jobs/%s/report' % job_id)[0] == 404


@pytest.mark.parametrize('state', [editor_server.RUNNING, editor_server.FAILED, editor_server.CANCELLED])
def test_report_of_job_not_done_is_409(srv, state):
    job_id = _fake_job(srv, state, b'<p>stale</p>')
    status, _, payload = srv.request('GET', '/api/jobs/%s/report' % job_id)
    del srv.editor.jobs[job_id]  # the fake job has no process to cancel at teardown
    assert status == 409 and b'stale' not in payload


def test_compare_job_runs_with_html(srv):
    assert srv.request('POST', '/api/compare')[0] == 400  # no body: nothing started
    conn = http.client.HTTPConnection('127.0.0.1', srv.port, timeout=60)
    body = json.dumps({'budget_seconds': 120}).encode()
    conn.request('POST', '/api/compare', body=body, headers={'Host': '127.0.0.1:%d' % srv.port,
                                                             'X-FMS-Token': srv.editor.token})
    resp = conn.getresponse()
    job_id = json.loads(resp.read())['job_id']
    conn.close()
    assert resp.status == 202
    argv = srv.editor.jobs[job_id].argv
    assert argv[-1] == '--html' and argv[argv.index('--out') + 1].endswith('compare')
    command = json.loads((srv.editor.out / 'jobs' / job_id / 'command.json').read_text())
    assert command['argv'] == argv
    assert srv.request('GET', '/api/jobs/%s/report' % job_id)[0] in (404, 409)
    srv.editor.cancel_all()
    assert srv.request('GET', '/api/jobs/%s/report' % job_id)[0] == 409
