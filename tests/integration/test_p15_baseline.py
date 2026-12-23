"""P15-T03a: frozen P15 baseline protocol and its resumable runner (tools/p15_baseline/run.py).

(a) the frozen protocol loads, its budgets are exactly 30/300/1800 s and every content_hash matches the file;
(b) the runner writes rows with every field and a manifest whose runs_sha256 is right;
(c) resuming does not re-run a complete row and does re-run an incomplete one;
(d) an unreachable wall_cap_seconds gives TIMEOUT, executable false and no makespan.
"""
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest
import yaml
from fms.domain.schemas import load_instance

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / 'experiments/p15_baseline.yaml'
TOOL = ROOT / 'tools/p15_baseline/run.py'
_spec = importlib.util.spec_from_file_location('p15_baseline_run', TOOL)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)

TINY = 'instances/tiny/p6_joint_d05.json'


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_frozen_protocol_budgets_and_hashes():
    protocol = yaml.safe_load(PROTOCOL.read_text())
    assert [b['wall_seconds'] for b in protocol['budgets']] == [30, 300, 1800]
    routing = [b['routing_seconds'] for b in protocol['budgets']]
    assert routing == sorted(routing) and len(set(routing)) == 3
    for budget in protocol['budgets']:
        assert budget['wall_cap_seconds'] >= budget['wall_seconds']
    assert len(protocol['seeds']) >= 3
    paths = [entry['path'] for entry in protocol['instances']]
    assert 'instances/stress/two_alviks_high_load.yaml' in paths
    for entry in protocol['instances']:
        assert load_instance(ROOT / entry['path']).content_hash() == entry['content_hash'], entry['path']
    assert protocol['cost']['runs'] == len(paths) * len(protocol['seeds']) * 3


def _protocol(tmp_path):
    instance = load_instance(ROOT / TINY)
    protocol = dict(
        schema_version='1', protocol_id='test', method=dict(profile='spatial-portfolio', portfolio_strategy='portfolio'),
        instances=[dict(path=TINY, content_hash=instance.content_hash())], seeds=[0],
        budgets=[dict(wall_seconds=2, routing_seconds=1.0, max_iterations=2, bound_seconds_max=1.0, wall_cap_seconds=90),
                 dict(wall_seconds=3, routing_seconds=1.5, max_iterations=2, bound_seconds_max=1.0,
                      wall_cap_seconds=0.01)],
        processes=2)
    path = tmp_path / 'protocol.yaml'
    path.write_text(yaml.safe_dump(protocol))
    return path


@pytest.fixture(scope='module')
def campaign(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('p15_baseline')
    protocol = _protocol(tmp)
    out = tmp / 'out'
    assert runner.main(['--protocol', str(protocol), '--out', str(out), '--root', str(ROOT)]) == 0
    return protocol, out


def _rows(out):
    return {row['run_id']: row for row in map(json.loads, (out / 'runs.jsonl').read_text().splitlines())}


def test_runner_rows_and_manifest(campaign):
    protocol, out = campaign
    rows = _rows(out)
    assert set(rows) == {'p6_joint_d05__s0__b2', 'p6_joint_d05__s0__b3'}
    for row in rows.values():
        assert set(runner.ROW_FIELDS) <= set(row)
    row = rows['p6_joint_d05__s0__b2']
    assert row['executable'] is True and row['status'] == 'FEASIBLE'
    assert row['solve_exit_code'] == 0 and row['verify_exit_code'] == 0
    assert type(row['makespan']) is int and row['curve'][-1]['makespan'] == row['makespan']
    assert row['first_valid_nominal_seconds'] == row['curve'][0]['nominal_seconds']
    assert type(row['peak_rss_kib']) is int and row['peak_rss_kib'] > 0
    assert row['plan_sha256'] == _sha(out / 'work' / row['run_id'] / 'plan.json')
    if row['best_bound'] is not None:
        assert row['gap'] == pytest.approx((row['makespan'] - row['best_bound']) / row['makespan'])
    assert row['routing_seconds'] == 1.0 and row['max_iterations'] == 2 and row['bound_seconds'] == 1.0
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['runs_sha256'] == _sha(out / 'runs.jsonl')
    assert manifest['protocol_sha256'] == _sha(protocol)
    assert 'tools/p15_baseline/run.py' in manifest['command']
    assert manifest['ortools_version'] and manifest['started'] and manifest['finished']


def test_unreachable_wall_cap_is_timeout(campaign):
    _, out = campaign
    row = _rows(out)['p6_joint_d05__s0__b3']
    assert row['status'] == 'TIMEOUT' and row['executable'] is False
    assert row['makespan'] is None and row['gap'] is None and row['plan_sha256'] is None
    assert row['solve_exit_code'] is None


def test_resume_skips_complete_and_reruns_incomplete(campaign, tmp_path):
    protocol, out = campaign
    copy = tmp_path / 'out'
    shutil.copytree(out, copy)
    complete = copy / 'runs' / 'p6_joint_d05__s0__b2.json'
    incomplete = copy / 'runs' / 'p6_joint_d05__s0__b3.json'
    before = complete.stat().st_mtime_ns, complete.read_text()
    incomplete.write_text('{"run_id": "p6_joint_d05__s0__b3"')  # truncated write
    assert runner.main(['--protocol', str(protocol), '--out', str(copy), '--root', str(ROOT)]) == 0
    assert (complete.stat().st_mtime_ns, complete.read_text()) == before
    assert runner.row_complete(incomplete)
    manifest = json.loads((copy / 'manifest.json').read_text())
    assert manifest['executed_runs'] == 1 and manifest['rows'] == 2
    assert manifest['runs_sha256'] == _sha(copy / 'runs.jsonl')
