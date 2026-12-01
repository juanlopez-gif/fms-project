"""Deterministic command and observation ledgers; no physical device I/O.

The controller alone applies Engine effects, after a valid transaction. Ledger
transitions never move a piece, release a reservation, or imply geometric safety.
"""
from copy import deepcopy
import json

from fms.adapters.interfaces import (
    Acknowledgement, AdapterError, AdapterFailure, HardwareCommand, Observation,
    ObservationReceipt, validated_copy,
)


def _fingerprint(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _clock(now, previous):
    if type(now) is not int or now < 0:
        raise AdapterError('INVALID_TIMESTAMP', 'time must be a nonnegative integer tick')
    if now < previous:
        raise AdapterError('CLOCK_REGRESSION', 'simulation receipt/control time cannot go backwards')


class SimulatedHardware:
    """At-most-once command identity with explicit controller-owned lifecycle.

Resubmit the original command with a new ``now`` to query its current status.
Cancellation is permitted only before start; it allows a new order for that same
physical action. Failure is terminal, including failure before physical start.
"""
    def __init__(self):
        self._clock = 0
        self._commands = {}
        self._identities = {}
        self._actions = {}
        self._acks = {}
        self._history = []

    def submit(self, command: HardwareCommand, *, now: int) -> Acknowledgement:
        command = validated_copy(HardwareCommand, command)
        _clock(now, self._clock)
        if command.issued_at > now:
            raise AdapterError('FUTURE_COMMAND', 'command received before its issued timestamp')
        identity = _fingerprint(command.model_dump(mode='json'))
        if command.order_id in self._commands:
            if self._identities[command.order_id] != identity:
                raise AdapterError('ORDER_CONFLICT', 'order ID reused with different command content')
            self._clock = now
            return self.status(command.order_id)
        prior = self._actions.get(command.action_id)
        if prior is not None and self._acks[prior].status != 'cancelled':
            raise AdapterError('ACTION_CONFLICT', 'physical action already has a non-cancelled order')
        self._commands[command.order_id] = command.model_copy(deep=True)
        self._identities[command.order_id] = identity
        self._actions[command.action_id] = command.order_id
        return self._record(command.order_id, 'accepted', now)

    def _record(self, order_id, status, now, error=None):
        ack = Acknowledgement(order_id=order_id, status=status, timestamp=now, error=error)
        self._acks[order_id] = ack
        self._clock = now
        self._history.append(ack.model_dump(mode='json'))
        return ack.model_copy(deep=True)

    def _transition(self, order_id, status, now, allowed, error=None):
        _clock(now, self._clock)
        current = self.status(order_id)
        if current.status == status:
            if current.error != error:
                raise AdapterError('ERROR_CONFLICT', 'terminal failure cannot be rewritten')
            self._clock = now
            return current
        if current.status not in allowed:
            raise AdapterError('INVALID_TRANSITION', f'{current.status} cannot become {status}')
        return self._record(order_id, status, now, error)

    def start(self, order_id: str, *, now: int) -> Acknowledgement:
        return self._transition(order_id, 'started', now, {'accepted'})

    def complete(self, order_id: str, *, now: int) -> Acknowledgement:
        return self._transition(order_id, 'completed', now, {'started'})

    def cancel(self, order_id: str, *, now: int) -> Acknowledgement:
        return self._transition(order_id, 'cancelled', now, {'accepted'})

    def fail(self, order_id: str, *, now: int, error) -> Acknowledgement:
        if type(error) is str:
            error = {'code': 'SIMULATED_FAILURE', 'message': error}
        failure = validated_copy(AdapterFailure, error)
        return self._transition(order_id, 'failed', now, {'accepted', 'started'}, failure)

    def status(self, order_id: str) -> Acknowledgement:
        if type(order_id) is not str or order_id not in self._acks:
            raise AdapterError('UNKNOWN_ORDER', 'no accepted command with that order ID')
        return self._acks[order_id].model_copy(deep=True)

    def history(self) -> list[dict]:
        return deepcopy(self._history)

    def commands(self) -> list[dict]:
        return [command.model_dump(mode='json') for command in self._commands.values()]


class SimulatedVision:
    """Full-state observations with capture order distinct from delivery order.

An observation's identity comprises its capture tick and state, not the delivery
tick. Retransmission supplies the actual new received_at. Stale deliveries remain
in history but never replace latest. Conflicting states at the same capture tick
are rejected, rather than choosing a physical history by delivery order.
"""
    def __init__(self):
        self._clock = 0
        self._identities = {}
        self._capture_states = {}
        self._latest = None
        self._history = []

    def ingest(self, observation: Observation) -> ObservationReceipt:
        observation = validated_copy(Observation, observation)
        _clock(observation.received_at, self._clock)
        state_identity = _fingerprint(observation.state)
        identity = _fingerprint({'captured_at': observation.captured_at,
                                 'state': observation.state})
        seen = self._identities.get(observation.observation_id)
        if seen is not None and seen != identity:
            raise AdapterError('OBSERVATION_CONFLICT', 'observation ID reused with different captured data')
        captured = self._capture_states.get(observation.captured_at)
        if captured is not None and captured != state_identity:
            raise AdapterError('CAPTURE_CONFLICT', 'different full states at one capture timestamp')
        if seen is not None or captured is not None:
            status, reason = 'duplicate', 'captured data already received; latest is unchanged'
        elif self._latest is not None and observation.captured_at < self._latest.captured_at:
            status, reason = 'stale', 'older capture ignored; physical history is not rewritten'
        else:
            status, reason = 'accepted', 'newest captured full state'
        self._identities[observation.observation_id] = identity
        self._capture_states[observation.captured_at] = state_identity
        if status == 'accepted':
            self._latest = observation.model_copy(deep=True)
        self._clock = observation.received_at
        receipt = ObservationReceipt(
            observation_id=observation.observation_id, status=status,
            captured_at=observation.captured_at, received_at=observation.received_at,
            latest_captured_at=self._latest.captured_at, reason=reason,
        )
        self._history.append({'observation': observation.model_dump(mode='json'),
                              'receipt': receipt.model_dump(mode='json')})
        return receipt.model_copy(deep=True)

    def latest(self) -> Observation | None:
        return None if self._latest is None else self._latest.model_copy(deep=True)

    def history(self) -> list[dict]:
        return deepcopy(self._history)
