"""Authenticate reviews of one snapshot, then integrate it into the local checkout."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree

from fms.orchestration.schemas import ReviewReport
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, locked


BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent
ROLES = ('math_verifier', 'simulation_verifier') * 2
CALL_ROLES = ('independent_math_round_1', 'independent_software_round_1',
              'independent_math_round_2', 'independent_software_round_2')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def git(tree, *args):
    return subprocess.check_output(['git', '-C', str(tree), *args], text=True).strip()


def checked_receipt(ident, fingerprint, session='/root'):
    path = BASE/'receipts'/f'{ident}.json'
    receipt = read(path)
    log = BASE/receipt['log']
    if not (receipt['status'] == 'finished' and receipt['exit_code'] == 0
            and receipt['source_snapshot'] == receipt['snapshot_after'] == fingerprint
            and receipt['owner'] == session and digest(log) == receipt['log_sha256']):
        raise ValueError(f'receipt lacks verified successful execution: {ident}')
    return dict(id=ident, path=str(path), sha256=digest(path))


def checked_campaign(path, fingerprint, n):
    result = read(path)
    cases = result['cases']
    if result['snapshot'] != fingerprint or len(cases) != n:
        raise ValueError(f'benchmark source or number of cases differs: {path}')
    for case in cases.values():
        rows = case['profiles']
        if {row['profile'] for row in rows} != {'parallel', 'missions', 'portfolio'}:
            raise ValueError(f'incomplete benchmark matrix: {path}')
        for row in rows:
            evidence = Path(row.get('evidence', ''))
            if not evidence.is_relative_to(BASE) or digest(evidence/'result.json') != row.get('result_sha256'):
                raise ValueError(f'an experiment needs a final result or a diagnosed retry: {evidence}')


def qualify(args):
    frozen = read(args.freeze)
    tree = Path(frozen['source_worktree'])
    fingerprint = frozen['snapshot']
    if (not frozen['operational_design_frozen'] or snapshot(tree) != fingerprint
            or git(tree, 'rev-parse', 'HEAD') != frozen['commit'] or git(tree, 'status', '--porcelain')):
        raise ValueError('reviewed checkout differs from the freeze')
    for name, expected in frozen['qualification_files'].items():
        if digest(BASE/name) != expected:
            raise ValueError(f'qualification instrument changed: {name}')
    ledger = read(BASE/'ledger.json')
    reports = []
    for path, role, call_role in zip(args.reviews, ROLES, CALL_ROLES, strict=True):
        result = ReviewReport.model_validate_json(path.read_text())
        session = result.reviewer_session_id
        if (role != result.role or result.snapshot != fingerprint or result.task_id != args.task
                or result.backend_kind != 'host' or result.verdict != 'pass'
                or not any(row['session'] == session and row['role'] == call_role for row in ledger['agent_calls'])
                or any(row['session'] == session for row in reports)):
            raise ValueError(f'review role, session or approval does not match the frozen candidate: {session}')
        evidence = {}
        for item in result.evidence_paths:
            supplied = Path(item)
            if supplied.is_absolute():
                record = supplied.resolve()
            elif supplied.is_relative_to(BASE.relative_to(ROOT)):
                record = (ROOT/supplied).resolve()
            else:
                record = (BASE/supplied).resolve()
            if not record.is_relative_to(BASE) or not record.is_file():
                raise ValueError(f'review evidence is absent: {record}')
            evidence[str(record)] = digest(record)
        commands = [checked_receipt(check, fingerprint, session) for check in result.checks_executed]
        reports.append(dict(path=str(path.resolve()), sha256=digest(path), session=session, role=role,
                            commands=commands, evidence=evidence))
    suite = checked_receipt(args.suite_receipt, fingerprint)
    xml = ElementTree.parse(args.junit)
    tests = list(xml.getroot().iter('testcase'))
    if not tests or any(case.find(name) is not None for case in tests for name in ('failure', 'error', 'skipped')):
        raise ValueError('frozen full suite contains an unresolved result')
    checked_campaign(args.public, fingerprint, 8)
    checked_campaign(args.reserve, fingerprint, 6)
    layouts = read(args.layouts)
    required = [r for r in layouts['attempts'] if r['spec']['stage'] in {'uniform', 'bound', 'control'}]
    if layouts['code_snapshot'] != fingerprint or len(required) != 22 or not all(r['launched'] for r in required):
        raise ValueError('layout campaign is incomplete or refers to a different snapshot')
    supplementary = {}
    for path in [args.public, args.reserve, args.layouts, *args.artifacts]:
        path = path.resolve()
        if not path.is_relative_to(BASE) or not path.is_file():
            raise ValueError(f'missing campaign artifact: {path}')
        supplementary[str(path)] = digest(path)
    if len(supplementary) < 4:
        raise ValueError('require public, reserve, layouts and final evaluation documentation')
    gate = dict(schema_version=1, task_id=args.task, snapshot=fingerprint, commit=frozen['commit'],
                freeze=str(args.freeze.resolve()), freeze_sha256=digest(args.freeze), reports=reports,
                full_suite=suite, junit=str(args.junit.resolve()), junit_sha256=digest(args.junit),
                tests=len(tests), qualification_artifacts=supplementary)
    atomic_json(args.out, gate)


def replace_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        shutil.copy2(source, temporary)
        with temporary.open('rb') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def integrate(args):
    gate, decision = read(args.gate), read(args.decision)
    if not (decision['gate_sha256'] == digest(args.gate) and decision['snapshot'] == gate['snapshot']
            and decision['verdict'] == 'accept_local_integration'):
        raise ValueError('the final decision does not authenticate the integration gate')
    freeze_path = Path(gate['freeze'])
    frozen = read(freeze_path)
    tree = Path(frozen['source_worktree'])
    fingerprints = {gate['freeze']: gate['freeze_sha256'], gate['junit']: gate['junit_sha256'],
                    gate['full_suite']['path']: gate['full_suite']['sha256'], **gate['qualification_artifacts']}
    for report in gate['reports']:
        fingerprints.update(report['evidence'])
        fingerprints[report['path']] = report['sha256']
        for command in report['commands']:
            fingerprints[command['path']] = command['sha256']
    if any(digest(Path(path)) != expected for path, expected in fingerprints.items()):
        raise ValueError('a verified evidence artifact changed before integration')
    if (snapshot(tree) != gate['snapshot'] or git(tree, 'rev-parse', 'HEAD') != gate['commit']
            or git(tree, 'status', '--porcelain')):
        raise ValueError('candidate source changed after review')
    state = read(BASE/'checkpoint.json')
    original = BASE/'baseline'
    base_code = state['source_snapshot']
    if snapshot(original) != base_code:
        raise ValueError('baseline checkout changed')
    protected = state['previous_artifact_files']
    if any(digest(ROOT/name) != expected for name, expected in protected.items()):
        raise ValueError('historical protected artifact changed')
    names = {}
    for line in git(tree, 'diff', '--name-status', '--no-renames', state['source_commit'], gate['commit']).splitlines():
        operation, name = line.split('\t', 1)
        if (operation not in {'A', 'M'} or Path(name).is_absolute() or '..' in Path(name).parts
                or not (tree/name).is_file() or (tree/name).is_symlink()):
            raise ValueError(f'unexpected operation {operation} on {name}')
        names[name] = dict(original=digest(original/name), accepted=digest(tree/name))
    journal_file = BASE/'integration_checkpoint.json'
    with locked(BASE/'integration_window'):
        if journal_file.exists():
            journal = read(journal_file)
            if (journal['gate_sha256'] != digest(args.gate) or journal['files'] != names
                    or journal['decision_sha256'] != digest(args.decision)):
                raise ValueError('unrelated prior integration journal')
            if journal['status'] == 'applied' and snapshot(ROOT) == gate['snapshot']:
                return
        else:
            if snapshot(ROOT) != base_code:
                raise ValueError('live project contains changes outside the audited base')
            journal = dict(status='applying', gate_sha256=digest(args.gate), decision_sha256=digest(args.decision),
                           source_snapshot=base_code, target_snapshot=gate['snapshot'], files=names)
            atomic_json(journal_file, journal)
        for name, hashes in names.items():
            if digest(ROOT/name) not in {hashes['original'], hashes['accepted']}:
                raise ValueError(f'live project has an intervening edit in {name}')
        try:
            for name, hashes in names.items():
                actual = digest(ROOT/name)
                if actual == hashes['original']:
                    replace_file(tree/name, ROOT/name)
                elif actual != hashes['accepted']:
                    raise ValueError(f'live project changed during integration in {name}')
            if snapshot(ROOT) != gate['snapshot']:
                raise ValueError('live snapshot differs from the verified target after integration')
            if any(digest(ROOT/name) != expected for name, expected in protected.items()):
                raise ValueError('protected evidence changed during integration')
        except (OSError, ValueError) as failure:
            conflicts = []
            for name, hashes in names.items():
                target = ROOT/name
                actual = digest(target)
                if actual == hashes['accepted']:
                    if hashes['original'] is None:
                        target.unlink()
                    else:
                        replace_file(original/name, target)
                elif actual != hashes['original']:
                    conflicts.append(name)
            atomic_json(journal_file, {**journal, 'status': 'rolled_back',
                                       'failure': str(failure), 'external_conflicts': conflicts})
            raise
        atomic_json(journal_file, {**journal, 'status': 'applied', 'live_snapshot': snapshot(ROOT)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    claim = actions.add_parser('qualify')
    claim.add_argument('--task', required=True)
    claim.add_argument('--freeze', type=Path, required=True)
    claim.add_argument('--reviews', type=Path, nargs=4, required=True)
    claim.add_argument('--suite-receipt', required=True)
    claim.add_argument('--junit', type=Path, required=True)
    claim.add_argument('--public', type=Path, required=True)
    claim.add_argument('--reserve', type=Path, required=True)
    claim.add_argument('--layouts', type=Path, required=True)
    claim.add_argument('--artifacts', type=Path, nargs='+', required=True)
    claim.add_argument('--out', type=Path, required=True)
    local = actions.add_parser('integrate')
    local.add_argument('--gate', type=Path, required=True)
    local.add_argument('--decision', type=Path, required=True)
    args = parser.parse_args()
    (qualify if args.action == 'qualify' else integrate)(args)


if __name__ == '__main__':
    main()
