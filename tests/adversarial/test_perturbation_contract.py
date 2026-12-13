"""Independent adversaries for disturbances and authenticated residual execution."""
from copy import deepcopy
from pathlib import Path
import json

import pytest
from pydantic import ValidationError
from fms.domain.schemas import load_instance
from fms.simulation.perturbations import Delay, PerturbationConfig, draw, duration_delay

ROOT = Path(__file__).parents[2]


def test_draws_are_action_keyed_reproducible_and_nominal_motion_is_unchanged():
    config = PerturbationConfig(seed=17, handling=Delay(distribution='uniform', minimum=1, maximum=7))
    expected = {name: draw(config, 'handling', name) for name in ['a', 'b', 'c', 'a/1']}
    assert all(1 <= value <= 7 for value in expected.values())
    assert {name: draw(config, 'handling', name) for name in reversed(list(expected))} == expected
    assert duration_delay(config, {'type':'MOVE','id':'a'}) == 0
    assert duration_delay(config, {'type':'EMPTY_MOVE','id':'a'}) == 0
    constant = PerturbationConfig(process=Delay(minimum=2, maximum=2))
    assert duration_delay(constant, {'type':'PROCESS','id':'p'}) == 2


@pytest.mark.parametrize('raw', [dict(minimum=-1), dict(minimum=2, maximum=1),
    dict(distribution='constant', minimum=0, maximum=1), dict(minimum=True, maximum=True)])
def test_delay_contract_rejects_invalid_bounds(raw):
    with pytest.raises(ValidationError):
        Delay.model_validate(raw)


@pytest.fixture(scope='module')
def execution():
    from fms.domain.schemas import Instance
    from fms.simulation.controller import run
    original = load_instance(ROOT / 'instances/tiny/p6_joint_d05.json')
    data = original.model_dump(); data['horizon'] = 80
    instance = Instance.model_validate(data)
    config = PerturbationConfig(seed=7, process=Delay(minimum=2, maximum=2),
        handling=Delay(minimum=1, maximum=1),
        observation=Delay(distribution='uniform', minimum=0, maximum=2),
        lost_ack=True, duplicate_submit=True)
    result = run(instance, config, max_seconds=10., code_snapshot='0' * 64)
    assert result['status'] == 'FEASIBLE', result.get('diagnostics')
    return instance, result


def _rehash(checkpoint):
    from fms.validation.spacetime import digest
    raw = deepcopy(checkpoint); raw.pop('digest', None)
    checkpoint['digest'] = digest(raw)
    return checkpoint


def _active_checkpoint(result, kind):
    return next(cp for cp in result['checkpoints']
                if any(a['type'] == kind for a in cp['state']['active'].values()))


def test_perturbed_execution_preserves_real_delays_and_command_identity(execution):
    from fms.validation.perturbations import verify_execution
    instance, result = execution
    # P13-T03a: decisions wait for delivered observations (latency 0..2), 20 -> 26.
    assert result['objective'] == 26
    assert verify_execution(instance, result['bundle'])['valid']
    starts = [e['action']['id'] for e in result['actual_trace']['events'] if e['type'] == 'START']
    assert len(starts) == len(set(starts))
    assert len(result['commands']) == len(starts)
    assert result['retries']


@pytest.mark.parametrize('kind', ['C_source', 'MOVE', 'D', 'PROCESS'])
def test_json_roundtrip_replan_preserves_active_work_and_physical_prefix(execution, kind):
    from fms.scheduling.replan import replan
    from fms.validation.perturbations import verify_execution
    instance, result = execution
    checkpoint = json.loads(json.dumps(_active_checkpoint(result, kind)))
    before = deepcopy(checkpoint)
    resumed = replan(instance, checkpoint, max_seconds=10.)
    assert resumed['status'] == 'FEASIBLE', resumed.get('diagnostics')
    assert checkpoint == before
    prefix = checkpoint['trace']['events']
    assert resumed['actual_trace']['events'][:len(prefix)] == prefix
    starts = [e['action']['id'] for e in resumed['actual_trace']['events'] if e['type'] == 'START']
    assert len(starts) == len(set(starts))
    for action_id in checkpoint['state']['active']:
        assert starts.count(action_id) == 1
    assert verify_execution(instance, resumed['bundle'])['valid']


@pytest.mark.parametrize('damage', ['custody', 'observed_pose', 'pending_route'])
def test_rehashed_checkpoint_corruption_is_rejected(execution, damage):
    from fms.validation.perturbations import verify_checkpoint
    from fms.scheduling.replan import replan
    instance, result = execution
    cp = deepcopy(_active_checkpoint(result, 'MOVE'))
    if damage == 'custody':
        jid = next(iter(cp['state']['pieces']))
        cp['state']['pieces'][jid]['location'] = {'kind':'source','id':'source'}
    elif damage == 'observed_pose':
        observation = (cp['observations'][0]['observation'] if cp['observations'] else cp['pending_observations'][0])
        pose = next(iter(observation['state']['poses'].values()))
        pose['position'] = [100., 100.]
    else:
        segment = next(s for s in cp['pending_segments'] if s['type'] == 'MOVE')
        segment['end_position'] = [100., 100.]
        fraction = (cp['timestamp'] - segment['start']) / (segment['end'] - segment['start'])
        cp['poses'][segment['vehicle_id']]['position'] = [a + fraction*(b-a) for a,b in zip(segment['start_position'],segment['end_position'])]
    _rehash(cp)
    assert not verify_checkpoint(instance, cp)['valid']
    with pytest.raises(ValueError, match='UNSUPPORTED_STATE'):
        replan(instance, cp, max_seconds=1.)


@pytest.mark.parametrize('damage', ['nan_position', 'nan_yaw', 'truncated_position'])
def test_checkpoint_pose_requires_complete_finite_coordinates(execution, damage):
    from fms.validation.perturbations import verify_checkpoint
    instance, result = execution
    cp = deepcopy(_active_checkpoint(result, 'MOVE'))
    pose = next(iter(cp['poses'].values()))
    if damage == 'nan_position':
        pose['position'][0] = float('nan')
    elif damage == 'nan_yaw':
        pose['yaw'] = float('nan')
    else:
        pose['position'] = []
    _rehash(cp)
    assert not verify_checkpoint(instance, cp)['valid']


def test_failed_process_safe_stop_retains_machine_and_piece(execution):
    from fms.simulation.controller import run
    from fms.validation.perturbations import verify_checkpoint
    instance, _ = execution
    result = run(instance, PerturbationConfig(process=Delay(minimum=2, maximum=2),
                 fail_action_type='PROCESS', recover=False), max_seconds=10., code_snapshot='0' * 64)
    assert result['status'] == 'SAFE_STOP'
    assert result['objective'] is None and not result['executable']
    cp = result['checkpoint']
    assert verify_checkpoint(instance, cp)['valid']
    assert cp['state']['machines']['M0'] == 'J0'
    assert cp['state']['pieces']['J0']['location'] == {'kind':'machine','id':'M0'}
    assert cp['state']['pieces']['J0']['stage'] == 'U'
    assert not cp['state']['active']
    assert result['safe_stops'][-1]['retained_state'] == cp['state']


def test_simulated_transfer_repair_completes_without_restarting_transfer(execution):
    from fms.simulation.controller import run
    from fms.validation.perturbations import verify_execution
    instance, _ = execution
    result = run(instance, PerturbationConfig(handling=Delay(minimum=1, maximum=1),
                 fail_action_type='D', recover=True, lost_ack=True), max_seconds=10., code_snapshot='0' * 64)
    assert result['status'] == 'FEASIBLE'
    assert verify_execution(instance, result['bundle'])['valid']
    starts = [e['action'] for e in result['actual_trace']['events'] if e['type'] == 'START']
    assert len([a for a in starts if a['type'] == 'D']) == 1
    assert result['safe_stops'][0]['retained_state']['pieces']['J0']['location'] == {'kind':'buffer','id':'IN_M0'}
    assert len({a['id'] for a in starts}) == len(starts)


def test_checkpoint_explicit_code_migration_is_rejected(execution):
    from fms.simulation.controller import run
    instance, result = execution
    checkpoint = json.loads(json.dumps(_active_checkpoint(result, 'MOVE')))
    with pytest.raises(ValueError, match='snapshot differs'):
        run(instance, checkpoint=checkpoint, code_snapshot='1' * 64)


def test_restored_controller_rejects_command_before_physical_clock(execution):
    from fms.scheduling.replan import restore
    from fms.simulation.engine import Violation
    instance, result = execution
    checkpoint = json.loads(json.dumps(_active_checkpoint(result, 'PROCESS')))
    controller = restore(instance, checkpoint)
    action = deepcopy(next(iter(checkpoint['state']['active'].values())))
    assert action['start'] < checkpoint['timestamp']
    history = controller.hardware.history()
    commands = controller.hardware.commands()
    with pytest.raises(Violation, match='monotone'):
        controller.execute(action)
    assert controller.hardware.history() == history
    assert controller.hardware.commands() == commands
    assert controller.engine.state.export() == checkpoint['state']


def _refresh_bundle(bundle):
    from fms.validation.spacetime import digest, plan_digest
    for checkpoint in bundle['checkpoints']:
        _rehash(checkpoint)
    bundle['trace']['plan_hash'] = plan_digest(bundle['plan'])
    bundle['trajectories']['plan_hash'] = plan_digest(bundle['plan'])
    bundle['trajectories']['trace_hash'] = digest(bundle['trace'])
    return bundle


@pytest.mark.parametrize('case', ['trace_code', 'trajectory_code', 'checkpoint_code',
    'trace_units', 'empty_units', 'checkpoint_units', 'trajectory_instance',
    'trajectory_horizon', 'command_kind', 'command_resources', 'missing_observations',
    'future_observation', 'checkpoint_preserved_active'])
def test_semantic_links_reject_coherently_rehashed_corruption(execution, case):
    from fms.validation.perturbations import verify_execution
    instance, result = execution
    bundle = deepcopy(result['bundle'])
    other_unit = instance.time_unit.model_dump(mode='json')
    other_unit['seconds_per_tick'] *= 2
    if case == 'trace_code': bundle['trace']['code_snapshot'] = '1' * 64
    elif case == 'trajectory_code': bundle['trajectories']['code_snapshot'] = '1' * 64
    elif case == 'checkpoint_code': bundle['checkpoints'][0]['trace']['code_snapshot'] = '1' * 64
    elif case == 'trace_units': bundle['trace']['time_unit'] = other_unit
    elif case == 'empty_units': bundle['trace']['time_unit'] = {}
    elif case == 'checkpoint_units': bundle['checkpoints'][0]['trace']['time_unit'] = other_unit
    elif case == 'trajectory_instance': bundle['trajectories']['instance_hash'] = '1' * 64
    elif case == 'trajectory_horizon': bundle['trajectories']['horizon'] += 1
    elif case == 'command_kind': bundle['commands'][0]['kind'] = 'WRONG'
    elif case == 'command_resources': bundle['commands'][0]['resource_ids'] = ['vehicle:missing']
    elif case == 'missing_observations': bundle['observations'] = []
    elif case == 'future_observation':
        record = bundle['replans'][0]
        final_state = bundle['trace']['snapshots'][-1]
        record.update(observation_basis=deepcopy(final_state), captured_at=final_state['timestamp'],
                      received_at=final_state['timestamp'], reconciled_events=[])
    else:
        checkpoint = next(cp for cp in bundle['checkpoints'] if
                          any(r['preserved_active'] for r in cp['replans']))
        record = next(r for r in checkpoint['replans'] if r['preserved_active'])
        record['preserved_active'] = {}
    report = verify_execution(instance, _refresh_bundle(bundle))
    assert not report['valid'] and not report['executable'], case


def test_checkpoint_rejects_forged_safe_stop_custody_and_pose(execution):
    from fms.simulation.controller import run
    from fms.validation.perturbations import verify_checkpoint
    instance, _ = execution
    stopped = run(instance, PerturbationConfig(fail_action_type='PROCESS'),
                  max_seconds=10., code_snapshot='0' * 64)
    original = stopped['checkpoint']
    assert verify_checkpoint(instance, original)['valid']
    broken = deepcopy(original)
    broken['safe_stops'][0]['retained_state']['pieces']['J0']['location'] = {'kind':'sink','id':'sink'}
    assert not verify_checkpoint(instance, _rehash(broken))['valid']
    broken = deepcopy(original)
    vehicle = next(iter(broken['safe_stops'][0]['poses']))
    broken['safe_stops'][0]['poses'][vehicle]['position'] = [100.,100.]
    assert not verify_checkpoint(instance, _rehash(broken))['valid']


def test_replan_state_must_match_exact_prefix_within_same_tick(execution):
    from fms.simulation.controller import run
    from fms.validation.perturbations import verify_execution
    instance, _ = execution
    result = run(instance, max_seconds=10., code_snapshot='0' * 64)
    assert verify_execution(instance, result['bundle'])['valid']
    bundle = deepcopy(result['bundle'])
    states = [bundle['trace']['initial_state']] + bundle['trace']['snapshots']
    candidates = [(r, state) for r in bundle['replans'] for state in states
                  if state['timestamp'] == r['timestamp'] and
                  state['completed'] == r['actual_state']['completed'] and
                  state['active'] != r['actual_state']['active']]
    assert candidates
    record, previous = candidates[-1]
    record.update(preserved_state=deepcopy(previous), actual_state=deepcopy(previous),
                  preserved_active=deepcopy(previous['active']), checkpoint_digest='f' * 64)
    report = verify_execution(instance, _refresh_bundle(bundle))
    assert not report['valid']
    assert any('exact event prefix' in d.get('detail','') for d in report['diagnostics'])
