"""Qualify four independent reviews and publish their exact frozen product tree."""
import argparse
import fcntl
from hashlib import sha256
import json
import os
import subprocess
from pathlib import Path
import tempfile

from fms.orchestration.schemas import Decision, ReviewReport
from fms.orchestration.seals import read_sealed, seal
from fms.orchestration.snapshot import excluded, snapshot
from fms.orchestration.state import atomic_json


def digest(data):
    return sha256(data).hexdigest()


def tree_files(root):
    result = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not excluded(d)]
        for name in dirs + files:
            path = Path(directory) / name
            if excluded(name):
                continue
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError(f'unsupported source entry {path.relative_to(root)}')
        for name in files:
            if not excluded(name):
                path = Path(directory) / name
                result[path.relative_to(root).as_posix()] = digest(path.read_bytes())
    return result


def tree_identity(files):
    value = sha256()
    for name in sorted(files, key=Path):
        hashed = files[name]
        value.update(name.encode() + b'\0' + bytes.fromhex(hashed))
    return value.hexdigest()


def evidence_file(root, name):
    path = (root / name).absolute()
    if not path.is_relative_to(root) or path.resolve() != path or not path.is_file():
        raise ValueError(f'missing or outside evidence scope: {name}')
    return path


ROUNDS = ('math_verifier', 'simulation_verifier') * 2


def frozen_commit(source, expected):
    if not (source/'.git').exists():
        if expected is not None:
            raise ValueError('expected a version-controlled frozen source')
        return None
    argv = ['git', '-C', str(source)]
    actual = subprocess.check_output([*argv, 'rev-parse', 'HEAD'], text=True).strip()
    changed = subprocess.check_output([*argv, 'status', '--porcelain', '--untracked-files=no'])
    if expected != actual or changed:
        raise ValueError('Git source differs from the approved commit')
    return actual


def qualify(base, source, evidence, decision_path, review_paths, store, *, authors, bindings):
    """Seal each approval, command, backing artifact and pre/postcondition in one gate."""
    evidence = evidence.resolve()
    before, after = tree_files(base), tree_files(source)
    candidate = tree_identity(after)
    document = json.loads(decision_path.read_bytes())
    decision = Decision.model_validate(document['decision'])
    commit = frozen_commit(source, document.get('source_commit'))
    if (decision.selected_alternative != 'integrate' or document['source_snapshot'] != candidate
            or document['base_snapshot'] != tree_identity(before)
            or set(document['authors']) != set(authors) or not authors
            or document.get('blocking_findings') != [] or len(review_paths) != 4):
        raise ValueError('release decision does not authorize this change')
    sealed = {}
    def retain(path):
        relative = path.resolve().relative_to(evidence).as_posix()
        checked = evidence_file(evidence, relative)
        sealed[relative] = seal(checked, store)
        return sealed[relative]

    retain(decision_path)
    seen = set(authors) | {decision.decider_session_id}
    reviews = []
    for index, (role, file) in enumerate(zip(ROUNDS, review_paths, strict=True)):
        review = ReviewReport.model_validate_json(file.read_bytes())
        session = review.reviewer_session_id
        if (review.verdict != 'pass' or review.role != role or review.task_id != decision.task_id
                or review.snapshot != candidate or session in seen or review.backend_kind not in {'codex','host'}
                or bindings.get(session) != [1 + index // 2, role]):
            raise ValueError('review identity, independence, round or verdict differs')
        seen.add(session)
        for check in review.checks_executed:
            receipt_path = evidence_file(evidence, f'receipts/{check}.json')
            receipt = json.loads(receipt_path.read_bytes())
            if (receipt['id'] != check or receipt['owner'] != session or receipt['status'] != 'finished'
                    or receipt['exit_code'] != 0 or receipt['source_snapshot'] != candidate
                    or receipt['snapshot_after'] != candidate or not receipt['argv']
                    or not receipt.get('child_identity') or not receipt['finished_at']):
                raise ValueError(f'unverified command execution: {check}')
            log = evidence_file(evidence, receipt['log'])
            if retain(log) != receipt['log_sha256']:
                raise ValueError(f'command log differs: {check}')
            retain(receipt_path)
        for name in review.evidence_paths:
            retain(evidence_file(evidence, name))
        reviews.append(retain(file))
    if document['review_hashes'] != reviews:
        raise ValueError('decision references different reviews')
    for name, expected in document['evidence_hashes'].items():
        if retain(evidence_file(evidence, name)) != expected:
            raise ValueError(f'approved evidence differs: {name}')
    if not document['evidence_hashes']:
        raise ValueError('release evidence is empty')
    changes = {p: [before.get(p), after.get(p)] for p in sorted(before.keys() | after.keys())
               if before.get(p) != after.get(p)}
    return dict(schema_version=1, decision='integrate', base=tree_identity(before), candidate=candidate,
                changes=changes, sealed=sealed, reviews=reviews, authors=sorted(authors), source_commit=commit)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def apply(gate_file, expected_gate, source, destination, store, state_dir, *, after_write=None):
    """Publish serially. Resume only the same gate on a provably consistent partial tree."""
    raw = gate_file.read_bytes()
    if digest(raw) != expected_gate:
        raise ValueError('integration gate hash differs')
    if read_sealed(store, expected_gate) != raw:
        raise ValueError('integration gate differs from the sealed decision')
    gate = json.loads(raw)
    if gate['schema_version'] != 1 or gate['decision'] != 'integrate' or len(set(gate['reviews'])) != 4:
        raise ValueError('integration gate is not eligible')
    evidence = gate_file.resolve().parent
    for name, value in gate['sealed'].items():
        approved = read_sealed(store, value)
        if evidence_file(evidence, name).read_bytes() != approved:
            raise ValueError(f'evidence changed since the decision: {name}')
    source, destination, state_dir = (p.resolve(strict=True) for p in (source, destination, state_dir))
    if (source == destination or state_dir.is_relative_to(source) or state_dir.is_relative_to(destination)
            and not state_dir.is_relative_to(destination/'artifacts')):
        raise ValueError('transaction state must be independent from tracked product files')
    frozen_commit(source, gate.get('source_commit'))
    lock_key = digest(os.fsencode(destination))
    with (state_dir / (lock_key+'.lock')).open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current, after = tree_files(destination), tree_files(source)
        if tree_identity(after) != gate['candidate']:
            raise ValueError('frozen source differs')
        before = after.copy()
        for name, (old, new) in gate['changes'].items():
            rel = Path(name)
            if (rel.is_absolute() or '..' in rel.parts or rel.as_posix() != name
                    or any(excluded(p) for p in rel.parts) or old == new or after.get(name) != new):
                raise ValueError('invalid frozen diff')
            if old is None:
                before.pop(name, None)
            else:
                before[name] = old
        if tree_identity(before) != gate['base']:
            raise ValueError('preimage does not match gate')
        journal = state_dir / (lock_key+'.json')
        previous = json.loads(journal.read_bytes()) if journal.exists() else {}
        same = previous.get('gate') == expected_gate and previous.get('destination') == str(destination)
        if previous and not same and previous.get('status') != 'complete':
            raise ValueError('an earlier integration needs reconciliation')
        target_hash = tree_identity(current)
        if not same and target_hash != gate['base']:
            raise ValueError('destination differs from reviewed preimage')
        for name in set(before) | set(after) | set(current):
            if current.get(name) not in (before.get(name), after.get(name)):
                raise ValueError(f'destination conflict at {name}')
        pending = [name for name in gate['changes'] if current.get(name) != after.get(name)]
        if same and previous['status'] == 'complete' and target_hash != gate['candidate']:
            raise ValueError('previously completed destination diverged')
        record = dict(schema_version=1, gate=expected_gate, destination=str(destination), status='applying')
        atomic_json(journal, record)
        for name in pending:
            target = destination/name
            old, new = gate['changes'][name]
            if target.resolve() != target or (digest(target.read_bytes()) if target.exists() else None) != old:
                raise ValueError(f'destination changed before writing {name}')
            if new is None:
                target.unlink()
            else:
                origin = source/name
                data = origin.read_bytes()
                if digest(data) != new:
                    raise ValueError(f'source changed before writing {name}')
                target.parent.mkdir(parents=True, exist_ok=True)
                # Stage outside the hashed tree so a killed process leaves a resumable preimage.
                with tempfile.NamedTemporaryFile(dir=state_dir, prefix='.stage-', delete=False) as stream:
                    stage = Path(stream.name)
                    try:
                        stream.write(data)
                        stream.flush()
                        os.fchmod(stream.fileno(), origin.stat().st_mode & 0o777)
                        os.fsync(stream.fileno())
                    except BaseException:
                        stage.unlink(missing_ok=True)
                        raise
                try:
                    os.replace(stage, target)
                finally:
                    stage.unlink(missing_ok=True)
            sync_dir(target.parent)
            if after_write is not None:
                after_write(name)
        if snapshot(destination) != gate['candidate']:
            raise ValueError('published tree differs from frozen source')
        record.update(status='complete', candidate=gate['candidate'])
        atomic_json(journal, record)
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('gate','source','destination','store','state-dir'):
        parser.add_argument('--'+option, type=Path, required=True)
    parser.add_argument('--expected-gate', required=True)
    args = parser.parse_args()
    result = apply(args.gate,args.expected_gate,args.source,args.destination,args.store,args.state_dir)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
