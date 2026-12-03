"""Simulation audit controls from public execution, replay and recovery."""
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import Instance, load_instance
from fms.simulation import dispatch, replay
from fms.simulation.controller import run
from fms.simulation.portability import export_run
from fms.validation.perturbations import verify_checkpoint
from fms.validation.spacetime import digest
from fms.visualization.metrics import metrics

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell.json'
P3 = ROOT / 'instances/tiny/p3_single.yaml'
PLAN = ROOT / 'instances/regression/p4_fleet_plan.json'
SNAPSHOT = '0' * 64


@pytest.mark.parametrize(('options','tick'), [({'config': {'fail_action_type':'PROCESS'}}, 7),
                                              ({'max_events': 8}, 5)])
def test_retained_calendar_is_independent_of_checkpoint(options, tick):
    raw = load_instance(PORTABLE).model_dump()
    raw['machines'][0]['calendar'] = [{'start':10,'end':12}]
    result = run(Instance.model_validate(raw), code_snapshot=SNAPSHOT, **options)
    report = result['safe_stop_report']
    assert result['status'] == result['actual_trace']['status'] == 'SAFE_STOP_FAILED'
    assert report['checkpoint_valid'] and not report['valid'] and report['from_tick'] == tick
    assert (report['through_tick'], report['first_incompatible_tick']) == (9, 10)
    assert [(d['resource_id'], d['code'], d['timestamp']) for d in report['diagnostics']] == [('M0','CALENDAR',10)]
    control = run(load_instance(PORTABLE), code_snapshot=SNAPSHOT, **options)['safe_stop_report']
    assert control['valid'] and control['through_tick'] == control['horizon'] == 200


def test_terminal_and_pending_parking_restarts():
    raw = load_instance(PORTABLE).model_dump()
    raw['vehicles'][0]['terminal_parking_id'] = raw['parking_slots'][0]['id']
    instance = Instance.model_validate(raw)
    pending = run(instance, max_events=18, code_snapshot=SNAPSHOT)
    assert pending['status'] == 'TIMEOUT' and len(pending['commands']) == 9
    assert all(p['stage']=='DONE' for p in pending['checkpoint']['state']['pieces'].values())
    result = run(instance, checkpoint=pending['checkpoint'], code_snapshot=SNAPSHOT)
    assert result['executable'] and len(result['commands']) == 10
    assert result['commands'][-1]['kind'] == 'EMPTY_MOVE'
    fingerprints = [digest(result['bundle'][k]) for k in ('commands','physical_actions','trajectories')]
    for _ in range(2):
        assert result['checkpoint']['timestamp'] == 200
        result = run(instance, checkpoint=result['checkpoint'], code_snapshot=SNAPSHOT)
        assert result['executable'] and len(result['commands']) == 10
        assert [digest(result['bundle'][k]) for k in ('commands','physical_actions','trajectories')] == fingerprints


def test_transactional_event_budgets_and_clock_only_batches():
    instance = load_instance(P3)
    plan = json.loads(PLAN.read_text())
    for make in (lambda limit: replay(instance, plan, max_events=limit),
                 lambda limit: dispatch(instance, max_events=limit)):
        reference = make(100)
        size = len(reference.events)
        for budget in range(size+2):
            trace = make(budget)
            assert len(trace.events) <= budget
            assert trace.events == reference.events[:len(trace.events)]
            if budget < size:
                assert trace.status == 'BUDGET_EXHAUSTED'
            else:
                assert trace.status == 'COMPLETED' and trace.snapshots[-1]['timestamp'] == 80
        if reference.mode == 'replay':
            simultaneous = Counter(event['timestamp'] for event in reference.events)
            tick = next(t for t, cost in simultaneous.items() if cost >= 2)
            spent = sum(t < tick for t in [e['timestamp'] for e in reference.events])
            cut = make(spent+simultaneous[tick]-1)
            assert all(e['timestamp'] < tick for e in cut.events)


def test_observation_and_productive_windows_in_physical_seconds():
    instance = load_instance(P3)
    plan = json.loads(PLAN.read_text())
    for trace in (replay(instance, plan), dispatch(instance)):
        productivity = metrics(trace)['productivity']
        assert productivity['observation']['ticks'] == 80
        assert productivity['production']['ticks'] == 19
        assert productivity['production']['pieces_per_tick'] == 1/19
        assert productivity['observation']['pieces_per_tick'] == 1/80
    raw = instance.model_dump()
    raw['time_unit']['seconds_per_tick'] = 2.
    result = metrics(dispatch(Instance.model_validate(raw)))['productivity']
    for window in ('production','observation'):
        row = result[window]
        assert row['seconds'] == 2 * row['ticks']
        assert row['pieces_per_second'] == row['pieces_per_tick']/2


def test_real_wait_cycle_temporary_and_unproved_cli(tmp_path, capsys):
    raw = load_instance(P3).model_dump()
    job = raw['jobs'][0]
    raw['jobs'] = [dict(deepcopy(job), id=f'j{n}', operations=[dict(job['operations'][0], id=f'o{n}')])
                   for n in range(4)]
    path = tmp_path / 'cycle.json'
    path.write_text(json.dumps(raw))
    def simulate(source, name):
        rc = main(['simulate','--instance',str(source),'--mode','policy','--out',str(tmp_path/name)])
        return rc, json.loads(capsys.readouterr().out)
    rc, result = simulate(path, 'deadlock')
    assert rc == 4 and result['status'] == 'DEADLOCK'
    proof = result['diagnostics'][-1]
    assert proof['alternatives_exhausted'] and proof['cycle'][0] == proof['cycle'][-1]
    assert set(proof['closed_jobs']) == set(j['id'] for j in raw['jobs'])
    assert all(b in proof['wait_for'][a] for a,b in zip(proof['cycle'],proof['cycle'][1:]))
    rc, result = simulate(P3, 'temporary')
    assert rc == 0 and any(d['code']=='TEMPORARY_BLOCK' for d in result['diagnostics'])
    rc, result = simulate(ROOT/'instances/regression/p4_incompatible_policy.json', 'unknown')
    assert rc == 4 and result['status'] == 'STALLED_ENGINE'
    assert not result['diagnostics'][-1]['alternatives_exhausted']


def test_export_replays_corrupted_nominal(tmp_path):
    instance = load_instance(PORTABLE)
    result = run(instance, code_snapshot=SNAPSHOT)
    result['bundle']['commands'][0]['kind'] = 'PROCESS'
    with pytest.raises(ValueError, match='changed before publication'):
        export_run(result, tmp_path, instance=instance)
    assert not (tmp_path/'perturbation_bundle.json').exists()


def test_legacy_and_rehashed_counter(tmp_path):
    instance = load_instance(PORTABLE)
    result = run(instance, code_snapshot=SNAPSHOT)
    checkpoint = deepcopy(result['checkpoint'])
    checkpoint.pop('dispatch_counter')
    checkpoint.pop('terminal_plan')
    checkpoint.pop('digest')
    checkpoint['digest'] = digest(checkpoint)
    assert verify_checkpoint(instance, checkpoint)['valid']
    assert run(instance, checkpoint=checkpoint, code_snapshot=SNAPSHOT)['executable']
    checkpoint.pop('digest')
    checkpoint['dispatch_counter'] = 0
    checkpoint['digest'] = digest(checkpoint)
    assert not verify_checkpoint(instance, checkpoint)['valid']


def test_resumption_preserves_immutable_history_at_an_event_limit():
    instance = load_instance(PORTABLE)
    original = run(instance, code_snapshot=SNAPSHOT)
    active = next(cp for cp in original['checkpoints'] if cp['state']['active'])
    size = len(active['trace']['events'])
    with pytest.raises(ValueError, match='immutable checkpoint'):
        run(instance, checkpoint=active, max_events=size-1, code_snapshot=SNAPSHOT)
    limited = run(instance, checkpoint=active, max_events=size, code_snapshot=SNAPSHOT)
    assert limited['status'] == 'TIMEOUT'
    assert limited['checkpoint']['trace']['events'] == active['trace']['events']
    assert limited['checkpoint']['state'] == active['state']


def _rebind_paths(bundle):
    bundle['trace']['plan_hash'] = bundle['trajectories']['plan_hash'] = digest(bundle['plan'])
    bundle['trajectories']['trace_hash'] = digest(bundle['trace'])
    bundle['trajectories']['segments'] = deepcopy(bundle['plan']['trajectories'])


def test_final_report_compares_checkpoint_paths_at_every_published_breakpoint():
    from fms.validation.perturbations import verify_execution

    raw = load_instance(PORTABLE).model_dump()
    raw['vehicles'][0]['profile']['speed'] = 3
    instance = Instance.model_validate(raw)
    executed = run(instance, code_snapshot=SNAPSHOT)
    original = executed['bundle']
    move = next(s for s in original['plan']['trajectories'] if s['type'] == 'MOVE')
    assert any(move in cp['paths'] for cp in original['checkpoints'])
    for offset, executable in [(0., True), (.22, False)]:
        bundle = deepcopy(original)
        segments = bundle['plan']['trajectories']
        when = (move['start'] + move['end']) / 2
        point = [(a+b)/2 for a,b in zip(move['start_position'],move['end_position'])]
        point[1] += offset
        cut = segments.index(move)
        segments[cut:cut+1] = [dict(move, end=when, end_position=point), dict(move, start=when, start_position=point)]
        _rebind_paths(bundle)
        report = verify_execution(instance,bundle)
        assert report['executable'] is executable
        terminal = deepcopy(executed['checkpoint'])
        terminal['terminal_plan'] = bundle['plan']
        terminal['trace']['plan_hash'] = digest(terminal['terminal_plan'])
        terminal.pop('digest')
        terminal['digest'] = digest(terminal)
        assert verify_checkpoint(instance, terminal)['valid'] is executable
        if not executable:
            assert 'checkpoint trajectory differs' in str(report['diagnostics'])
    missing = deepcopy(original)
    missing['checkpoints'] = []
    assert not verify_execution(instance, missing)['executable']


def test_final_hold_detects_unobserved_accumulated_displacement_and_return():
    from fms.validation.perturbations import verify_execution

    instance = load_instance(PORTABLE)
    base = run(instance, code_snapshot=SNAPSHOT)['bundle']
    for per_tick, executable in [(0., True), (7.5e-9, False)]:
        bundle = deepcopy(base)
        segments = bundle['plan']['trajectories']
        wait = segments.pop()
        assert wait['type'] == 'WAIT' and wait['end']-wait['start'] > 32
        def point(index):
            x,y = wait['start_position']
            return [x + min(index,32-index) * per_tick,y]
        for k in range(32):
            segments.append(dict(wait,start=wait['start']+k,end=wait['start']+k+1,
                                 start_position=point(k),end_position=point(k+1)))
        segments.append(dict(wait,start=wait['start']+32))
        _rebind_paths(bundle)
        report = verify_execution(instance,bundle)
        assert report['executable'] is executable
        if not executable:
            assert any(q['code']=='TERMINAL_POSE' for q in report['diagnostics'])


@pytest.mark.parametrize('changed,code', [('movement', 'MOVEMENT_OBJECTIVE'), ('cargo', 'WAIT_CARGO')])
def test_final_replay_binds_trip_cost_and_waiting_custody(changed, code):
    from fms.validation.perturbations import verify_execution

    instance = load_instance(PORTABLE)
    bundle = run(instance, code_snapshot=SNAPSHOT)['bundle']
    if changed == 'movement':
        bundle['plan']['movement_objective'] += 7
    else:
        wait = bundle['plan']['trajectories'][-1]
        assert wait['type'] == 'WAIT' and not wait['loaded']
        wait.update(loaded=True, job_id=instance.jobs[0].id)
    _rebind_paths(bundle)
    report = verify_execution(instance, bundle)
    assert not report['executable']
    assert any(d['code'] == code for d in report['diagnostics'])


def test_checkpoint_fleet_records_are_derived_from_completed_actions():
    instance = load_instance(PORTABLE)
    receipt = run(instance, code_snapshot=SNAPSHOT)
    initial = receipt['checkpoint']

    def verdict(cp):
        cp.pop('digest')
        cp['digest'] = digest(cp)
        return verify_checkpoint(instance, cp)['valid']

    for field, value in [('loaded', True), ('action_id', 'other-action')]:
        changed = deepcopy(initial)
        first = changed['timelines'][0]
        assert first[field] != value
        first[field] = value
        assert not verdict(changed)
    changed = deepcopy(initial)
    changed['timelines'].reverse()
    assert not verdict(changed)
    changed = deepcopy(initial)
    changed['pending_segments'] = [deepcopy(initial['paths'][-1])]
    assert not verdict(changed)
    # Earlier controllers materialized the waiting intervals during export.
    wait = next(row for row in receipt['plan']['vehicle_timeline'] if row['type'] == 'WAIT')
    legacy = deepcopy(initial)
    legacy['timelines'].append(deepcopy(wait))
    assert verdict(legacy)
    legacy['timelines'][-1]['loaded'] = not wait['loaded']
    assert not verdict(legacy)


def test_final_controller_trace_reaches_horizon_in_its_declared_model():
    from fms.validation.perturbations import verify_execution

    instance = load_instance(PORTABLE)
    original = run(instance, code_snapshot=SNAPSHOT)['bundle']
    assert original['trace']['snapshots'][-1]['timestamp'] == instance.horizon
    for field, value in [('snapshots', original['trace']['snapshots'][:-1]),
                         ('mode', 'replay'), ('model_profile', 'FLEET_TEMPORAL')]:
        bundle = deepcopy(original)
        bundle['trace'][field] = value
        bundle['trajectories']['trace_hash'] = digest(bundle['trace'])
        report = verify_execution(instance, bundle)
        assert not report['valid'] and not report['geometry_validated']


def test_final_reference_counts_match_orders_and_observation_delivery():
    from fms.validation.perturbations import verify_execution

    instance = load_instance(PORTABLE)
    original = run(instance, code_snapshot=SNAPSHOT)['bundle']
    command = original['commands'][-1]
    checkpoint = original['checkpoints'][-1]
    additions = {
        'retries': dict(order_id=command['order_id'], timestamp=command['issued_at'],
                        reason='duplicate', reconciled_status='accepted'),
        'safe_stops': dict(timestamp=checkpoint['timestamp'], reason='unrecorded stop', state=checkpoint['state'],
                           poses=checkpoint['poses'], nonpreemptive=True),
        'pending_observations': original['observations'][-1]['observation'],
    }
    for key, extra in additions.items():
        bad = deepcopy(original)
        bad[key].append(extra)
        assert not verify_execution(instance, bad)['executable']


def test_adapter_receipts_match_confirmed_time_and_dispatch_before_restore():
    from fms.validation.perturbations import verify_execution, verify_hold

    instance = load_instance(PORTABLE)
    original = run(instance, code_snapshot=SNAPSHOT)
    assert original['executable']
    final = original['checkpoint']
    for start, cancel in ((instance.horizon-2, False), (instance.horizon+2, False),
                          (instance.horizon-2, True)):
        cp, bundle = deepcopy(final), deepcopy(original['bundle'])
        for doc in (cp, bundle):
            source = next(c for c in doc['commands'] if c['kind'] == 'D_sink')
            aid = 'policy/100'
            order = 'order/'+aid
            doc['commands'].append(dict(source, action_id=aid, order_id=order, issued_at=start,
                                        payload=dict(source['payload'], id=aid, start=start, end=start+1)))
            ack = next(a for a in doc['acknowledgements'] if a['status'] == 'accepted')
            doc['acknowledgements'].append(dict(ack, order_id=order, timestamp=start))
            if cancel:
                doc['acknowledgements'].append(dict(ack, order_id=order, timestamp=start, status='cancelled'))
        cp['dispatch_counter'] = 100
        cp.pop('digest')
        cp['digest'] = digest(cp)
        assert not verify_execution(instance, bundle)['executable']
        assert not verify_checkpoint(instance, cp)['valid']
        assert not verify_hold(instance, cp)['checkpoint_valid']
        with pytest.raises(ValueError, match='UNSUPPORTED_STATE'):
            run(instance, checkpoint=cp, code_snapshot=SNAPSHOT)
    rejected = run(instance, {'fail_action_type':'D_sink','fail_after_start':False}, code_snapshot=SNAPSHOT)
    assert rejected['status'] == 'SAFE_STOP' and verify_checkpoint(instance, rejected['checkpoint'])['valid']


@pytest.mark.parametrize('edit', ['unknown_piece', 'wrong_error'])
def test_rejected_command_still_has_a_witnessed_precondition_and_fault(edit):
    instance = load_instance(PORTABLE)
    result = run(instance, {'fail_action_type':'D_sink','fail_after_start':False}, code_snapshot=SNAPSHOT)
    cp = deepcopy(result['checkpoint'])
    assert verify_checkpoint(instance, cp)['valid'] and cp['stopped']
    if edit == 'unknown_piece':
        cp['commands'][-1]['payload']['job_id'] = 'phantom'
    else:
        cp['acknowledgements'][-1]['error']['message'] = 'different fault'
    cp.pop('digest')
    cp['digest'] = digest(cp)
    assert not verify_checkpoint(instance, cp)['valid']


def test_seeded_dispatch_counter_comes_from_issued_orders_with_competing_intents():
    raw = load_instance(PORTABLE).model_dump()
    second = deepcopy(raw['jobs'][0])
    second['id'] += '-2'
    for op in second['operations']:
        op['id'] += '-2'
    raw['jobs'].append(second)
    instance = Instance.model_validate(raw)
    options = json.loads((PORTABLE.parent/'delays.json').read_bytes())
    result = run(instance, options, max_seconds=45., code_snapshot=SNAPSHOT)
    assert result['executable']
    prefix = result['checkpoints'][0]
    restarted = run(instance, checkpoint=prefix, max_seconds=45., code_snapshot=SNAPSHOT)
    assert restarted['executable'] and restarted['commands'] == result['commands']
    assert restarted['bundle']['physical_actions'] == result['bundle']['physical_actions']
    assert result['checkpoint']['dispatch_counter'] == len(result['commands'])
    forged = deepcopy(prefix)
    forged['dispatch_counter'] += 1000
    forged.pop('digest')
    forged['digest'] = digest(forged)
    assert not verify_checkpoint(instance, forged)['valid']
    with pytest.raises(ValueError, match='UNSUPPORTED_STATE'):
        run(instance, checkpoint=forged, code_snapshot=SNAPSHOT)


@pytest.mark.parametrize('edit', ['missing_final', 'changed_link', 'changed_decision', 'out_of_order'])
def test_reconciliation_between_confirmed_midpoint_and_completed_order(edit):
    from fms.validation.perturbations import verify_execution
    instance = load_instance(PORTABLE)
    result = run(instance, code_snapshot=SNAPSHOT)
    assert result['executable']
    bundle = deepcopy(result['bundle'])
    if edit == 'missing_final':
        bundle['replans'].pop()
    elif edit == 'changed_link':
        bundle['replans'][-1]['checkpoint_digest'] = 'a' * 64
    elif edit == 'changed_decision':
        bundle['replans'][-1]['status'] = 'UNVERIFIED'
    else:
        bundle['replans'].reverse()
    assert not verify_execution(instance, bundle)['valid']
    cp = deepcopy(result['checkpoint'])
    cp['replans'].pop()
    cp.pop('digest')
    cp['digest'] = digest(cp)
    assert not verify_checkpoint(instance, cp)['valid']


@pytest.mark.parametrize('after_start', [True, False])
def test_configured_parking_repair_completes_normal_entrypoint(after_start):
    raw = load_instance(PORTABLE).model_dump()
    raw['vehicles'][0]['terminal_parking_id'] = raw['parking_slots'][0]['id']
    instance = Instance.model_validate(raw)
    options = dict(fail_action_type='EMPTY_MOVE', fail_after_start=after_start, recover=True)
    result = run(instance, options, code_snapshot=SNAPSHOT)
    assert result['executable'] and result['checkpoint']['timestamp'] == instance.horizon
    assert result['safe_stops'][0]['recovery_at'] is not None
    park = [c for c in result['commands'] if c['kind'] == 'EMPTY_MOVE']
    assert len(park) == (1 if after_start else 2)
    assert result['checkpoint']['state']['vehicles'][raw['vehicles'][0]['id']]['location'] == {
        'kind':'parking', 'id':raw['vehicles'][0]['terminal_parking_id']}
