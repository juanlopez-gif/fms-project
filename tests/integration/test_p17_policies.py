"""P17-T06a: protocolo congelado de la campaña de políticas (experiments/p17_policies.yaml) y su runner
(tools/p17_policies/run.py): diseño, determinismo de una unidad y equivalencia de S1 por defecto con run_strategy."""
import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from fms.cli import main, load_instance
from fms.simulation.strategies import run_strategy

ROOT = Path(__file__).resolve().parents[2]
TINY = 'instances/tiny/parallel_two_jobs_d05.json'
FROZEN = {
    'S1_oldest_nearest': dict(strategy='S1', pick_policy='oldest_request', vehicle_policy='nearest_free'),
    'S1_oldest_earliest': dict(strategy='S1', pick_policy='oldest_request', vehicle_policy='earliest_completion'),
    'S1_blocking_nearest': dict(strategy='S1', pick_policy='blocking_buffer_first', vehicle_policy='nearest_free'),
    'S1_blocking_earliest': dict(strategy='S1', pick_policy='blocking_buffer_first',
                                 vehicle_policy='earliest_completion'),
    'S0': dict(strategy='S0'),
    'S2': dict(strategy='S2'),
    'S3_event': dict(strategy='S3', replan=dict(trigger='event', threshold=3, decision_ticks=5)),
    'S3_periodic': dict(strategy='S3', replan=dict(trigger='periodic', period=25, decision_ticks=5)),
}


def _runner():
    spec = importlib.util.spec_from_file_location('p17_policies_run', ROOT / 'tools/p17_policies/run.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _protocol():
    return yaml.safe_load((ROOT / 'experiments/p17_policies.yaml').read_text())


def _conf(protocol, cid):
    return next(c for c in protocol['configurations'] if c['id'] == cid)


@pytest.fixture(scope='module')
def tiny(tmp_path_factory):
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / TINY), '--out', str(out)]) == 0
    return load_instance(ROOT / TINY), json.loads((out / 'plan.json').read_text())


def test_protocol_matches_frozen_design():
    p = _protocol()
    base = yaml.safe_load((ROOT / 'experiments/p15_baseline.yaml').read_text())
    p14 = yaml.safe_load((ROOT / 'experiments/p14_campaign_simulation.yaml').read_text())
    assert p['protocol_id'] == 'p17_policies' and p['frozen_on'] and p['base_commit']
    assert p['instances'] == base['instances']
    assert 'instances/stress/two_alviks_high_load.yaml' in [i['path'] for i in p['instances']]
    assert p['realization_seeds'] == list(range(10))
    assert [x['id'] for x in p['perturbations']] == ['nominal', 'delay_low', 'delay_high']
    p14p = {x['id']: x['config'] for x in p14['simulation']['perturbations']}
    for x in p['perturbations'][1:]:
        assert x['config'] == p14p[x['id']]
    nominal = p['perturbations'][0]['config'] or {}
    assert all((nominal.get(k) or {}).get('maximum', 0) == 0 for k in ('process', 'handling', 'transport'))
    assert p['nominal_plan'] == dict(profile='spatial-portfolio', portfolio_strategy='portfolio')
    assert type(p['timeout_seconds']) is int and 60 <= p['timeout_seconds'] <= 3600
    assert {c['id']: {k: v for k, v in c.items() if k != 'id'} for c in p['configurations']} == FROZEN
    assert [c['id'] for c in p['configurations']] == list(FROZEN)
    a = p['analysis']
    assert len(a['pairing'].split()) >= 10
    assert {'makespan', 'dock_wait', 'machine_blocked', 'empty_trips', 'mission_changes', 'decision_time'} <= set(
        a['metrics'])
    es = a['effect_size']
    assert 0 < es['confidence'] < 1 and es['resamples'] >= 1000 and type(es['rng_seed']) is int
    for h in ('H17-1', 'H17-2', 'H17-3'):
        rule = a['hypotheses'][h]
        assert len(rule.split()) >= 10 and all(v in rule for v in ('POSITIVE', 'NEGATIVE', 'INCONCLUSIVE'))
    c = p['cost']
    assert c['runs'] == 1344 == len(p['instances']) * (1 + 2 * len(p['realization_seeds'])) * len(FROZEN)
    assert c['worst_case_seconds'] >= c['estimated_total_seconds'] > 0
    assert 1 <= c['processes'] <= 6 and c['processes'] * c['peak_memory_mb_per_process'] <= 10240
    run = _runner()
    assert len(run.design_units(p)) == 1344
    pilot = run.design_units(p, pilot=True)
    assert len(pilot) == 32 and {u['instance'] for u in pilot} == set(run.PILOT_INSTANCES)
    assert {(u['perturbation'], u['realization_seed']) for u in pilot} == set(run.PILOT_REALIZATIONS)


def test_unit_deterministic(tiny):
    instance, plan = tiny
    p, run = _protocol(), _runner()
    high = next(x for x in p['perturbations'] if x['id'] == 'delay_high')
    for cid in ('S3_event', 'S1_blocking_earliest'):
        conf, config = _conf(p, cid), run.unit_config(high, 0)
        first = run.execute_unit(instance, deepcopy(plan), conf, deepcopy(config))[1]
        second = run.execute_unit(instance, deepcopy(plan), conf, deepcopy(config))[1]
        assert first['run_digest'] == second['run_digest']
        assert first['operation_metrics'] == second['operation_metrics'] is not None
        assert first['status'] == second['status'] and first['executable'] == second['executable']
        if first['executable']:
            assert first['verify_exit_code'] == 0 and first['complete'] and type(first['makespan']) is int
        if cid == 'S3_event':
            assert first['replan_config']['threshold'] == 3 and first['replan_config']['decision_ticks'] == 5
        else:
            assert (first['policies']['pick']['name'], first['policies']['vehicle']['name']) == (
                'blocking_buffer_first', 'earliest_completion')


def test_s1_default_unit_matches_run_strategy(tiny):
    instance, plan = tiny
    p, run = _protocol(), _runner()
    high = next(x for x in p['perturbations'] if x['id'] == 'delay_high')
    config = run.unit_config(high, 0)
    receipt, fields = run.execute_unit(instance, deepcopy(plan), _conf(p, 'S1_oldest_nearest'), deepcopy(config))
    ref = json.loads(json.dumps(run_strategy(instance, deepcopy(plan), deepcopy(config), 'S1')))
    assert receipt['status'] == ref['status'] == fields['status']
    assert receipt['actual_trace']['events'] == ref['actual_trace']['events']
    assert receipt['strategy_metrics'] == ref['strategy_metrics']
    assert fields['run_digest'] == run.run_digest(ref)
