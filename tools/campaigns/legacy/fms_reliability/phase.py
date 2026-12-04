"""Run one local experiment at a time under the phase's durable resource ledger."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time

from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import ENV, _locks, _read, _summary
from fms.orchestration.state import atomic_json


BASE = Path(__file__).resolve().parent
LEDGER = BASE / 'ledger.json'
CHILD_GATE = '''
import os
import sys

ready = int(sys.argv[1])
try:
    if os.read(ready, 1) != b"1":
        raise SystemExit(125)
finally:
    os.close(ready)
os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
'''


def now():
    return datetime.now(timezone.utc)


def remaining(ledger):
    return (datetime.fromisoformat(ledger['deadline_at']) - now()).total_seconds()


def process_identity(pid):
    try:
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    except (FileNotFoundError, ProcessLookupError):
        return None
    return None if fields[0] == 'Z' else fields[19]


def reconcile(data):
    for command in data['commands']:
        if command['status'] != 'running':
            continue
        if command.get('child_identity') and process_identity(command['child_pid']) == command['child_identity']:
            raise RuntimeError(f"experiment {command['id']} still has a live child process")
        command.update(status='interrupted', reconciled_at=now().isoformat(), exit_code=None)


@contextmanager
def run_window():
    directory = BASE / 'run_window'
    directory.mkdir(exist_ok=True)
    with (directory / 'supervisor.lock').open('a+') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def call(session, role):
    with _locks([LEDGER]):
        data = _read(LEDGER)
        if remaining(data) <= 0 or len(data['agent_calls']) >= data['max_agent_calls']:
            raise RuntimeError('phase wall or agent allowance exhausted')
        row = dict(call=len(data['agent_calls']) + 1, session=session, role=role, at=now().isoformat())
        data['agent_calls'].append(row)
        atomic_json(LEDGER, data)
    print(json.dumps(row))


def run(args):
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command or args.seconds <= 0 or Path(args.id).name != args.id:
        raise ValueError('require a fresh bare experiment ID, positive timeout and a command')
    cwd = Path(args.cwd).resolve()
    root = BASE.parent.parent
    if not cwd.is_relative_to(root):
        raise ValueError('experiments must run in the project workspace')
    log = BASE / 'logs' / (args.id + '.log')
    log.parent.mkdir(exist_ok=True)
    with run_window():
        with _locks([LEDGER]):
            data = _read(LEDGER)
            reconcile(data)
            cap = min(args.seconds, remaining(data))
            if cap <= 0:
                raise RuntimeError('phase wall allowance exhausted')
            if log.exists() or any(row['id'] == args.id for row in data['commands']):
                raise FileExistsError(f'experiment already recorded: {args.id}')
            before = _summary(data)
            row = dict(id=args.id, owner=args.owner, kind=args.kind, argv=command, cwd=str(cwd),
                       source_snapshot=snapshot(cwd), started_at=now().isoformat(), requested_seconds=args.seconds,
                       effective_timeout_seconds=cap, log=str(log.relative_to(BASE)), status='running',
                       child_pid=None, child_identity=None)
            data['commands'].append(row)
            atomic_json(LEDGER, data)
        env = dict(os.environ, PYTHONPATH=str(cwd / 'src'), PYTHONDONTWRITEBYTECODE='1')
        env[ENV] = json.dumps([str(LEDGER)])
        started = time.monotonic()
        code, status = 127, 'launch_failed'
        with log.open('x') as output:
            try:
                read, write = os.pipe()
                try:
                    child = subprocess.Popen(
                        [sys.executable, '-c', CHILD_GATE, str(read), *command],
                        cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT,
                        start_new_session=True, pass_fds=(read,),
                    )
                    with _locks([LEDGER]):
                        data = _read(LEDGER)
                        recorded = next(item for item in data['commands'] if item['id'] == args.id)
                        recorded.update(child_pid=child.pid, child_identity=process_identity(child.pid))
                        atomic_json(LEDGER, data)
                    os.write(write, b'1')
                finally:
                    os.close(read)
                    os.close(write)
                try:
                    code = child.wait(timeout=cap)
                    status = 'finished'
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                    code, status = 124, 'timed_out'
                finally:
                    if child.poll() is None:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
            except OSError as exc:
                print(type(exc).__name__, str(exc), file=output)
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        with _locks([LEDGER]):
            data = _read(LEDGER)
            after = _summary(data)
            row = next(item for item in data['commands'] if item['id'] == args.id)
            row.update(status=status, exit_code=code, finished_at=now().isoformat(), wall_seconds=time.monotonic()-started,
                       child_user_cpu_seconds=usage.ru_utime, child_system_cpu_seconds=usage.ru_stime,
                       child_max_rss_kib=usage.ru_maxrss, log_sha256=sha256(log.read_bytes()).hexdigest(),
                       snapshot_after=snapshot(cwd), solver_before=before, solver_after=after)
            atomic_json(LEDGER, data)
        atomic_json(BASE / 'receipts' / (args.id + '.json'), row)
        print(json.dumps({field: row[field] for field in ('id', 'status', 'exit_code', 'wall_seconds',
                                                        'child_max_rss_kib', 'solver_before', 'solver_after')}), flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    record = actions.add_parser('call')
    record.add_argument('session')
    record.add_argument('role')
    experiment = actions.add_parser('run')
    experiment.add_argument('--id', required=True)
    experiment.add_argument('--owner', default='/root')
    experiment.add_argument('--kind', required=True)
    experiment.add_argument('--cwd', default=str(BASE / 'baseline'))
    experiment.add_argument('--seconds', type=float, required=True)
    experiment.add_argument('command', nargs=argparse.REMAINDER)
    actions.add_parser('status')
    args = parser.parse_args()
    if args.action == 'run':
        return run(args)
    if args.action == 'call':
        call(args.session, args.role)
    else:
        with _locks([LEDGER]):
            data = _read(LEDGER)
            print(json.dumps(dict(phase=data['phase'], started_at=data['started_at'], deadline_at=data['deadline_at'],
                                  agent_calls=len(data['agent_calls']), max_agent_calls=data['max_agent_calls'],
                                  seconds_remaining=remaining(data), solver=_summary(data), status=data['status'],
                                  last_commands=data['commands'][-3:]), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
