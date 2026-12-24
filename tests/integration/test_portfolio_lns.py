"""P15-T06b: large neighbourhood search (spatial-portfolio, policy 'lns')."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.routing import decomposed, lns, portfolio
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import plan_digest

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell_d05.yaml'
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'


def _lns_attempts(plan):
    return [r for r in plan.metadata['search_attempts'] if str(r.get('stage', '')).startswith('lns_')]


@pytest.fixture(scope='module')
def serial_case():
    instance = load_instance(CELL)
    serial = decomposed.solve(instance, root=ROOT, max_seconds=10)
    assert serial.status == 'FEASIBLE'
    plan = portfolio.solve(instance, root=ROOT, max_seconds=20, warm_start=serial.model_dump(mode='json'),
                           policy='lns')
    return instance, serial, plan


def test_lns_strictly_improves_a_worse_validated_start(serial_case):
    instance, serial, plan = serial_case
    assert verify_bundle(instance, serial)['report']['executable']
    assert plan.status == 'FEASIBLE' and plan.objective < serial.objective
    history = plan.metadata['incumbent_history']
    assert history[0]['stage'] == 'explicit_warm_start' and history[0]['objective'] == serial.objective
    assert all(row['stage'].startswith('lns_') for row in history[1:])
    attempts = _lns_attempts(plan)
    assert attempts and all(row.get('neighborhood') in lns.KINDS for row in attempts)
    assert len({row['neighborhood'] for row in attempts}) >= 2


def test_lns_incumbents_are_validated_and_final_plan_replays(serial_case):
    instance, _, plan = serial_case
    history = plan.metadata['incumbent_history']
    objectives = [row['objective'] for row in history]
    assert objectives == sorted(objectives, reverse=True) and objectives[-1] == plan.objective
    retained = [row for row in _lns_attempts(plan) if row.get('retained')]
    assert len(retained) == len(history) - 1
    assert all(row['validation'] == 'SPATIOTEMPORAL_VALIDATED' for row in retained)
    assert verify_bundle(instance, plan)['report']['executable']


def test_lns_never_worsens_a_good_warm_start():
    instance = load_instance(PORTABLE)
    good = portfolio.solve(instance, root=ROOT, max_seconds=10)
    plan = portfolio.solve(instance, root=ROOT, max_seconds=10, warm_start=good.model_dump(mode='json'), policy='lns')
    assert plan.objective <= good.objective
    assert _lns_attempts(plan)
    assert verify_bundle(instance, plan)['report']['executable']


def test_neighborhoods_are_seeded_and_cover_several_kinds(serial_case):
    _, serial, _ = serial_case
    from random import Random
    first, second = lns.neighborhoods(serial, Random(7)), lns.neighborhoods(serial, Random(7))
    assert first == second
    assert {kind for kind, _, _ in first} == set(lns.KINDS)
    assert all(jobs and list(jobs) == sorted(set(jobs)) for _, _, jobs in first)


def _solve(args, out, hashseed):
    env = dict(os.environ, PYTHONHASHSEED=str(hashseed), PYTHONPATH=str(ROOT / 'src'))
    subprocess.run([sys.executable, '-m', 'fms.cli', 'solve', *args, '--out', str(out)], cwd=out.parent, env=env,
                   capture_output=True, text=True, check=True)
    return json.loads((out / 'plan.json').read_text())


def test_lns_plan_hash_equal_across_processes(tmp_path):
    _solve(['--profile', 'spatial-decomposed', '--instance', str(CELL), '--routing-seconds', '10'],
           tmp_path / 'serial', 0)
    args = ['--profile', 'spatial-portfolio', '--portfolio-strategy', 'lns', '--instance', str(CELL),
            '--warm-start', str(tmp_path / 'serial' / 'plan.json'), '--routing-seconds', '20']
    a = _solve(args, tmp_path / 'a', 0)
    b = _solve(args, tmp_path / 'b', 1)
    assert plan_digest(a) == plan_digest(b)
    assert json.loads((tmp_path / 'a' / 'spatial_report.json').read_text())['plan_hash'] == plan_digest(a)
