"""Pruebas de tools/p17_policies/analyze.py con un manifiesto sintético (P17-T06c)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'tools' / 'p17_policies' / 'analyze.py'
CONFIGS = ['S1_oldest_nearest', 'S1_oldest_earliest', 'S1_blocking_nearest', 'S1_blocking_earliest',
           'S0', 'S2', 'S3_event', 'S3_periodic']
INST = 'instances/synthetic/a.yaml'


def _row(pert, seed, conf, makespan, blocked=0, executable=True, status=None):
    om = None
    if executable:
        om = {'dock_wait': {'total': 1}, 'machine_blocked': {'total': blocked},
              'empty_trips': {'time': 2}, 'mission_changes': None, 'decision_time': {'ticks': 0}}
    return {'instance': INST, 'perturbation': pert, 'realization_seed': seed, 'configuration': conf,
            'status': status or ('FEASIBLE' if executable else 'DEADLOCK'), 'executable': executable,
            'complete': True, 'makespan': makespan if executable else None, 'operation_metrics': om,
            'error': None}


def _manifest(tmp_path, delta_blocked=None, name='m.json'):
    """delta_blocked(seed) -> machine_blocked de las configuraciones blocking (oldest = 10)."""
    rows = []
    for pert, seeds in (('nominal', [0]), ('delay_low', range(10)), ('delay_high', range(10))):
        for s in seeds:
            for c in CONFIGS:
                blocked = 10
                if 'blocking' in c and delta_blocked is not None:
                    blocked = 10 + delta_blocked(s)
                rows.append(_row(pert, s, c, 100 + s, blocked))
    man = {'commit': 'a' * 40, 'src_tree': 'b' * 40, 'protocol': 'p.yaml', 'protocol_sha256': 'c' * 64,
           'runner': 'run.py', 'runner_sha256': 'd' * 64, 'python': '3', 'ortools': '9', 'units': len(rows),
           'timeout_seconds': 1800, 'max_events': 10, 'instances': [{'path': INST}], 'rows': rows}
    p = tmp_path / name
    p.write_text(json.dumps(man), encoding='utf-8')
    return p


def _run(manifest, out):
    subprocess.run([sys.executable, str(SCRIPT), '--manifest', str(manifest), '--out', str(out)], check=True,
                   capture_output=True, text=True, timeout=55)


def _csv(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.reader(f))


def test_headers_and_differences(tmp_path):
    man = _manifest(tmp_path, delta_blocked=lambda s: -3)
    out = tmp_path / 'out'
    _run(man, out)
    counts = _csv(out / 'counts.csv')
    assert counts[0] == ['instance', 'configuration', 'runs', 'executable', 'complete', 'FEASIBLE', 'DEADLOCK',
                         'TIMEOUT', 'ERROR', 'UNKNOWN', 'NO_NOMINAL_PLAN', 'other']
    assert len(counts) == 9 and counts[1][:5] == [INST, 'S1_oldest_nearest', '21', '21', '21']
    pairs = _csv(out / 'pairs.csv')
    assert pairs[0] == ['comparison', 'instance', 'perturbation', 'realization_seed', 'a_configuration',
                        'b_configuration', 'a_status', 'b_status', 'both_executable', 'd_makespan',
                        'd_dock_wait', 'd_machine_blocked', 'd_empty_trips', 'd_mission_changes',
                        'd_decision_time']
    assert len(pairs) - 1 == 42 + 42 + 20
    first = pairs[1]
    assert first[:9] == ['H17-1', INST, 'nominal', '0', 'S1_oldest_nearest', 'S1_blocking_nearest', 'FEASIBLE',
                         'FEASIBLE', 'true']
    assert first[9:] == ['0', '0', '-3', '0', '', '0']  # mission_changes nulo: vacío
    eff = json.loads((out / 'effects.json').read_text(encoding='utf-8'))
    assert eff['comparisons']['H17-1']['metrics']['mission_changes']['median'] is None
    assert eff['comparisons']['H17-1']['metrics']['machine_blocked']['median'] == -3


def test_deterministic(tmp_path):
    man = _manifest(tmp_path, delta_blocked=lambda s: s - 4)
    _run(man, tmp_path / 'o1')
    _run(man, tmp_path / 'o2')
    for f in ('counts.csv', 'pairs.csv', 'effects.json', 'analysis.md'):
        assert (tmp_path / 'o1' / f).read_bytes() == (tmp_path / 'o2' / f).read_bytes()


def _verdict(tmp_path, fn, name):
    _run(_manifest(tmp_path, delta_blocked=fn, name=name + '.json'), tmp_path / name)
    eff = json.loads((tmp_path / name / 'effects.json').read_text(encoding='utf-8'))
    return eff['comparisons']['H17-1']['verdict']


def test_verdict_rule(tmp_path):
    assert _verdict(tmp_path, lambda s: -2, 'neg') == 'POSITIVE'
    assert _verdict(tmp_path, lambda s: 2, 'pos') == 'NEGATIVE'
    assert _verdict(tmp_path, lambda s: 0, 'zero') == 'INCONCLUSIVE'
    # menos de 10 pares executable: INCONCLUSIVE aunque el intervalo excluya 0
    man = _manifest(tmp_path, delta_blocked=lambda s: -2, name='few.json')
    data = json.loads(man.read_text(encoding='utf-8'))
    for r in data['rows']:
        if 'S1_blocking' in r['configuration'] and r['realization_seed'] >= 1:
            r.update(executable=False, status='DEADLOCK', makespan=None, operation_metrics=None)
    man.write_text(json.dumps(data), encoding='utf-8')
    _run(man, tmp_path / 'few')
    h1 = json.loads((tmp_path / 'few' / 'effects.json').read_text(encoding='utf-8'))['comparisons']['H17-1']
    assert h1['metrics']['machine_blocked']['n'] < 10
    assert h1['verdict'] == 'INCONCLUSIVE'
