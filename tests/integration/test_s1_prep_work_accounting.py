"""P17-T09e: S1 action preparation counts in the deterministic work clock (PREP_WORK_UNITS_PER_EVENT)."""
import os

import yaml

from fms.cli import load_instance
from fms.experiments.local import PREP_WORK_UNITS_PER_EVENT
from fms.simulation.controller import run
from fms.simulation.strategies import S1_WORK_BUDGET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _run(work_budget, max_seconds=10.):
    proto = yaml.safe_load(open(os.path.join(ROOT, 'experiments/p17_policies.yaml'), encoding='utf-8'))
    pert = {p['id']: p for p in proto['perturbations']}['nominal']
    config = dict(pert.get('config') or {}, seed=0)
    inst = load_instance(os.path.join(ROOT, 'instances/tiny/p2_competing.yaml'))
    return run(inst, config, max_seconds=max_seconds, max_events=100000, code_snapshot=None, work_budget=work_budget,
               pick_policy='blocking_buffer_first', vehicle_policy='earliest_completion')


def test_rule_constant():
    assert PREP_WORK_UNITS_PER_EVENT == 20


def test_prep_counts_far_from_limit():
    r = _run(S1_WORK_BUDGET)
    assert r['status'] == 'FEASIBLE'
    assert r['budget']['used'] >= 892 + PREP_WORK_UNITS_PER_EVENT * 32


def test_cap_gives_timeout_without_exception_and_is_deterministic():
    a, b = _run(1092), _run(1092)
    assert a['status'] == 'TIMEOUT'
    assert a['budget']['used'] <= 1092
    assert a['budget']['used'] == b['budget']['used']
    assert a['actual_trace']['events'] == b['actual_trace']['events']


def test_no_charge_without_work_budget():
    a = _run(None, max_seconds=120.)
    b = _run(S1_WORK_BUDGET)
    assert a['status'] == 'FEASIBLE'
    assert 'used' not in a['budget']
    assert a['budget'].get('type') != 'deterministic'
    assert a['actual_trace']['events'] == b['actual_trace']['events']
