"""Local editor server (P16-T06, P16-T07 page and report route; D-09, AGENTS.md section 1 single exception).

Standard library only. Listens on 127.0.0.1 alone, requires a random session token and a loopback Host
header on every request, writes only under its --out directory, validates moves with fms.layout.move and
runs comparisons as ``fms compare`` subprocesses, one at a time and cancellable. The verdict is never
computed here: it is the comparison.json written by ``fms compare``.
"""
import json
import math
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fms.editor import strings
from fms.editor.page import render_page
from fms.layout.compare import parse_policy
from fms.layout.move import move_arm, move_machine

HOST = '127.0.0.1'
MAX_BODY = 1 << 20
CANCEL_GRACE_SECONDS = 3
JOB_PATH = re.compile(r'/api/jobs/([0-9a-f]{32})(/cancel|/report)?')
RUNNING, DONE, FAILED, CANCELLED = 'RUNNING', 'DONE', 'FAILED', 'CANCELLED'


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def check_out_dir(out):
    """--out must be a new or empty directory; return its absolute path (never resolved through links)."""
    out = Path(os.path.abspath(out))
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(strings.EDITOR_OUT_NOT_EMPTY % out)
    return out


def _number(value):
    return type(value) in (int, float)


class Job:
    def __init__(self, job_id, argv, proc):
        self.job_id, self.argv, self.proc = job_id, argv, proc
        self.state, self.exit_code, self.cancelled = RUNNING, None, False
        self.comparison_path = None
        self.report_path = None


class Editor:
    """State of one editor session: original and current layout, jobs and the output directory."""

    def __init__(self, instance_path, out):
        from fms.domain.schemas import load_instance
        self.instance_path = Path(os.path.abspath(instance_path))
        self.original = load_instance(self.instance_path)
        self.current = self.original
        self.out = out
        self.token = secrets.token_urlsafe(32)
        self.jobs = {}
        self.lock = threading.Lock()

    # layout -------------------------------------------------------------------------------------------
    def instance_document(self):
        with self.lock:
            current = self.current
        return dict(instance=current.model_dump(mode='json'), instance_hash=current.content_hash())

    def move(self, body):
        if type(body) is not dict or body.get('kind') not in ('machine', 'arm') or type(body.get('id')) is not str \
                or not _number(body.get('x')) or not _number(body.get('y')):
            raise RequestError(400, strings.EDITOR_BAD_MOVE)
        mover = move_machine if body['kind'] == 'machine' else move_arm
        with self.lock:
            moved = mover(self.current, body['id'], [body['x'], body['y']])
            if moved['status'] == 'ACCEPTED':
                self.current = moved['instance']
        return dict(status=moved['status'], reasons=moved['reasons'])

    def reset(self):
        with self.lock:
            self.current = self.original
        return self.instance_document()

    # jobs ---------------------------------------------------------------------------------------------
    @staticmethod
    def _policies(body):
        """(policy_a, policy_b) from the optional body keys; RequestError 400 on anything parse_policy rejects."""
        values = []
        for key in ('policy_a', 'policy_b'):
            value = body.get(key)
            if value is not None:
                try:
                    parse_policy(value, key)
                except ValueError as exc:
                    raise RequestError(400, strings.EDITOR_BAD_POLICY % exc)
            values.append(value)
        if values[0] is not None and values[1] is None:
            raise RequestError(400, strings.EDITOR_BAD_POLICY % 'policy_a without policy_b')
        return values[0], values[1]

    def start_compare(self, body):
        budget = body.get('budget_seconds') if type(body) is dict else None
        if not _number(budget) or not math.isfinite(budget) or budget <= 0:
            raise RequestError(400, strings.EDITOR_BAD_BUDGET)
        policy_a, policy_b = self._policies(body)
        with self.lock:
            if any(job.state == RUNNING for job in self.jobs.values()):
                raise RequestError(409, strings.EDITOR_JOB_RUNNING)
            if policy_b is not None and self.current.content_hash() != self.original.content_hash():
                raise RequestError(409, strings.EDITOR_POLICY_NEEDS_ORIGINAL)
            job_id = secrets.token_hex(16)
            job_dir = self.out / 'jobs' / job_id
            job_dir.mkdir(parents=True)
            compare_out = job_dir / 'compare'
            argv = [sys.executable, '-m', 'fms.cli', 'compare', '--a', str(self.instance_path)]
            if policy_b is None:
                layout = job_dir / 'layout_b.json'
                layout.write_text(json.dumps(self.current.model_dump(mode='json'), indent=2))
                argv += ['--b', str(layout)]
            else:
                if policy_a is not None:
                    argv += ['--policy-a', policy_a]
                argv += ['--policy-b', policy_b]
            argv += ['--budget-seconds', repr(float(budget)), '--out', str(compare_out), '--html']
            (job_dir / 'command.json').write_text(json.dumps(dict(argv=argv), indent=2))
            log = open(job_dir / 'compare.log', 'wb')
            try:
                proc = subprocess.Popen(argv, cwd=str(job_dir), stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=subprocess.STDOUT, start_new_session=True)
            finally:
                log.close()
            job = Job(job_id, argv, proc)
            job.comparison_path = compare_out / 'comparison.json'
            job.report_path = compare_out / 'comparison.html'
            self.jobs[job_id] = job
        threading.Thread(target=self._watch, args=(job,), daemon=True).start()
        return dict(job_id=job_id)

    def _watch(self, job):
        code = job.proc.wait()
        with self.lock:
            job.exit_code = code
            if job.cancelled:
                job.state = CANCELLED
            else:
                job.state = DONE if code in (0, 3) else FAILED

    def job_document(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise RequestError(404, strings.EDITOR_NOT_FOUND)
            state, code, argv = job.state, job.exit_code, list(job.argv)
        comparison = None
        if state == DONE and job.comparison_path.is_file():
            comparison = json.loads(job.comparison_path.read_text())
        return dict(job_id=job_id, state=state, exit_code=code, argv=argv, comparison=comparison)

    def report(self, job_id):
        """Bytes of the comparison.html written by ``fms compare --html`` for a DONE job (path from the job only)."""
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise RequestError(404, strings.EDITOR_NOT_FOUND)
            state = job.state
        if state != DONE:
            raise RequestError(409, strings.EDITOR_JOB_NOT_DONE)
        if not job.report_path.is_file():
            raise RequestError(404, strings.EDITOR_NOT_FOUND)
        return job.report_path.read_bytes()

    def cancel(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise RequestError(404, strings.EDITOR_NOT_FOUND)
        self._terminate(job)
        return self.job_document(job_id)

    def _terminate(self, job):
        """End the job with its whole process group (fms compare runs fms solve as a child)."""
        with self.lock:
            if job.state != RUNNING:
                return
            job.cancelled = True
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(job.proc.pid, sig)
            except ProcessLookupError:
                pass
            try:
                job.proc.wait(timeout=CANCEL_GRACE_SECONDS)
                if sig == signal.SIGTERM:
                    try:  # children that outlive the leader still belong to the group
                        os.killpg(job.proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                break
            except subprocess.TimeoutExpired:
                continue
        job.proc.wait()
        with self.lock:
            job.exit_code = job.proc.returncode
            job.state = CANCELLED

    def cancel_all(self):
        with self.lock:
            jobs = list(self.jobs.values())
        for job in jobs:
            self._terminate(job)


PAGE = render_page()


def make_handler(editor, port, stop):
    hosts = {'%s:%d' % (HOST, port), 'localhost:%d' % port}

    class Handler(BaseHTTPRequestHandler):
        server_version = 'fms-editor'
        sys_version = ''

        def log_message(self, format, *args):  # no request log on stderr
            pass

        def _send(self, status, payload, ctype='application/json'):
            if isinstance(payload, bytes):
                data = payload
            else:
                data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header('Content-Type', ctype + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self, query):
            if self.headers.get('Host') not in hosts:
                return False
            supplied = self.headers.get('X-FMS-Token')
            if supplied is None:
                values = parse_qs(query).get('token', [])
                supplied = values[0] if len(values) == 1 else None
            return supplied is not None and secrets.compare_digest(supplied.encode(), editor.token.encode())

        def _body(self):
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                raise RequestError(400, strings.EDITOR_BAD_JSON)
            if length < 0 or length > MAX_BODY:
                raise RequestError(400, strings.EDITOR_BAD_JSON)
            raw = self.rfile.read(length) if length else b''
            try:
                return json.loads(raw.decode('utf-8'))
            except (UnicodeDecodeError, ValueError):
                raise RequestError(400, strings.EDITOR_BAD_JSON)

        def _handle(self, method):
            parts = urlsplit(self.path)
            if not self._authorized(parts.query):
                self.close_connection = True
                return self._send(403, dict(error=strings.EDITOR_FORBIDDEN))
            path = parts.path
            try:
                if method == 'GET' and path == '/':
                    return self._send(200, PAGE, 'text/html')
                if method == 'GET' and path == '/api/instance':
                    return self._send(200, editor.instance_document())
                if method == 'POST' and path == '/api/move':
                    return self._send(200, editor.move(self._body()))
                if method == 'POST' and path == '/api/reset':
                    return self._send(200, editor.reset())
                if method == 'POST' and path == '/api/compare':
                    return self._send(202, editor.start_compare(self._body()))
                if method == 'POST' and path == '/api/shutdown':
                    self._send(200, dict(status='SHUTTING_DOWN'))
                    stop()
                    return None
                match = JOB_PATH.fullmatch(path)
                if match and method == 'GET' and not match.group(2):
                    return self._send(200, editor.job_document(match.group(1)))
                if match and method == 'GET' and match.group(2) == '/report':
                    return self._send(200, editor.report(match.group(1)), 'text/html')
                if match and method == 'POST' and match.group(2) == '/cancel':
                    return self._send(200, editor.cancel(match.group(1)))
                raise RequestError(404, strings.EDITOR_NOT_FOUND)
            except RequestError as exc:
                return self._send(exc.status, dict(error=str(exc)))

        def do_GET(self):
            self._handle('GET')

        def do_POST(self):
            self._handle('POST')

    return Handler


def serve(instance_path, out, port=0, stdout=None):
    """Run the editor until POST /api/shutdown or SIGINT; return the exit code (0)."""
    stdout = stdout or sys.stdout
    out = check_out_dir(out)
    editor = Editor(instance_path, out)
    httpd = ThreadingHTTPServer((HOST, port), lambda *a: None)  # handler set once the port is known
    httpd.daemon_threads = True
    bound = httpd.server_address[1]

    def stop():
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    httpd.RequestHandlerClass = make_handler(editor, bound, stop)
    out.mkdir(parents=True, exist_ok=True)
    stdout.write(json.dumps(dict(url='http://%s:%d/?token=%s' % (HOST, bound, editor.token), port=bound,
                                 token=editor.token)) + '\n')
    stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        editor.cancel_all()
        httpd.server_close()
    return 0
