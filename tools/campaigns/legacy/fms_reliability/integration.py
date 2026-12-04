"""Check independent reviews and apply the authenticated local revision."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from stat import S_IMODE
import subprocess
import tempfile
from xml.etree import ElementTree

from fms.orchestration.schemas import ReviewReport
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, locked


BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent
ORIGINAL = ROOT/'artifacts/fms_optimization/final_candidate'
BASE_COMMIT = 'b5b89442a6e5d293bab030c6e7bb13e1f0b4928c'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def git(tree, *args):
    return subprocess.check_output(['git', '-C', str(tree), *args], text=True).strip()


def receipt(ident, owner, fingerprint):
    item = read(BASE/'receipts'/f'{ident}.json')
    assert item['id'] == ident and item['status'] == 'finished' and item['exit_code'] == 0
    assert item['owner'] == owner and item['source_snapshot'] == item['snapshot_after'] == fingerprint
    assert sha(BASE/item['log']) == item['log_sha256']


def qualify(tree, reports):
    fingerprint = snapshot(tree)
    assert not git(tree, 'status', '--porcelain')
    sessions = set()
    roles = ['math_verifier', 'simulation_verifier'] * 2
    evidence = {}
    for path, role in zip(reports, roles, strict=True):
        review = ReviewReport.model_validate_json(path.read_text())
        assert review.task_id == 'resilience_final' and review.backend_kind == 'host'
        assert review.role == role and review.snapshot == fingerprint and review.verdict == 'pass'
        assert review.reviewer_session_id not in sessions
        sessions.add(review.reviewer_session_id)
        evidence[str(path)] = sha(path)
        for ident in review.checks_executed:
            receipt(ident, review.reviewer_session_id, fingerprint)
        for name in review.evidence_paths:
            file = (ROOT/name).resolve()
            assert file.is_relative_to(BASE)
            evidence[str(file)] = sha(file)
    receipt('final_suite_v2', '/root', fingerprint)
    receipt('package_suite_v2', '/root', fingerprint)
    install = BASE/'package_v2/install.json'
    assert read(install)['snapshot'] == fingerprint
    evidence[str(install)] = sha(install)
    counts = []
    for junit in (BASE/'final_suite_v2.xml', BASE/'package_v2/suite.xml'):
        rows = list(ElementTree.parse(junit).getroot().iter('testcase'))
        assert rows and all(test.find(tag) is None for test in rows for tag in ('error', 'failure', 'skipped'))
        counts.append(len(rows))
        evidence[str(junit)] = sha(junit)
    assert counts[0] == counts[1]
    receipt('final_comparison_index_v2', '/root', fingerprint)
    for path in (
        BASE/'final_scores_verified.json',
        BASE/'reserve_v1/manifest.json',
        BASE/'alvik/product_metrics_v1.json',
        BASE/'expanded_visual/score.json',
    ):
        evidence[str(path)] = sha(path)
    return dict(snapshot=fingerprint, commit=git(tree, 'rev-parse', 'HEAD'), tree=str(tree),
                test_count=counts[0], reviewers=sorted(sessions), evidence=evidence)


def replace(target, data):
    mode = S_IMODE(target.stat().st_mode) if target.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        staging = Path(stream.name)
        stream.write(data)
    try:
        staging.chmod(mode)
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)


def apply(gate, decision, gate_path):
    assert decision['verdict'] == 'accept_local_integration' and decision['gate_sha256'] == sha(gate_path)
    assert decision['snapshot'] == gate['snapshot']
    tree = Path(gate['tree'])
    assert snapshot(tree) == gate['snapshot'] and git(tree,'rev-parse','HEAD') == gate['commit']
    assert not git(tree, 'status', '--porcelain')
    assert all(sha(Path(path)) == checksum for path, checksum in gate['evidence'].items())
    changes = []
    for row in git(tree, 'diff', '--name-status', '--no-renames', BASE_COMMIT, gate['commit']).splitlines():
        mode, name = row.split('\t')
        part = Path(name)
        assert mode in {'A', 'M'} and not part.is_absolute() and '..' not in part.parts
        changes.append((ROOT/part, (ORIGINAL/part).read_bytes() if mode == 'M' else None, (tree/part).read_bytes()))
    with locked(BASE/'integration_lock'):
        journal = BASE/'integration.json'
        if not journal.exists():
            assert snapshot(ROOT) == snapshot(ORIGINAL)
            atomic_json(journal, dict(status='applying', commit=gate['commit'], snapshot=gate['snapshot'],
                                      files=[str(target.relative_to(ROOT)) for target, *_ in changes]))
        else:
            assert read(journal)['snapshot'] == gate['snapshot']
        for target, old, new in changes:
            assert (target.read_bytes() if target.exists() else None) in (old, new)
        for target, _, new in changes:
            replace(target, new)
        assert snapshot(ROOT) == gate['snapshot']
        atomic_json(journal, {**read(journal), 'status':'applied'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    check = modes.add_parser('qualify')
    check.add_argument('tree', type=Path)
    check.add_argument('out', type=Path)
    check.add_argument('reports', nargs=4, type=Path)
    install = modes.add_parser('apply')
    install.add_argument('gate', type=Path)
    install.add_argument('decision', type=Path)
    args = parser.parse_args()
    if args.action == 'qualify':
        atomic_json(args.out, qualify(args.tree.resolve(), args.reports))
    else:
        apply(read(args.gate), read(args.decision), args.gate)
