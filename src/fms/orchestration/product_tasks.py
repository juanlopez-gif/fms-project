"""Operator-scoped product changes proposed as data and tested by the supervisor."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fms.orchestration.backend import BackendUnavailable
from fms.orchestration.codex_backend import ProviderFinding
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, locked
from fms.orchestration.provider_io import private_directory, provider_environment


def sha(data):
    return hashlib.sha256(data).hexdigest()


def scoped_file(root, name):
    path = Path(name)
    if not path.parts or path.is_absolute() or '..' in path.parts:
        raise ValueError(f'invalid relative path {name}')
    candidate = root / path
    if candidate.resolve() != candidate or not candidate.is_relative_to(root):
        raise ValueError(f'path outside scope {name}')
    return candidate


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Check(Contract):
    name: str = Field(min_length=1)
    argv: list[str] = Field(min_length=1)
    seconds: int = Field(gt=0)


class ProductPolicy(Contract):
    schema_version: Literal['1'] = '1'
    task_id: str = Field(min_length=1)
    work_area: str
    reads: list[str]
    writes: list[str]
    checks: list[Check] = Field(min_length=1)

    @model_validator(mode='after')
    def valid_names(self):
        names = [c.name for c in self.checks]
        if len(set(names)) != len(names) or len(set(self.writes)) != len(self.writes):
            raise ValueError('duplicate check or write target')
        return self


class Replacement(Contract):
    path: str
    old: str
    new: str


class Proposal(Contract):
    verdict: Literal['executed', 'pass', 'changes', 'blocked']
    summary: str
    edits: list[Replacement]
    findings: list[ProviderFinding]


def proposed_files(area, policy, role, proposal):
    """Validate every edit before touching even the first file."""
    if role != 'executor' and proposal.edits:
        raise ValueError('reviewer cannot edit product')
    if role == 'executor' and proposal.verdict not in {'executed', 'blocked'}:
        raise ValueError('executor verdict incompatible with role')
    if role != 'executor' and proposal.verdict == 'executed':
        raise ValueError('reviewer must return a review')
    if proposal.verdict == 'changes' and not proposal.findings:
        raise ValueError('changes require findings')
    if proposal.verdict in {'executed', 'pass'} and proposal.findings:
        raise ValueError('unresolved findings contradict verdict')
    if proposal.verdict != 'executed' and proposal.edits:
        raise ValueError('only executed proposals may modify files')
    outputs = {}
    for edit in proposal.edits:
        if edit.path not in policy.writes:
            raise ValueError(f'undeclared write {edit.path}')
        path = scoped_file(area, edit.path)
        if edit.path in outputs:
            original, text = outputs[edit.path]
        else:
            original = path.read_bytes() if path.is_file() else None
            text = '' if original is None else original.decode('utf-8')
        if not edit.old:
            if original is not None or edit.path in outputs:
                raise ValueError('empty anchor is allowed only for a new file')
            text = edit.new
        else:
            if text.count(edit.old) != 1:
                raise ValueError(f'expected one matching source fragment in {edit.path}')
            text = text.replace(edit.old, edit.new, 1)
        if not text:
            raise ValueError('empty product file forbidden')
        outputs[edit.path] = (original, text)
    return outputs


def private_bytes(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        stage = Path(output.name)
        try:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
            stage.replace(path)
        finally:
            stage.unlink(missing_ok=True)


def apply_pending(area, record, staging):
    """Roll the same authorized proposal forward after a crash, checking all preimages first."""
    current = {}
    for name, change in record['edits'].items():
        path = scoped_file(area, name)
        current[name] = sha(path.read_bytes()) if path.is_file() else None
        if current[name] not in (change['before'], change['after']) or sha(change['text'].encode()) != change['after']:
            raise ValueError(f'product transaction conflict at {name}')
    for name, change in record['edits'].items():
        if current[name] == change['after']:
            continue
        path = scoped_file(area, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=staging, delete=False) as output:
            stage = Path(output.name)
            try:
                output.write(change['text'].encode())
                output.flush()
                os.fchmod(output.fileno(), change['mode'])
                os.fsync(output.fileno())
                stage.replace(path)
                fd = os.open(path.parent, os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            finally:
                stage.unlink(missing_ok=True)


def run_process(argv, cwd, env, seconds, stdin=None):
    if seconds <= 0:
        raise TimeoutError('product task deadline expired')
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, umask=0o077)
    try:
        output, _ = process.communicate(stdin, timeout=seconds)
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise
    return process.returncode, output


def provider_turn(events):
    threads = [e['thread_id'] for e in events if e.get('type') == 'thread.started']
    turns = [e for e in events if e.get('type') == 'turn.completed']
    if len(threads) != 1 or len(turns) != 1 or any(e.get('type') == 'turn.failed' for e in events):
        raise BackendUnavailable('provider did not complete a unique product turn')
    usage = turns[0].get('usage', {})
    if any(type(usage.get(k)) is not int for k in ('input_tokens','output_tokens')):
        raise BackendUnavailable('missing provider usage')
    if any(e.get('item', {}).get('type') in {'command_execution','mcp_tool_call','file_change','collab_tool_call'} for e in events):
        raise BackendUnavailable('unexpected tool use on a data-only product invocation')
    return threads[0], usage


class ProductBackend:
    """The operator installs policies and selects paths. A provider returns only edits/findings."""
    kind = 'codex'
    requires_decision = True
    roles = {'executor', 'math_verifier', 'simulation_verifier', 'final_auditor'}

    def __init__(self, policy: ProductPolicy, *, executable='codex', on_launch=None):
        self.policy = ProductPolicy.model_validate(policy)
        self.executable = executable
        self.on_launch = on_launch

    def validate_area(self, root, role, task):
        if role not in self.roles or task.task_id != self.policy.task_id:
            raise ValueError('unknown product role or task')
        area = scoped_file(root, self.policy.work_area)
        if not area.is_relative_to(root/'artifacts') or not area.is_dir():
            raise ValueError('product task requires an isolated work area')
        for item in self.policy.reads:
            if not scoped_file(area,item).is_file():
                raise ValueError(f'missing declared input {item}')
        writable = {scoped_file(area, item) for item in self.policy.writes}
        for check in self.policy.checks:
            for arg in check.argv:
                if (area/arg).resolve() in writable:
                    raise ValueError('configured check is inside the product write scope')
        return area

    def transaction_dir(self, root, area):
        return private_directory(root/'state'/'product-transactions'/sha(os.fsencode(area)))

    def recover(self, area, staging):
        prior = staging/'pending.json'
        if not prior.is_file():
            return
        record = json.loads(prior.read_bytes())
        if record['status'] == 'published':
            return
        if set(record['edits']) - set(self.policy.writes):
            raise ValueError('pending publication requires the original write scope')
        apply_pending(area, record, staging)
        record['status'] = 'published'
        atomic_json(prior, record)

    def preflight(self, role, task, context, budget):
        root = Path(context['project_root']).resolve()
        area = self.validate_area(root, role, task)
        if not isinstance(context.get('prompt'), str) or not context['prompt'].strip():
            raise ValueError('missing product instructions')
        staging = self.transaction_dir(root, area)
        with locked(staging):
            self.recover(area, staging)
            if context.get('source_snapshot') != snapshot(area):
                raise ValueError('stale product invocation')
        if not shutil.which(self.executable):
            raise BackendUnavailable('configured product backend executable is unavailable')
        for check in self.policy.checks:
            if not shutil.which(check.argv[0]):
                raise ValueError(f'configured check executable is unavailable: {check.name}')

    def run(self, role, task, context, budget):
        root = Path(context['project_root']).resolve()
        area = self.validate_area(root, role, task)
        out = Path(context['result_path']).resolve().parent
        if not out.is_relative_to(root/'artifacts') or out.is_relative_to(area) or area.is_relative_to(out):
            raise ValueError('private output must be independent of assessed work')
        private_directory(out)
        staging = self.transaction_dir(root, area)
        deadline = time.monotonic() + budget.max_wall_time
        with locked(staging):
            self.recover(area, staging)
            return self._run(role, task, context, area, out, deadline, staging)

    def _run(self, role, task, context, area, out, deadline, staging):
        before = snapshot(area)
        if context.get('source_snapshot') != before:
            raise ValueError('stale product invocation')
        inputs = {name:scoped_file(area,name).read_text() for name in self.policy.reads}
        schema_path = out/'schema.json'
        atomic_json(schema_path, Proposal.model_json_schema())
        prompt = json.dumps(dict(role=role, task=task.model_dump(), request=context['prompt'],
                                 allowed_writes=self.policy.writes if role=='executor' else [], files=inputs,
                                 instructions='Return structured data only. No tools, commands, or external services. '
                                 'Edits are ordered exact unique substring replacements, empty old only for a new file. '
                                 'All configured tests will be run by the supervisor and recorded separately.'))
        provider_area = out/'empty'
        provider_area.mkdir(mode=0o700)
        final = out/'proposal.json'
        argv = [self.executable,'exec','--ignore-user-config','--skip-git-repo-check','--ephemeral',
                '--disable','shell_tool','--disable','unified_exec','--disable','multi_agent','--disable','multi_agent_v2',
                '--json','--color','never','--sandbox','read-only','-c','forced_login_method="chatgpt"',
                '-c','approval_policy="never"','-c',f'sqlite_home={json.dumps(str(out/"sqlite"))}',
                '-c',f'log_dir={json.dumps(str(out/"logs"))}','--cd',str(provider_area),
                '--output-schema',str(schema_path),'--output-last-message',str(final),'-']
        env = provider_environment(codex=True)
        if self.on_launch is not None:
            self.on_launch(context['invocation_id'], role)
        code, raw = run_process(argv, provider_area, env, deadline-time.monotonic(), prompt.encode())
        private_bytes(out/'provider.log',raw)
        if code or not final.exists():
            raise BackendUnavailable(f'product provider exited {code}; see private receipt')
        events = []
        for line in raw.splitlines():
            if line.startswith(b'{'):
                events.append(json.loads(line))
        session, usage = provider_turn(events)
        proposal = Proposal.model_validate_json(final.read_bytes())
        edits = proposed_files(area,self.policy,role,proposal)
        if snapshot(area) != before:
            raise ValueError('assessed tree changed during provider turn')
        changes = {}
        publication = {}
        for name, (original, updated) in edits.items():
            path = scoped_file(area, name)
            changes[name] = dict(before=sha(original) if original is not None else None, after=sha(updated.encode()))
            publication[name] = dict(**changes[name], text=updated, mode=path.stat().st_mode & 0o777 if path.exists() else 0o600)
        if publication:
            record = dict(invocation=context['invocation_id'], status='applying', edits=publication)
            atomic_json(staging/'pending.json', record)
            apply_pending(area, record, staging)
            record['status'] = 'published'
            atomic_json(staging/'pending.json', record)
        after = snapshot(area)
        checks = []
        test_env = {**provider_environment(solver_paths=context.get('solver_budget_paths')),'PYTHONPATH':str(area/'src'),'PYTHONDONTWRITEBYTECODE':'1','PYTEST_ADDOPTS':'-p no:cacheprovider'}
        for index, check in enumerate(self.policy.checks):
            code, output = run_process(check.argv, area,test_env,min(check.seconds,deadline-time.monotonic()))
            filename = f'check-{index}.log'
            private_bytes(out/filename,output)
            checks.append(dict(name=check.name,argv=check.argv,exit_code=code,sha256=sha(output),file=filename,
                               owner='supervisor',session_id=session,snapshot=after))
        if snapshot(area) != after:
            raise ValueError('configured check modified assessed source')
        verdict = proposal.verdict
        if any(c['exit_code'] for c in checks) and verdict in {'executed','pass'}:
            verdict = 'changes'
        report = proposal.model_dump(exclude={'edits'})
        if verdict != proposal.verdict:
            report['verdict'] = verdict
            for check in checks:
                if check['exit_code']:
                    report['findings'].append(dict(finding_id='check-'+check['name'],severity='high',
                        requirement_id=task.requirement_ids[0],reproduction=check['name'],
                        observed='check exited '+str(check['exit_code']),expected='exit 0'))
        result = dict(schema_version='1',backend_kind=self.kind,role=role,session_id=session,
                      usage=usage,snapshot=after,snapshot_before=before,policy_sha256=sha(self.policy.model_dump_json().encode()),
                      request_hash=context['request_hash'],invocation_id=context['invocation_id'],changed_files=changes,
                      verdict=verdict,report=report,provider_verdict=proposal.verdict,checks=checks,
                      provider_log_sha256=sha(raw),proposal_sha256=sha(final.read_bytes()),exit_code=0)
        atomic_json(Path(context['result_path']),result)
        return result

def main():
    """Invoke a prepared task with a local operator policy and a stable invocation key."""
    import argparse
    from fms.orchestration.supervisor import Supervisor
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--policy', type=Path, required=True)
    parser.add_argument('--role', choices=sorted(ProductBackend.roles), required=True)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--invocation-key', required=True)
    parser.add_argument('--seconds', type=float, default=300)
    args=parser.parse_args()
    root=args.root.resolve()
    policy=ProductPolicy.model_validate_json(args.policy.read_bytes())
    area=scoped_file(root,policy.work_area)
    supervisor=Supervisor(root)
    context=dict(invocation_key=args.invocation_key,source_snapshot=snapshot(area),
                 prompt=args.request.read_text(),timeout=args.seconds)
    result=supervisor.invoke(ProductBackend(policy),args.role,policy.task_id,context)
    print(json.dumps({k:result[k] for k in ('invocation_id','session_id','role','verdict','snapshot')}))
    return 0 if result['verdict'] in {'pass','executed'} else 4


if __name__=='__main__':
    raise SystemExit(main())
