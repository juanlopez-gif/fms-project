"""Smoke test of the editor page flow over HTTP (P16-T07): open, move, rejected move, compare, report, shutdown."""
import html
import http.client
import json
import subprocess
import sys
import time
from pathlib import Path

from fms.editor import strings

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


class Editor:
    def __init__(self, out, cwd):
        self.proc = subprocess.Popen([sys.executable, '-m', 'fms.cli', 'editor', str(CELL), '--out', str(out)],
                                     cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        info = json.loads(self.proc.stdout.readline())
        self.port, self.token = info['port'], info['token']

    def call(self, method, path, body=None, token=True):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        data = json.dumps(body).encode() if body is not None else None
        headers = {'X-FMS-Token': self.token} if token else {}
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        payload = resp.read()
        ctype = resp.getheader('Content-Type') or ''
        conn.close()
        if ctype.startswith('application/json'):
            payload = json.loads(payload)
        return resp.status, ctype, payload

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


def test_page_move_compare_report_shutdown(tmp_path):
    cwd, out = tmp_path / 'cwd', tmp_path / 'out'
    cwd.mkdir()
    editor = Editor(out, cwd)
    try:
        status, ctype, page = editor.call('GET', '/?token=%s' % editor.token, token=False)
        assert status == 200 and ctype.startswith('text/html')
        assert b'id="plan"' in page and b'id="compare"' in page and b'://' not in page
        assert strings.EDITOR_TITLE.encode() in page
        status, _, moved = editor.call('POST', '/api/move', {'kind': 'machine', 'id': 'M0', 'x': 3.5, 'y': 10.0})
        assert status == 200 and moved['status'] == 'ACCEPTED'
        before = editor.call('GET', '/api/instance')[2]['instance_hash']
        status, _, rejected = editor.call('POST', '/api/move', {'kind': 'machine', 'id': 'M2', 'x': 11.0, 'y': 11.0})
        assert status == 200 and rejected['status'] == 'REJECTED' and rejected['reasons']
        assert all(reason['code'] and reason['detail'] for reason in rejected['reasons'])
        assert editor.call('GET', '/api/instance')[2]['instance_hash'] == before
        status, _, started = editor.call('POST', '/api/compare', {'budget_seconds': 1})
        assert status == 202
        job_id = started['job_id']
        deadline = time.monotonic() + 600
        while True:
            job = editor.call('GET', '/api/jobs/%s' % job_id)[2]
            if job['state'] != 'RUNNING' or time.monotonic() > deadline:
                break
            time.sleep(0.5)
        assert job['state'] == 'DONE' and job['exit_code'] == 0 and '--html' in job['argv']
        compare_out = Path(job['argv'][job['argv'].index('--out') + 1])
        status, ctype, report = editor.call('GET', '/api/jobs/%s/report?token=%s' % (job_id, editor.token), token=False)
        assert status == 200 and ctype.startswith('text/html')
        assert report == (compare_out / 'comparison.html').read_bytes()
        verdict = json.loads((compare_out / 'comparison.json').read_text())['verdict']
        text = report.decode('utf-8')
        assert 'data-verdict="%s"' % verdict['verdict'] in text
        assert html.escape(verdict['sentence'], quote=True) in text
        assert editor.call('POST', '/api/shutdown')[0] == 200
        assert editor.proc.wait(timeout=15) == 0
    finally:
        editor.kill()
    assert not any(cwd.iterdir())
