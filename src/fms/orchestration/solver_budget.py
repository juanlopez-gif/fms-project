"""Persistent, conservative CP-SAT leases for trusted local FMS processes.

This is resource accounting, not a security sandbox for arbitrary shell code.
Nested supervisors inherit every enclosing ledger. A lease is written before
solver entry; an interrupted process never receives automatic unused credit.

Accounting is opt-in (P11-T13): a call is charged to a ledger only when the
inherited channel FMS_SOLVER_LEDGERS is set, or when FMS_SOLVER_LEDGER_AUTODETECT=1
restores detection of <root|cwd>/state. Otherwise no ledger is read or written.
Denials (exhausted ledger) are counted in-process so the CLI can exit with code 6.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime,timezone
import fcntl
import json
import math
import os
from pathlib import Path
import uuid
from fms.orchestration.state import atomic_json, read_state
from fms.orchestration import lease_index

ENV='FMS_SOLVER_LEDGERS'
AUTODETECT_ENV='FMS_SOLVER_LEDGER_AUTODETECT'
_DENIALS=[0]
_RECOVER_SOLVER_ERRORS = ContextVar('fms_recover_solver_errors', default=None)
_ORTOOLS_HASH_MAP_ERROR = 'absl::container_internal::raw_hash_map<>::at'


def _now():return datetime.now(timezone.utc).isoformat()


@contextmanager
def _locks(paths):
    streams=[]
    try:
        for path in sorted({Path(p).resolve() for p in paths}):
            path.parent.mkdir(parents=True,exist_ok=True)
            stream=path.with_suffix('.lock').open('a+')
            fcntl.flock(stream,fcntl.LOCK_EX);streams.append(stream)
        yield
    finally:
        for stream in reversed(streams):
            fcntl.flock(stream,fcntl.LOCK_UN);stream.close()


def _validated(data):
    if data.get('schema_version')!='1' or not isinstance(data.get('leases'),dict):
        raise ValueError('invalid solver budget ledger')
    for key in ['limit_seconds','legacy_charge_seconds','measured_seconds']:
        if isinstance(data.get(key),bool) or not isinstance(data.get(key),(int,float)) or not math.isfinite(data[key]) or data[key]<0:
            raise ValueError('invalid solver ledger quantity')
    measured=0.0
    for ident,entry in data['leases'].items():
        if not isinstance(ident,str) or not isinstance(entry,dict) or entry.get('status') not in {'running','settled'}:
            raise ValueError('invalid solver lease')
        for key in ['reserved_seconds','requested_seconds']:
            value=entry.get(key)
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
                raise ValueError('invalid solver lease quantity')
        if entry['reserved_seconds']>entry['requested_seconds']:
            raise ValueError('lease reservation exceeds request')
        if entry['status']=='settled':
            value=entry.get('measured_seconds')
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
                raise ValueError('invalid measured solver lease')
            measured+=value
    if not math.isclose(measured,data['measured_seconds'],rel_tol=1e-9,abs_tol=1e-9):
        raise ValueError('inconsistent measured solver total')
    return data


def _header(path):
    data = json.loads(Path(path).read_bytes())
    if lease_index.is_index(data):
        return data
    return _validated(data)


def _read(path):
    """Export a complete v1-compatible view, including all historical leases."""
    header = _header(path)
    return _validated(lease_index.export(path, header)) if lease_index.is_index(header) else header


def migrate_ledger(path):
    """Explicit migration preserves all metadata and archives the original bytes."""
    path = Path(path)
    with _locks([path]):
        header = _header(path)
        return header if lease_index.is_index(header) else lease_index.migrate(path, header)


def _usage(path, header):
    return lease_index.summary(path, header) if lease_index.is_index(header) else _summary(header)


def _summary(data):
    reserved=sum(x['reserved_seconds'] for x in data['leases'].values() if x['status']!='settled')
    return {'charged_seconds':data['legacy_charge_seconds']+data['measured_seconds']+reserved,
            'measured_seconds':data['measured_seconds'],'reserved_seconds':reserved,
            'legacy_charge_seconds':data['legacy_charge_seconds'],'denied_calls':data.get('denied_calls',0),
            'limit_seconds':data['limit_seconds']}


def initialize_ledger(root,state):
    path=Path(root).resolve()/'state/solver_budget.json'
    with _locks([path]):
        if path.exists():
            data = _header(path)
            # Combined external phase ledgers keep their own metadata/writers.
            # Migrate only this supervisor-owned path automatically.
            if not lease_index.is_index(data) and len(data['leases']) >= 256:
                data = lease_index.migrate(path, data)
            limit = state['budget']['max_solver_seconds']
            if _usage(path, data)['limit_seconds'] != limit:
                if lease_index.is_index(data):
                    lease_index.set_limit(path, data, limit, _now())
                else:
                    data['limit_seconds'] = limit
                    data.setdefault('limit_history', []).append({'at':_now(), 'limit_seconds':limit})
                    atomic_json(path, data)
        else:
            commands=list(state.get('commands',{}).values())
            # Old supervised harnesses ran solver calls serially. Charge ALL
            # recorded command wall time, including installation/non-solver work,
            # as a conservative migration bound, not as measured solver time.
            legacy=sum(max(0.0,c.get('runtime',0.0)) for c in commands)
            uncertain=[c['id'] for c in commands if c.get('status') in {'running','uncertain'}]
            if uncertain:legacy+=state['budget']['max_solver_seconds']
            legacy=max(legacy,state.get('resources',{}).get('solver_seconds',0.0))
            data={'schema_version':'1','limit_seconds':state['budget']['max_solver_seconds'],
                  'legacy_charge_seconds':legacy,'measured_seconds':0.0,'leases':{},'denied_calls':0,
                  'migration':{'at':_now(),'method':'all prior supervised command wall times; unknown in-flight work charged full allowance',
                               'command_ids':[c['id'] for c in commands],'uncertain_command_ids':uncertain,
                               'untracked_development_calls':'not measured historically; no claim of coverage outside supervisor receipts'}}
            atomic_json(path,data)
    return path


def summary(path):
    with _locks([path]):return _usage(path, _header(path))


def inherited_paths():
    raw=os.environ.get(ENV)
    if raw is None:return []
    paths=json.loads(raw)
    if not isinstance(paths,list) or not all(isinstance(p,str) and Path(p).is_absolute() for p in paths):
        raise ValueError('invalid inherited solver budget channel')
    return list(dict.fromkeys(paths))


def managed_paths(root=None):
    if os.environ.get(ENV) is not None:return inherited_paths()
    if os.environ.get(AUTODETECT_ENV)!='1':return []
    project=Path(root or Path.cwd()).resolve();checkpoint=project/'state/project_state.json'
    if any((checkpoint.parent/name).exists() for name in ('project_state.json','events.jsonl','checkpoint_witness.json')):
        state=read_state(checkpoint.parent)
        return [str(initialize_ledger(project,state))]
    return []


@contextmanager
def denial_tracker():
    """Yield a callable returning the budget denials seen in-process since entry."""
    start=_DENIALS[0]
    yield lambda:_DENIALS[0]-start


@dataclass
class Lease:
    paths:list[str]
    lease_id:str
    seconds:float


def reserve(paths,requested):
    if not math.isfinite(requested) or requested<=0:raise ValueError('positive finite solver allowance required')
    paths=list(dict.fromkeys(str(Path(p).resolve()) for p in paths))
    if not paths:return Lease([],uuid.uuid4().hex,requested)
    with _locks(paths):
        ledgers = {p:_header(p) for p in paths}
        balances = [_usage(p, h) for p,h in ledgers.items()]
        allowance = min([requested] + [max(0.0,b['limit_seconds']-b['charged_seconds']) for b in balances])
        if allowance <= 0:
            for path, data in ledgers.items():
                if lease_index.is_index(data):
                    lease_index.deny(path, data)
                else:
                    data['denied_calls'] = data.get('denied_calls',0)+1
                    atomic_json(Path(path), data)
            return None
        ident = uuid.uuid4().hex
        entry = dict(status='running', pid=os.getpid(), reserved_seconds=allowance,
                     requested_seconds=requested, started_at=_now())
        for path, data in ledgers.items():
            if lease_index.is_index(data):
                lease_index.reserve(path, data, ident, entry)
            else:
                data['leases'][ident] = entry
                atomic_json(Path(path), data)
    return Lease(paths,ident,allowance)


def settle(lease,measured):
    if not math.isfinite(measured) or measured<0:raise ValueError('invalid measured solver wall time')
    with _locks(lease.paths):
        entries = []
        for path in lease.paths:
            data = _header(path)
            row = lease_index.entry(path, data, lease.lease_id) if lease_index.is_index(data) else data['leases'][lease.lease_id]
            if row['status'] == 'settled' and row['measured_seconds'] != measured:
                raise ValueError('solver lease already settled with another measurement')
            entries.append((path,data,row))
        if entries and all(row['status']=='settled' for _,_,row in entries):
            raise ValueError('solver lease already settled')
        # Same-measurement retry after interruption finishes the remaining ledgers.
        for path,data,row in entries:
            if row['status'] == 'settled':
                continue
            row.update(status='settled', measured_seconds=measured, finished_at=_now(),
                       overrun_seconds=max(0.0, measured-lease.seconds))
            if lease_index.is_index(data):
                lease_index.settle(path, data, lease.lease_id, row)
            else:
                data['measured_seconds'] += measured
                atomic_json(Path(path), data)



@dataclass
class SolverOutcome:
    status:int
    invoked:bool
    reason:str|None
    allowance_seconds:float


class RecoverableSolverError(RuntimeError):
    """A recognized exception raised by the native CP-SAT call."""

    def __init__(self, original: IndexError, lease: Lease, scope: object):
        super().__init__(str(original))
        self.allowance_seconds = lease.seconds
        self.lease_id = lease.lease_id if lease.paths else None
        self.scope = scope

    def diagnostic(self):
        return dict(status='SOLVER_FAILURE', error_type='IndexError', detail=str(self),
                    effective_solver_time_limit=self.allowance_seconds,
                    budget_lease_id=self.lease_id)


@contextmanager
def recoverable_solver_errors(*, enabled=True):
    """Opt in within a stage while preserving the native error for other callers."""
    scope = object() if enabled else None
    token = _RECOVER_SOLVER_ERRORS.set(scope)
    try:
        yield scope
    finally:
        _RECOVER_SOLVER_ERRORS.reset(token)


def budgeted_solve(solver,model,*,root=None):
    """Bound CP-SAT search and settle only after a real solver response.

    CP-SAT's time limit is a search limit; initialization may overrun slightly.
    The observed wall time is always charged, including any such overrun.
    """
    from ortools.sat.python import cp_model
    lease=reserve(managed_paths(root),solver.parameters.max_time_in_seconds)
    if lease is None:
        _DENIALS[0]+=1
        return SolverOutcome(cp_model.UNKNOWN,False,'SOLVER_BUDGET_EXHAUSTED: no search invoked',0.0)
    solver.parameters.max_time_in_seconds=lease.seconds
    # Exceptions and crashes deliberately leave the lease charged.
    try:
        status=solver.solve(model)
    except IndexError as exc:
        scope = _RECOVER_SOLVER_ERRORS.get()
        if scope is not None and exc.args == (_ORTOOLS_HASH_MAP_ERROR,):
            raise RecoverableSolverError(exc, lease, scope) from exc
        raise
    settle(lease,solver.wall_time)
    return SolverOutcome(status,True,None,lease.seconds)

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="Inspect, migrate or export the trusted local solver ledger.")
    sub = parser.add_subparsers(dest="action", required=True)
    for command in ("summary", "migrate", "export"):
        item = sub.add_parser(command)
        item.add_argument("ledger", type=Path)
        if command == "export":
            item.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "migrate":
        print(json.dumps(migrate_ledger(args.ledger)))
    elif args.action == "export":
        if args.output.exists():
            parser.error("export needs a new destination")
        with _locks([args.ledger]):
            atomic_json(args.output, _read(args.ledger))
    else:
        print(json.dumps(summary(args.ledger)))
