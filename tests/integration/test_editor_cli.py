"""fms editor as a process (P16-T06): startup line, loopback only, --out checks, a real comparison, clean exit."""
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.layout.move import move_machine

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'


def processes_mentioning(text):
    found = []
    for proc in Path('/proc').iterdir():
        if proc.name.isdigit() and int(proc.name) != os.getpid():
            try:
                if text in (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace'):
                    found.append(int(proc.name))
            except OSError:
                pass
    return found


def listening(pid):
    inodes = set()
    for fd in Path('/proc/%d/fd' % pid).iterdir():
        try:
            m = re.fullmatch(r'socket:\[(\d+)\]', os.readlink(fd))
        except OSError:
            continue
        if m:
            inodes.add(m.group(1))
    found = []
    for table in ('tcp', 'tcp6'):
        path = Path('/proc/net') / table
        if path.exists():
            for line in path.read_text().splitlines()[1:]:
                parts = line.split()
                if parts[3] == '0A' and parts[9] in inodes:
                    found.append((table, parts[1]))
    return found


class Editor:
    def __init__(self, out, cwd):
        self.proc = subprocess.Popen([sys.executable, '-m', 'fms.cli', 'editor', str(CELL), '--out', str(out)],
                                     cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        info = json.loads(self.proc.stdout.readline())
        self.port, self.token = info['port'], info['token']
        assert info['url'] == 'http://127.0.0.1:%d/?token=%s' % (self.port, self.token)

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers={'X-FMS-Token': self.token})
        resp = conn.getresponse()
        payload = json.loads(resp.read())
        conn.close()
        return resp.status, payload

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


def wait_job(editor, job_id, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        job = editor.call('GET', '/api/jobs/%s' % job_id)[1]
        if job['state'] != 'RUNNING':
            return job
        time.sleep(0.5)
    raise AssertionError('job still running')


def test_help_has_no_network_interface_option():
    run = subprocess.run([sys.executable, '-m', 'fms.cli', 'editor', '--help'], capture_output=True, text=True)
    assert run.returncode == 0
    assert '--out' in run.stdout and '--port' in run.stdout
    assert not any(opt in run.stdout for opt in ('--host', '--bind', '--address'))


def test_non_empty_out_rejected_without_serving(tmp_path):
    out = tmp_path / 'busy'
    out.mkdir()
    (out / 'x').write_text('x')
    run = subprocess.run([sys.executable, '-m', 'fms.cli', 'editor', str(CELL), '--out', str(out)],
                         capture_output=True, text=True, timeout=60)
    assert run.returncode != 0 and run.stdout == ''
    assert [p.name for p in out.iterdir()] == ['x']


def test_compare_after_move_then_shutdown(tmp_path):
    cwd, out = tmp_path / 'cwd', tmp_path / 'out'
    cwd.mkdir()
    editor = Editor(out, cwd)
    try:
        sockets = listening(editor.proc.pid)
        assert sockets == [('tcp', '0100007F:%04X' % editor.port)]
        assert editor.call('POST', '/api/move', {'kind': 'machine', 'id': 'M0', 'x': 3.5, 'y': 10.0})[1]['status'] \
            == 'ACCEPTED'
        status, started = editor.call('POST', '/api/compare', {'budget_seconds': 1})
        assert status == 202
        job = wait_job(editor, started['job_id'], 600)
        assert job['state'] == 'DONE' and job['exit_code'] == 0
        argv = job['argv']
        assert argv[argv.index('--a') + 1] == str(CELL)
        moved = move_machine(load_instance(CELL), 'M0', [3.5, 10.0])['instance']
        assert load_instance(Path(argv[argv.index('--b') + 1])).content_hash() == moved.content_hash()
        written = json.loads((Path(argv[argv.index('--out') + 1]) / 'comparison.json').read_text())
        assert job['comparison'] == written
        assert written['sides']['B']['instance_hash'] == moved.content_hash()
        running = editor.call('POST', '/api/compare', {'budget_seconds': 120})[1]['job_id']
        time.sleep(1.5)
        assert editor.call('POST', '/api/shutdown')[0] == 200
        assert editor.proc.wait(timeout=15) == 0
        time.sleep(0.5)
        assert not processes_mentioning(str(out / 'jobs' / running))
    finally:
        editor.kill()
    assert not any(cwd.iterdir())
    assert sorted(p.name for p in tmp_path.iterdir()) == ['cwd', 'out']


def test_sigint_exits_zero_and_cancels_the_job(tmp_path):
    out = tmp_path / 'out'
    editor = Editor(out, tmp_path)
    try:
        running = editor.call('POST', '/api/compare', {'budget_seconds': 120})[1]['job_id']
        time.sleep(1.5)
        assert processes_mentioning(str(out / 'jobs' / running))
        editor.proc.send_signal(signal.SIGINT)
        assert editor.proc.wait(timeout=15) == 0
        assert 'Traceback' not in editor.proc.stderr.read()
        time.sleep(0.5)
        assert not processes_mentioning(str(out / 'jobs' / running))
        with pytest.raises(OSError):
            http.client.HTTPConnection('127.0.0.1', editor.port, timeout=3).request('GET', '/')
    finally:
        editor.kill()
