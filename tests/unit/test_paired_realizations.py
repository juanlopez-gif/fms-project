"""P13-T07a: paired seeded realizations across strategies (realization_key='job_sequence').

The expected draw events are computed here from the traces (own helper), never with the
simulator's ordinal code.
"""
import hashlib
import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest
from fms.cli import load_instance, main
from fms.simulation.controller import run
from fms.simulation.perturbations import PerturbationConfig, duration_delay
from fms.simulation.plan_execution import run_plan
from fms.validation.history import HistoryViolation
from fms.validation.perturbations import expected_delay, replay_prefix, verify_checkpoint, verify_execution
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
BASE = dict(seed=17, process=dict(distribution='uniform', minimum=1, maximum=3))
PAIRED = dict(BASE, realization_key='job_sequence')
MOVES = {'MOVE', 'EMPTY_MOVE'}


def category(kind):
    return 'transport' if kind in MOVES else 'process' if kind == 'PROCESS' else 'handling'


def formula(cfg, kind, event):
    rule = cfg.get(category(kind), {}) or {}
    lo, hi = rule.get('minimum', 0), rule.get('maximum', 0)
    return lo + int(hashlib.sha256(f"{cfg.get('seed', 0)}:{category(kind)}:{event}".encode()).hexdigest(), 16) % (hi - lo + 1)


def keyed_events(events):
    """{action_id: 'job|vehicle/<id>/<type>/<k>'} from START events in trace order."""
    seen, out = {}, {}
    for ev in events:
        if ev['type'] != 'START':
            continue
        a = ev['action']
        owner = f"job/{a['job_id']}" if a.get('job_id') is not None else f"vehicle/{a['vehicle_id']}"
        k = seen.get((owner, a['type']), 0); seen[(owner, a['type'])] = k + 1
        out[a['id']] = f"{owner}/{a['type']}/{k}"
    return out


def ticks(value, unit):
    q = Fraction(str(value)) / Fraction(str(unit))
    return -((-q.numerator) // q.denominator)


def nominal(instance, a):
    """Nominal duration (ticks) of a PROCESS or arm service."""
    unit = instance.time_unit.seconds_per_tick
    if a['type'] == 'PROCESS':
        job = next(j for j in instance.jobs if j.id == a['job_id'])
        op = next(o for o in job.operations if o.id == a['operation_id'])
        return ticks(next(x.duration for x in op.alternatives if x.machine_id == a['machine_id']), unit)
    arm = next(r for r in instance.arms if r.id == next(x['id'] for x in a['resources'] if x['kind'] == 'arm'))
    return ticks(arm.service_duration, unit)


def realized(events):
    """{action_id: (action, realized duration)} of completed actions."""
    starts = {e['action']['id']: e for e in events if e['type'] == 'START'}
    return {e['action']['id']: (starts[e['action']['id']]['action'], e['timestamp'] - starts[e['action']['id']]['timestamp'])
            for e in events if e['type'] == 'END'}


@pytest.fixture(scope='module')
def scenario(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('paired')
    data = json.loads((ROOT / 'instances/tiny/mission_interleaving_d05.json').read_text()); data['horizon'] = 300
    (tmp / 'mi300.json').write_text(json.dumps(data))
    instance = load_instance(tmp / 'mi300.json')
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(tmp / 'mi300.json'), '--out', str(tmp / 'solve')]) == 0
    plan = json.loads((tmp / 'solve/plan.json').read_text())
    greedy = run(instance, PAIRED, max_seconds=30, code_snapshot=plan['code_snapshot'])
    assert greedy['status'] == 'FEASIBLE' and greedy['executable'], greedy.get('diagnostics')
    return instance, plan, greedy


def test_default_realization_unchanged():
    default = PerturbationConfig.model_validate(BASE)
    explicit = PerturbationConfig.model_validate(dict(BASE, realization_key='action'))
    dump = default.model_dump(mode='json')
    assert 'realization_key' not in dump
    assert explicit.model_dump(mode='json') == dump and digest(explicit) == digest(default)
    assert digest(default) == digest(PerturbationConfig.model_validate(json.loads(json.dumps(dump))))
    wide = dict(seed=3, process=dict(distribution='uniform', minimum=0, maximum=40),
                handling=dict(distribution='uniform', minimum=0, maximum=40),
                transport=dict(distribution='uniform', minimum=0, maximum=40))
    for kind in ('PROCESS', 'D', 'C_source', 'MOVE', 'EMPTY_MOVE'):
        for aid in ('policy/3', 'J1/op/0', 'action:[x]'):
            a = dict(id=aid, type=kind, job_id=None if kind == 'EMPTY_MOVE' else 'J1', vehicle_id='AMR0')
            assert duration_delay(wide, a) == duration_delay(wide, a, 7) == formula(wide, kind, aid)
            assert expected_delay(wide, kind, aid) == (0 if kind in MOVES else formula(wide, kind, aid))
    with pytest.raises(ValueError):
        duration_delay(dict(wide, realization_key='job_sequence'), dict(id='x', type='PROCESS', job_id='J1'))


def test_job_sequence_pairs_plan_and_greedy(scenario):
    instance, plan, greedy = scenario
    plan_run = run_plan(instance, plan, PAIRED)
    s0 = plan_run['actual_trace']['events']; s1 = greedy['bundle']['trace']['events']
    k0, k1 = keyed_events(s0), keyed_events(s1)
    by_event1 = {ev: aid for aid, ev in k1.items()}
    shared = [(aid, ev) for aid, ev in k0.items() if ev in by_event1]
    assert len(shared) >= 3 and any(aid != by_event1[ev] for aid, ev in shared)
    r0, r1 = realized(s0), realized(s1)
    compared = 0
    for aid, ev in shared:
        other = by_event1[ev]
        if aid in r0 and other in r1 and r0[aid][0]['type'] not in MOVES:
            (a0, d0), (a1, d1) = r0[aid], r1[other]
            assert d0 - nominal(instance, a0) == d1 - nominal(instance, a1) == formula(PAIRED, a0['type'], ev)
            compared += a0['type'] == 'PROCESS' and d0 > nominal(instance, a0)
    assert compared >= 1  # at least one delayed PROCESS paired across strategies
    # The greedy metrics sum the same keyed draws.
    acts = greedy['bundle']['physical_actions']
    assert greedy['metrics']['process_delay'] == sum(formula(PAIRED, a['type'], k1[a['id']]) for a in acts if a['type'] == 'PROCESS')
    assert greedy['metrics']['handling_delay'] == sum(
        formula(PAIRED, a['type'], k1[a['id']]) for a in acts if category(a['type']) == 'handling')


def test_validator_rejects_wrong_realization_key(scenario):
    instance, _, greedy = scenario
    bundle = greedy['bundle']
    assert verify_execution(instance, bundle)['executable'] is True
    for change in ('drop', 'action'):
        tampered = deepcopy(bundle)
        if change == 'drop':
            tampered['config'].pop('realization_key')
        else:
            tampered['config']['realization_key'] = 'action'
        tampered['config_hash'] = digest(tampered['config'])
        for cp in tampered['checkpoints']:
            cp['config'] = tampered['config']
        assert verify_execution(instance, tampered)['executable'] is False
        # The independent replay itself rejects the durations under the wrong key.
        with pytest.raises(HistoryViolation) as exc:
            replay_prefix(instance, bundle['trace'], tampered['config'])
        assert exc.value.diagnostic['code'] == 'DURATION'
    replay_prefix(instance, bundle['trace'], bundle['config'])
    # A default-key execution relabelled as job_sequence is rejected as well.
    default = run(instance, BASE, max_seconds=30, code_snapshot=bundle['trace']['code_snapshot'])
    assert default['executable']
    relabelled = deepcopy(default['bundle']); relabelled['config']['realization_key'] = 'job_sequence'
    relabelled['config_hash'] = digest(relabelled['config'])
    assert verify_execution(instance, relabelled)['executable'] is False
    with pytest.raises(HistoryViolation):
        replay_prefix(instance, default['bundle']['trace'], relabelled['config'])


def test_checkpoint_resume_with_job_sequence(scenario):
    instance, _, greedy = scenario
    full = greedy['actual_trace']['events']
    middle = [c for c in greedy['checkpoints'] if 0 < len(c['trace']['events']) < len(full)
              and any(a['type'] == 'PROCESS' for a in c['state']['active'].values())]
    assert middle
    cp = middle[len(middle) // 2]
    assert cp['config']['realization_key'] == 'job_sequence'
    assert verify_checkpoint(instance, cp)['valid']
    resumed = run(instance, checkpoint=deepcopy(cp), max_seconds=30)
    assert resumed['status'] == 'FEASIBLE' and resumed['executable'], resumed.get('diagnostics')
    assert resumed['actual_trace']['events'] == full
    assert resumed['bundle']['physical_actions'] == greedy['bundle']['physical_actions']
    for key in ('process_delay', 'handling_delay', 'makespan'):
        assert resumed['metrics'][key] == greedy['metrics'][key]
    assert verify_execution(instance, resumed['bundle'])['executable'] is True


def test_job_sequence_ordinal_multi_operation(tmp_path):
    """P13-T07c (P13-T07a-NF1): J1 of route_templates has two operations, so its services and
    its PROCESS repeat (ordinal >= 1). A validator that keys every draw with ordinal 0 must fail
    here: the realized delays are checked against the draw with the true ordinal and at least
    one of them differs from the draw with ordinal 0."""
    data = json.loads((ROOT / 'instances/benchmarks/route_templates_d05.json').read_text()); data['horizon'] = 700
    (tmp_path / 'rt700.json').write_text(json.dumps(data))
    instance = load_instance(tmp_path / 'rt700.json')
    wide = dict(distribution='uniform', minimum=1, maximum=9)
    cfg = dict(seed=17, process=wide, handling=wide, realization_key='job_sequence')
    result = run(instance, cfg, max_seconds=30)
    assert result['status'] == 'FEASIBLE' and result['executable'], result.get('diagnostics')
    assert verify_execution(instance, result['bundle'])['executable'] is True
    events = result['bundle']['trace']['events']
    keyed = keyed_events(events)
    repeated = discriminant = 0
    for aid, (a, duration) in realized(events).items():
        if a['type'] in MOVES:
            continue
        event = keyed[aid]
        owner, ordinal = event.rsplit('/', 1)
        draw = formula(cfg, a['type'], event)
        assert duration - nominal(instance, a) == draw, (aid, event)
        if int(ordinal) >= 1:
            repeated += 1
            discriminant += draw != formula(cfg, a['type'], owner + '/0')
    assert repeated >= 1 and discriminant >= 1
