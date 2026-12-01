"""Transport semantics only; physical conservation is tested with the controller."""
from copy import deepcopy
import json

import pytest
from pydantic import ValidationError

from fms.adapters import (
    Acknowledgement, AdapterError, HardwareAdapter, HardwareCommand,
    Observation, SimulatedHardware, SimulatedVision, VisionAdapter,
)


def command(**changes):
    values = dict(order_id='order-1', action_id='job/move/1',
                  resource_ids=['vehicle:v1'], kind='MOVE', issued_at=0,
                  payload={'piece': 'j1', 'route': [[0, 0], [1, 0]]})
    values.update(changes)
    return HardwareCommand(**values)


def observation(identifier='obs-1', capture=0, receive=0, **changes):
    values = dict(observation_id=identifier, captured_at=capture,
                  received_at=receive, state={'piece': {'location': 'vehicle:v1'}})
    values.update(changes)
    return Observation(**values)


def test_lost_ack_retries_preserve_one_order_and_one_lifecycle():
    bus = SimulatedHardware()
    order = command()
    assert isinstance(bus, HardwareAdapter)
    assert bus.submit(order, now=0).status == 'accepted'
    for now in range(1, 5):
        assert bus.submit(order, now=now).status == 'accepted'
    bus.start(order.order_id, now=5)
    assert bus.submit(order, now=6).status == 'started'
    bus.complete(order.order_id, now=7)
    assert bus.submit(order, now=8).status == 'completed'
    assert len(bus.commands()) == 1
    assert [event['status'] for event in bus.history()] == ['accepted', 'started', 'completed']
    assert [event['timestamp'] for event in bus.history()] == [0, 5, 7]


@pytest.mark.parametrize('changes', [
    {'action_id': 'other'}, {'resource_ids': ['arm:r1']}, {'kind': 'L'},
    {'issued_at': 1}, {'payload': {'piece': 'other'}},
])
def test_order_identity_cannot_be_repurposed(changes):
    bus = SimulatedHardware()
    bus.submit(command(), now=0)
    before = bus.history()
    with pytest.raises(AdapterError, match='ORDER_CONFLICT'):
        bus.submit(command(**changes), now=2)
    assert bus.history() == before


def test_action_identity_blocks_new_order_even_after_completion():
    bus = SimulatedHardware()
    bus.submit(command(), now=0)
    with pytest.raises(AdapterError, match='ACTION_CONFLICT'):
        bus.submit(command(order_id='order-2'), now=0)
    bus.start('order-1', now=1)
    bus.complete('order-1', now=2)
    with pytest.raises(AdapterError, match='ACTION_CONFLICT'):
        bus.submit(command(order_id='order-2'), now=3)
    assert len(bus.commands()) == 1


def test_cancelled_unstarted_action_can_be_explicitly_rescheduled():
    bus = SimulatedHardware()
    bus.submit(command(), now=0)
    bus.cancel('order-1', now=1)
    bus.submit(command(order_id='order-2', issued_at=2,
                       payload={'piece': 'j1', 'route': [[0, 0], [0, 1], [1, 0]]}), now=2)
    assert bus.submit(command(), now=3).status == 'cancelled'
    with pytest.raises(AdapterError, match='INVALID_TRANSITION'):
        bus.start('order-1', now=3)
    bus.start('order-2', now=3)
    bus.complete('order-2', now=4)
    assert [row['order_id'] for row in bus.history() if row['status'] == 'started'] == ['order-2']


@pytest.mark.parametrize('started', [False, True])
def test_failure_is_explicit_terminal_and_cannot_silently_retry(started):
    bus = SimulatedHardware()
    bus.submit(command(), now=0)
    if started:
        bus.start('order-1', now=1)
    ack = bus.fail('order-1', now=2, error={'code': 'DRIVE_ERROR', 'message': 'simulated loss'})
    assert ack.error.code == 'DRIVE_ERROR' and ack.simulated
    assert bus.submit(command(), now=3).status == 'failed'
    with pytest.raises(AdapterError, match='ACTION_CONFLICT'):
        bus.submit(command(order_id='order-2'), now=3)
    with pytest.raises(AdapterError, match='INVALID_TRANSITION'):
        bus.start('order-1', now=3)
    with pytest.raises(AdapterError, match='ERROR_CONFLICT'):
        bus.fail('order-1', now=3, error='a different failure')
    assert bus.status('order-1').error.code == 'DRIVE_ERROR'


def test_lifecycle_rejects_retroactive_cancellation_and_premature_completion():
    bus = SimulatedHardware()
    bus.submit(command(), now=0)
    with pytest.raises(AdapterError, match='INVALID_TRANSITION'):
        bus.complete('order-1', now=0)
    bus.start('order-1', now=1)
    with pytest.raises(AdapterError, match='INVALID_TRANSITION'):
        bus.cancel('order-1', now=2)
    bus.start('order-1', now=2)  # repeated same transition has no second event
    bus.complete('order-1', now=3)
    bus.complete('order-1', now=4)
    assert len(bus.history()) == 3


@pytest.mark.parametrize('now', [-1, True, 1.5, float('nan'), float('inf')])
def test_hardware_requires_explicit_valid_tick(now):
    bus = SimulatedHardware()
    with pytest.raises(AdapterError, match='INVALID_TIMESTAMP'):
        bus.submit(command(), now=now)
    assert bus.commands() == [] and bus.history() == []


def test_future_issue_and_clock_regression_do_not_mutate_ledger():
    bus = SimulatedHardware()
    with pytest.raises(AdapterError, match='FUTURE_COMMAND'):
        bus.submit(command(issued_at=5), now=4)
    bus.submit(command(), now=5)
    before = bus.history()
    with pytest.raises(AdapterError, match='CLOCK_REGRESSION'):
        bus.start('order-1', now=4)
    assert bus.history() == before
    with pytest.raises(AdapterError, match='UNKNOWN_ORDER'):
        bus.status('unknown')


def test_inputs_commands_acknowledgements_and_history_are_not_mutable_backdoors():
    bus = SimulatedHardware()
    payload = {'piece': 'j1', 'route': [[0, 0], [1, 0]]}
    order = command(payload=payload)
    bus.submit(order, now=0)
    expected = deepcopy(bus.commands())
    payload['route'][0][0] = 100
    order.payload['route'][0][0] = 200
    order.resource_ids.append('vehicle:v2')
    exported = bus.commands()
    exported[0]['payload']['route'][0][0] = 300
    exported[0]['resource_ids'].append('vehicle:v3')
    history = bus.history()
    history[0]['status'] = 'completed'
    assert bus.commands() == expected
    assert bus.status('order-1').status == 'accepted'
    bus.fail('order-1', now=1, error='simulated')
    ack = bus.status('order-1')
    object.__setattr__(ack.error, 'message', 'mutated returned object')
    assert bus.status('order-1').error.message == 'simulated'
    json.dumps(bus.commands(), allow_nan=False)
    json.dumps(bus.history(), allow_nan=False)


@pytest.mark.parametrize('payload', [
    {'x': float('nan')}, {'x': float('inf')}, {1: 'nonstring key'},
    {'x': (1, 2)}, {'x': {1, 2}}, {'x': object()},
])
def test_non_json_payloads_are_rejected_without_coercion(payload):
    with pytest.raises(ValueError, match='JSON'):
        command(payload=payload)
    with pytest.raises(ValueError, match='JSON'):
        observation(state=payload)


def test_model_copy_and_nested_mutation_cannot_bypass_boundary_validation():
    bus = SimulatedHardware()
    forged = command().model_copy(update={'issued_at': True})
    with pytest.raises(ValidationError):
        bus.submit(forged, now=0)
    malformed = command()
    malformed.payload['bad'] = float('nan')
    with pytest.raises(ValueError):
        bus.submit(malformed, now=0)
    assert bus.commands() == []


@pytest.mark.parametrize('changes', [
    {'resource_ids': []}, {'resource_ids': ['v', 'v']}, {'order_id': '  '},
    {'issued_at': True}, {'issued_at': -1}, {'simulated': False}, {'simulated': 1},
])
def test_command_contract_rejects_incoherent_metadata(changes):
    with pytest.raises(ValueError):
        command(**changes)


def test_ack_failure_reason_is_mandatory_and_cannot_label_success_as_failure():
    with pytest.raises(ValidationError):
        Acknowledgement(order_id='o', status='failed', timestamp=0)
    with pytest.raises(ValidationError):
        Acknowledgement(order_id='o', status='completed', timestamp=0,
                        error={'code': 'X', 'message': 'bad'})


def test_observation_delay_does_not_replace_newer_capture_or_rewrite_history():
    vision = SimulatedVision()
    assert isinstance(vision, VisionAdapter)
    assert vision.latest() is None
    newest = observation('new', 5, 7, state={'piece': {'location': 'machine:m1'}})
    assert vision.ingest(newest).status == 'accepted'
    original_history = vision.history()
    stale = observation('late', 3, 8)
    receipt = vision.ingest(stale)
    assert receipt.status == 'stale' and receipt.latest_captured_at == 5
    assert vision.latest() == newest
    assert vision.history()[:1] == original_history
    assert [event['receipt']['status'] for event in vision.history()] == ['accepted', 'stale']


def test_observation_retransmission_does_not_refresh_capture_or_latest_delivery():
    vision = SimulatedVision()
    first = observation('obs', 2, 4)
    vision.ingest(first)
    repeated = observation('obs', 2, 7)
    assert vision.ingest(repeated).status == 'duplicate'
    assert vision.latest() == first
    assert vision.ingest(observation('equivalent-other-id', 2, 8)).status == 'duplicate'
    assert vision.latest().received_at == 4


@pytest.mark.parametrize('same_id', [False, True])
def test_ambiguous_observation_cannot_select_history_by_delivery_order(same_id):
    vision = SimulatedVision()
    vision.ingest(observation('original', 2, 3))
    before = vision.history()
    bad = observation('original' if same_id else 'other', 2, 4,
                      state={'piece': {'location': 'sink'}})
    with pytest.raises(AdapterError, match='OBSERVATION_CONFLICT|CAPTURE_CONFLICT'):
        vision.ingest(bad)
    assert vision.history() == before
    assert vision.latest().state['piece']['location'] == 'vehicle:v1'


def test_stale_observation_identity_is_also_retained_for_conflict_detection():
    vision = SimulatedVision()
    vision.ingest(observation('newest', 5, 5))
    vision.ingest(observation('stale', 2, 6))
    with pytest.raises(AdapterError, match='OBSERVATION_CONFLICT'):
        vision.ingest(observation('stale', 1, 7))


def test_observation_copies_and_clock_rejection_preserve_latest_state():
    vision = SimulatedVision()
    incoming = observation('first', 2, 3)
    vision.ingest(incoming)
    incoming.state['piece']['location'] = 'corrupt-input'
    vision.latest().state['piece']['location'] = 'corrupt-output'
    exported = vision.history()
    exported[0]['observation']['state']['piece']['location'] = 'corrupt-history'
    with pytest.raises(AdapterError, match='CLOCK_REGRESSION'):
        vision.ingest(observation('past-receipt', 1, 2))
    assert vision.latest().state['piece']['location'] == 'vehicle:v1'
    assert len(vision.history()) == 1
    json.dumps(vision.history(), allow_nan=False)


@pytest.mark.parametrize('changes', [
    {'captured_at': 5, 'received_at': 4}, {'captured_at': True},
    {'received_at': -1}, {'received_at': 1.5}, {'simulated': False},
    {'observation_id': ' '},
])
def test_observation_contract_rejects_invalid_timestamp_or_identity(changes):
    with pytest.raises(ValueError):
        observation(**changes)
