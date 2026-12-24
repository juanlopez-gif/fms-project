"""P15-T09a: frozen protocol of the compact reference (spatial-reference) and the runner changes it needs.

(a) experiments/p15_reference.yaml loads through the runner and asks for exactly what the baseline asks for
    (instances with path, content_hash and order; seeds; user budgets 30/300/1800), with per-budget
    routing_seconds + solver_seconds <= W, wall_cap_seconds >= W and processes x memory_cap_mb <= 10240;
(b) the `fms solve` command built for spatial-reference carries no --max-iterations / --bound-seconds (the row
    keeps them null) while the one for spatial-portfolio (baseline) still carries both;
(c) the process-group memory watch kills a child that goes over the cap, and a run whose `fms solve` goes over
    memory_cap_mb ends with status MEMOUT, executable false and the extra fields solver_seconds / memory_cap_mb,
    with the solver_seconds written into the variant's solver_config.max_time_seconds.
"""
import importlib.util
import json
import sys
from pathlib import Path

import yaml
from fms.domain.schemas import load_instance

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / 'experiments/p15_reference.yaml'
BASELINE = ROOT / 'experiments/p15_baseline.yaml'
TOOL = ROOT / 'tools/p15_baseline/run.py'
_spec = importlib.util.spec_from_file_location('p15_reference_run', TOOL)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)

TINY = 'instances/tiny/p6_joint_d05.json'
HOG = 'import time\nblock = bytearray(%d)\nfor i in range(0, len(block), 4096):\n    block[i] = 1\ntime.sleep(60)\n'


def test_reference_protocol_matches_baseline_order():
    protocol = runner.load_protocol(PROTOCOL)
    baseline = yaml.safe_load(BASELINE.read_text())
    assert protocol['method']['profile'] == 'spatial-reference'
    assert [(e['path'], e['content_hash']) for e in protocol['instances']] == \
        [(e['path'], e['content_hash']) for e in baseline['instances']]
    assert protocol['seeds'] == baseline['seeds']
    assert [b['wall_seconds'] for b in protocol['budgets']] == [b['wall_seconds'] for b in baseline['budgets']] \
        == [30, 300, 1800]
    for budget in protocol['budgets']:
        assert budget['routing_seconds'] > 0 and budget['solver_seconds'] > 0
        assert budget['routing_seconds'] + budget['solver_seconds'] <= budget['wall_seconds']
        assert budget['wall_cap_seconds'] >= budget['wall_seconds']
    assert 1 <= protocol['processes'] <= 8
    assert protocol['processes'] * protocol['memory_cap_mb'] <= 10240
    for entry in protocol['instances']:
        assert load_instance(ROOT / entry['path']).content_hash() == entry['content_hash'], entry['path']
    cost = protocol['cost']
    assert cost['runs'] == 72
    worst = sum(b['wall_cap_seconds'] for b in protocol['budgets']) * 24 / protocol['processes']
    assert worst <= cost['worst_case_seconds'] <= 86400
    assert cost['estimated_total_seconds'] <= cost['worst_case_seconds']


def test_spatial_reference_command_has_no_iteration_limits(tmp_path):
    reference = runner.load_protocol(PROTOCOL)
    budget = reference['budgets'][0]
    args, iterations, bound = runner.solve_arguments(reference['method'], budget, 30.0, tmp_path / 'i.json',
                                                     tmp_path / 'w')
    assert args[:3] == ['solve', '--profile', 'spatial-reference']
    assert '--max-iterations' not in args and '--bound-seconds' not in args
    assert args[args.index('--routing-seconds') + 1] == repr(float(budget['routing_seconds']))
    assert iterations is None and bound is None
    baseline = runner.load_protocol(BASELINE)
    budget = baseline['budgets'][0]
    args, iterations, bound = runner.solve_arguments(baseline['method'], budget, 16.0, tmp_path / 'i.json',
                                                     tmp_path / 'w')
    assert args[args.index('--max-iterations') + 1] == str(budget['max_iterations'])
    assert args[args.index('--bound-seconds') + 1] == repr(float(min(budget['bound_seconds_max'], 16.0)))
    assert args[args.index('--portfolio-strategy') + 1] == 'portfolio'
    assert iterations == budget['max_iterations'] and bound == min(budget['bound_seconds_max'], 16.0)


def test_memory_watch_kills_group(tmp_path):
    memory = {}
    code, wall, peak, _ = runner._run_measured([sys.executable, '-c', HOG % (300 << 20)], tmp_path, None,
                                               tmp_path / 'hog.log', 50.0, 100 * 1024, memory)
    assert code is None and memory['hit'] is True
    assert memory['peak_group_kib'] > 100 * 1024 and wall < 50.0
    memory = {}
    code, _, _, _ = runner._run_measured([sys.executable, '-c', 'print(1)'], tmp_path, None, tmp_path / 'ok.log',
                                         50.0, 100 * 1024, memory)
    assert code == 0 and memory['hit'] is False


def test_run_over_memory_cap_is_memout(tmp_path):
    """A fake `fms` (first on the subprocess PYTHONPATH) that reserves memory past memory_cap_mb: MEMOUT."""
    fake = tmp_path / 'tree'
    (fake / 'src/fms').mkdir(parents=True)
    (fake / 'src/fms/__init__.py').write_text('')
    (fake / 'src/fms/cli.py').write_text(HOG % (400 << 20))
    (fake / Path(TINY).parent).mkdir(parents=True)
    (fake / TINY).write_bytes((ROOT / TINY).read_bytes())
    instance = load_instance(ROOT / TINY)
    protocol = dict(
        schema_version='1', protocol_id='test', method=dict(profile='spatial-reference', stage_profile=True),
        instances=[dict(path=TINY, content_hash=instance.content_hash())], seeds=[0],
        budgets=[dict(wall_seconds=30, routing_seconds=15.0, solver_seconds=7.5, wall_cap_seconds=60)],
        processes=1, memory_cap_mb=100, solver_workers=1)
    path = tmp_path / 'protocol.yaml'
    path.write_text(yaml.safe_dump(protocol))
    out = tmp_path / 'out'
    assert runner.main(['--protocol', str(path), '--out', str(out), '--root', str(fake)]) == 0
    rows = [json.loads(line) for line in (out / 'runs.jsonl').read_text().splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert row['status'] == 'MEMOUT' and row['solve_status'] == 'MEMOUT'
    assert row['executable'] is False and row['makespan'] is None and row['verify_exit_code'] is None
    assert row['max_iterations'] is None and row['bound_seconds'] is None
    assert row['solver_seconds'] == 7.5 and row['memory_cap_mb'] == 100
    assert row['peak_group_rss_kib'] > 100 * 1024 and row['wall_seconds'] < 60
    assert all(field in row for field in runner.ROW_FIELDS)
    variant = json.loads((out / 'instances' / 'p6_joint_d05__s0__b30.json').read_text())
    assert variant['solver_config'] == dict(max_time_seconds=7.5, workers=1, random_seed=0)
    log = (out / 'logs' / f'{row["run_id"]}.solve.log')
    assert log.is_file()


def test_baseline_rows_keep_their_fields():
    """The baseline protocol (no memory_cap_mb, no solver_seconds) is not an extended protocol."""
    baseline = runner.load_protocol(BASELINE)
    assert not runner._is_extended(baseline)
    assert runner._is_extended(runner.load_protocol(PROTOCOL))
    assert runner.accepts_iteration_limits('spatial-portfolio')
    assert not runner.accepts_iteration_limits('spatial-reference')
