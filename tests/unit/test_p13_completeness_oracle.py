"""P13-T09b: completeness oracle tools/p13_evaluation/completeness.py (D-04, amendment P13-T09).

Complete = FEASIBLE executable accepted again by verify_execution, or DEADLOCK whose saved certificate
the independent checker accepts again. Mutations: M1 (UNKNOWN/TIMEOUT counted as complete) and M4
(DEADLOCK counted without re-running the checker) must fail these tests.
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fms.cli import main
from fms.domain.schemas import Instance, load_instance

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/p13_evaluation/completeness.py'
_spec = importlib.util.spec_from_file_location('p13_completeness', TOOL)
completeness = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(completeness)

UNI = lambda a, b: {'distribution': 'uniform', 'minimum': a, 'maximum': b}
DELAY_LOW = dict(process=UNI(0, 2), handling=UNI(0, 1), transport=UNI(0, 1), seed=0, realization_key='job_sequence')
PORTABLE_PATH = ROOT / 'instances/perturbations/portable_cell_d05.json'
PORTABLE = json.loads(PORTABLE_PATH.read_text())


def copies(n):
    d = copy.deepcopy(PORTABLE)
    j = d['jobs'][0]
    d['jobs'] = [dict(copy.deepcopy(j), id=f'J{k}', operations=[dict(j['operations'][0], id=f'O{k}')]) for k in range(n)]
    d['horizon'] = PORTABLE['horizon'] * max(n, 1)
    return d


@pytest.fixture(scope='module')
def receipts(tmp_path_factory):
    """A FEASIBLE S0 receipt on portable_cell and a DEADLOCK S1 receipt (custody) on copies(4)."""
    from fms.simulation.controller import run
    from fms.simulation.strategies import run_strategy
    work = tmp_path_factory.mktemp('completeness')
    out = work / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(PORTABLE_PATH), '--out', str(out)]) == 0
    plan = json.loads((out / 'plan.json').read_text())
    ok = run_strategy(load_instance(PORTABLE_PATH), plan, copy.deepcopy(DELAY_LOW), 'S0')
    assert ok['status'] == 'FEASIBLE' and ok['executable']
    feasible = dict(status='FEASIBLE', executable=True, bundle=ok['bundle'])
    four_data = copies(4)
    four_path = work / 'four.json'
    four_path.write_text(json.dumps(four_data))
    res = run(Instance.model_validate(four_data), {}, max_seconds=10, code_snapshot='0' * 64)
    assert res['status'] == 'DEADLOCK'
    proof = next(d for d in reversed(res['diagnostics']) if isinstance(d, dict) and d.get('cycle'))
    deadlock = dict(status='DEADLOCK', executable=False, certificate=proof, checkpoint=res['checkpoint'])
    return work, four_path, feasible, deadlock


def _manifest(work, sub, four_path, rows):
    """rows: [(name, instance, strategy, manifest status, receipt body or None)]."""
    d = work / sub
    d.mkdir()
    runs = []
    for name, inst, strategy, status, body in rows:
        if body is not None:
            (d / (name + '.json')).write_text(json.dumps(body))
        runs.append(dict(instance=inst, profile='delay_low', strategy=strategy, seed=0, repeat=1, status=status,
                         receipt=name + '.json'))
    instances = {'portable_cell': dict(path='instances/perturbations/portable_cell_d05.json'), 'four': dict(path=str(four_path))}
    (d / 'manifest.json').write_text(json.dumps(dict(instances=instances, runs=runs)))
    return d


def _verdicts(d):
    return {r['receipt']: r for r in completeness.evaluate(str(d), root=str(ROOT))}


def test_feasible_and_certified_deadlock_are_complete(receipts):
    work, four, feasible, deadlock = receipts
    d = _manifest(work, 'good', four, [('feasible', 'portable_cell', 'S0', 'FEASIBLE', feasible),
                                       ('deadlock', 'four', 'S1', 'DEADLOCK', deadlock)])
    got = _verdicts(d)
    assert got['feasible.json']['complete'] is True and got['deadlock.json']['complete'] is True
    for r in got.values():
        assert {'instance', 'profile', 'strategy', 'seed', 'repeat', 'receipt', 'complete', 'reason'} <= set(r)


def test_M1_unknown_and_timeout_are_not_complete(receipts):
    work, four, feasible, deadlock = receipts
    rows = [(f'M1_{s}', 'four', 'S1', s, dict(deadlock, status=s))
            for s in ('UNKNOWN', 'TIMEOUT', 'INFEASIBLE', 'SAFE_STOP', 'SAFE_STOP_FAILED', 'INVALID')]
    # The manifest says FEASIBLE / DEADLOCK but the saved receipt says UNKNOWN: the receipt decides.
    rows += [('M1_lie_feasible', 'portable_cell', 'S0', 'FEASIBLE', dict(feasible, status='UNKNOWN')),
             ('M1_lie_deadlock', 'four', 'S1', 'DEADLOCK', dict(deadlock, status='TIMEOUT'))]
    got = _verdicts(_manifest(work, 'm1', four, rows))
    assert all(r['complete'] is False for r in got.values()), got


def test_feasible_not_executable_or_tampered_is_not_complete(receipts):
    work, four, feasible, _ = receipts
    tampered = copy.deepcopy(feasible)
    tampered['bundle']['trace']['events'][-1]['timestamp'] += 1
    rows = [('not_exec', 'portable_cell', 'S0', 'FEASIBLE', dict(feasible, executable=False)),
            ('tampered', 'portable_cell', 'S0', 'FEASIBLE', tampered),
            ('no_bundle', 'portable_cell', 'S0', 'FEASIBLE', dict(status='FEASIBLE', executable=True)),
            ('missing', 'portable_cell', 'S0', 'FEASIBLE', None)]
    got = _verdicts(_manifest(work, 'feasible_bad', four, rows))
    assert all(r['complete'] is False for r in got.values()), got


def test_M4_deadlock_with_a_manipulated_certificate_is_not_complete(receipts):
    work, four, _, deadlock = receipts
    trimmed = copy.deepcopy(deadlock)
    trimmed['certificate']['closed_jobs'] = []
    forged = copy.deepcopy(deadlock)
    forged['certificate'] = dict(kind='order_wait', schema_version=1, tick=deadlock['checkpoint']['timestamp'],
                                 plan={}, plan_digest='0' * 64, completed=[], active=[], pending=[], witnesses={})
    rows = [('M4_trimmed', 'four', 'S1', 'DEADLOCK', trimmed), ('M4_forged', 'four', 'S1', 'DEADLOCK', forged),
            ('M4_no_certificate', 'four', 'S1', 'DEADLOCK', dict(deadlock, certificate=None))]
    got = _verdicts(_manifest(work, 'm4', four, rows))
    assert all(r['complete'] is False for r in got.values()), got


def test_M4_the_checker_is_always_run_again(receipts, monkeypatch):
    """A DEADLOCK is complete only through the checker's verdict on what was saved."""
    import fms.validation.order_deadlock as checker
    work, four, _, deadlock = receipts
    calls = []

    def refuse(instance, certificate, checkpoint):
        calls.append(certificate)
        return dict(valid=False, diagnostics=[dict(code='REFUSED', detail='test')])
    monkeypatch.setattr(checker, 'verify_custody_deadlock', refuse)
    complete, _ = completeness.run_verdict(Instance.model_validate(copies(4)), dict(status='DEADLOCK'), deadlock)
    assert complete is False and len(calls) == 1


def _cli(d):
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    return subprocess.run([sys.executable, str(TOOL), str(d), '--root', str(ROOT)], env=env,
                          capture_output=True, text=True, timeout=600)


def test_cli_exit_codes(receipts, tmp_path):
    work, four, feasible, deadlock = receipts
    good = _manifest(work, 'cli_good', four, [('feasible', 'portable_cell', 'S0', 'FEASIBLE', feasible),
                                              ('deadlock', 'four', 'S1', 'DEADLOCK', deadlock)])
    p = _cli(good)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1] == 'COMPLETENESS PASS 2/2'
    bad = _manifest(work, 'cli_bad', four, [('feasible', 'portable_cell', 'S0', 'FEASIBLE', feasible),
                                            ('M1_UNKNOWN', 'four', 'S1', 'DEADLOCK', dict(deadlock, status='UNKNOWN'))])
    p = _cli(bad)
    assert p.returncode == 1 and p.stdout.strip().splitlines()[-1] == 'COMPLETENESS FAIL 1/2', p.stdout + p.stderr
    p = _cli(tmp_path)  # no manifest
    assert p.returncode == 2, p.stdout + p.stderr
    (tmp_path / 'manifest.json').write_text('{not json')
    assert _cli(tmp_path).returncode == 2
    empty = tmp_path / 'empty'
    empty.mkdir()
    (empty / 'manifest.json').write_text(json.dumps(dict(instances={}, runs=[])))
    assert _cli(empty).returncode == 1
