"""Intermediate retained footprints defer only completed-lot parking obligations."""
from copy import deepcopy
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.simulation.controller import run
from fms.validation.perturbations import verify_checkpoint, verify_execution
from fms.validation.spatial import verify

ROOT = Path(__file__).resolve().parents[2]


def parked_instance():
    instance = load_instance(ROOT / 'instances/perturbations/portable_cell_d05.json')
    instance.vehicles[0].terminal_parking_id = instance.parking_slots[0].id
    return instance


def partial_trajectory(instance):
    vehicle = instance.vehicles[0]
    row = dict(vehicle_id=vehicle.id, type='SERVICE', start=0, end=1,
               start_position=list(vehicle.initial_position), end_position=list(vehicle.initial_position),
               start_yaw=vehicle.initial_yaw, end_yaw=vehicle.initial_yaw,
               action_id='begun-service', job_id=instance.jobs[0].id, loaded=False)
    return dict(instance_hash=instance.content_hash(), code_snapshot='0'*64,
                horizon=instance.horizon, segments=[row, dict(row, type='WAIT', start=1, end=instance.horizon, action_id=None)])


def test_prefix_does_not_require_terminal_parking_but_full_default_does():
    instance = parked_instance(); raw = partial_trajectory(instance)
    prefix = verify(instance, raw, check_terminal=False)
    assert prefix['valid'] and prefix['terminal_policy_checked'] is False
    assert prefix['scope'] == 'continuous_retained_prefix_disks_only'
    report = verify(instance, raw)
    assert report['terminal_policy_checked'] is True
    assert not report['valid']
    assert 'TERMINAL_PARKING' in {d['code'] for d in report['diagnostics']}
    raw['check_terminal'] = False
    assert not verify(instance, raw)['valid']  # untrusted serialized opt-out is ignored


def test_prefix_still_checks_physical_geometry_and_horizon_coverage():
    instance = parked_instance(); raw = partial_trajectory(instance)
    raw['segments'][-1]['end'] -= 1
    assert 'COVERAGE' in {d['code'] for d in verify(instance, raw, check_terminal=False)['diagnostics']}
    raw = partial_trajectory(instance)
    for s in raw['segments']:
        s['start_position'] = s['end_position'] = [0., 0.]
    assert 'BORDER' in {d['code'] for d in verify(instance, raw, check_terminal=False)['diagnostics']}


@pytest.fixture(scope='module')
def terminal_execution():
    instance = parked_instance()
    result = run(instance, dict(lost_ack=True, process=dict(minimum=2, maximum=2)), max_seconds=10, code_snapshot='0'*64)
    assert result['executable'], result.get('diagnostics')
    return instance, result


def test_checkpoint_midmovement_then_complete_with_required_parking(terminal_execution):
    instance, result = terminal_execution
    cp = next(c for c in result['checkpoints'] if any(a['type']=='MOVE' for a in c['state']['active'].values()))
    assert verify_checkpoint(instance, cp)['valid']
    restored = run(instance, checkpoint=deepcopy(cp), max_seconds=10)
    assert restored['executable'], restored.get('diagnostics')
    assert restored['actual_trace']['events'][:len(cp['trace']['events'])] == cp['trace']['events']
    assert verify_execution(instance, restored['bundle'])['executable']
    final = sorted((s for s in restored['bundle']['trajectories']['segments'] if s['vehicle_id']==instance.vehicles[0].id), key=lambda s:s['end'])[-1]
    assert final['end_position'] == list(instance.parking_slots[0].position)


@pytest.mark.parametrize('mutation,code', [('yaw','TERMINAL_YAW'), ('radius','PARKING_FIT')])
def test_final_policy_cannot_be_disabled_by_trajectory_data(terminal_execution, mutation, code):
    instance, result = deepcopy(terminal_execution)
    raw = result['bundle']['trajectories']
    final = sorted((s for s in raw['segments'] if s['vehicle_id']==instance.vehicles[0].id), key=lambda s:s['end'])[-1]
    if mutation == 'yaw':
        instance.parking_slots[0].yaw = final['end_yaw'] + 1.
    else:
        instance.parking_slots[0].radius = instance.vehicles[0].profile.radius / 2
    raw['instance_hash'] = instance.content_hash()
    for key in ('check_terminal','terminal_policy_checked','prefix'):
        raw[key] = False
    report = verify(instance, raw)
    assert not report['valid']
    assert any(d['code']==code for d in report['diagnostics'])
