"""Single operation-policy interface (ADR D-10, P17).

A policy is an immutable, named and versioned decision rule of one kind:

- ``pick``: orders the candidate pieces ``(job_id, piece)`` of the observed view;
- ``vehicle``: orders the candidate options ``(empty-trip duration, vehicle_id)``; a vehicle
  policy declared with ``uses_instance`` receives a delivery request (``delivery_request``);
- ``replan``: reserved for P17-T04 (registrable, none registered here).

A policy decides only from what it receives: the observed view (``Controller.belief``
in S1; the engine state with latency 0 in the serial baseline) and the candidates.
It never receives the ``Engine``, never reads a wall clock and never draws random
numbers; ties are broken by identifier. A policy declared with ``uses_instance``
also receives static data of the instance (``static_data``: only ``buffers`` and
``machines``), never the jobs or anything about the future. Changing the behaviour of a policy needs a
new version; an existing version is never modified.
"""
import math
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Callable

KINDS = ('pick', 'vehicle', 'replan')


@dataclass(frozen=True)
class Policy:
    kind: str
    name: str
    version: int
    decide: Callable[..., list]
    uses_instance: bool = False

    def __call__(self, view, candidates, instance=None):
        """Return the decided order of ``candidates`` (a new list).

        ``instance`` (static data, see ``static_data``) is passed to ``decide`` only when the
        policy declares ``uses_instance``; other policies keep their 2-argument ``decide``."""
        if self.uses_instance:
            return self.decide(view, candidates, instance)
        return self.decide(view, candidates)

    def describe(self):
        return {'name': self.name, 'version': self.version}


_REGISTRY = {}


def register(policy):
    """Register ``policy`` under ``(kind, name)``; a pair is registered at most once."""
    if not isinstance(policy, Policy):
        raise TypeError('policy must be a Policy')
    if policy.kind not in KINDS:
        raise ValueError(f'unknown policy kind {policy.kind!r}')
    if not policy.name or isinstance(policy.version, bool) or not isinstance(policy.version, int) or policy.version < 1:
        raise ValueError('a policy needs a non-empty name and a positive integer version')
    key = (policy.kind, policy.name)
    if key in _REGISTRY:
        raise ValueError(f'policy {key} is already registered')
    _REGISTRY[key] = policy
    return policy


def get_policy(kind, name):
    """Return the registered policy ``(kind, name)``; ``ValueError`` if there is none."""
    try:
        return _REGISTRY[(kind, name)]
    except (KeyError, TypeError):
        raise ValueError(f'unknown policy kind={kind!r} name={name!r}') from None


def static_data(instance):
    """The only instance data a policy may read: ``buffers`` and ``machines`` (no jobs, no future)."""
    return SimpleNamespace(buffers=instance.buffers, machines=instance.machines)


def delivery_request(instance, pickup_dock, job, index, unit):
    """Static delivery request of a pick-up at dock ``pickup_dock`` for piece ``job`` at ``index``.

    ``pickup``: position of the pick-up dock; ``deliveries``: positions of the docks the piece may
    go to once loaded (the sink dock after the last operation, else the dock of each alternative
    of ``job.operations[index]``); ``speed``: ``vehicle_id -> profile.speed`` (m/s); ``unit``:
    seconds per tick. Reads only static instance data; never the router, the engine or a clock."""
    docks = {d.id: d.position for d in instance.docks}
    machines = {m.id: m.dock for m in instance.machines}
    if index == len(job.operations):
        targets = [instance.layout.sink_dock_id]
    else:
        targets = [machines[a.machine_id] for a in job.operations[index].alternatives]
    return SimpleNamespace(pickup=tuple(docks[pickup_dock]), deliveries=[tuple(docks[d]) for d in targets],
                           speed={v.id: v.profile.speed for v in instance.vehicles}, unit=unit)


def resolve(kind, name, default_name, default):
    """``default`` (a module attribute read at call time) when ``name`` is ``default_name``, else
    the registered policy ``(kind, name)``; ``ValueError`` for an unknown name or another kind."""
    return default if name == default_name else get_policy(kind, name)


def record(*policies):
    """Receipt entry ``{kind: {'name', 'version'}}`` of the policies used by a run."""
    return {p.kind: p.describe() for p in policies}


def _oldest_request(view, pieces):
    # Longest waiting piece first: (ready, job_id) of the observed view.
    return sorted(pieces, key=lambda item: (item[1]['ready'], item[0]))


def _nearest_free(view, options):
    # Shortest empty trip first; equal durations are decided by vehicle_id.
    return sorted(options)


def _blocking_buffer_first(view, pieces, instance):
    """blocking_buffer_first v1: pieces whose output buffer is saturated first.

    Reads from the observed view only ``pieces`` (the candidates: ``stage``, ``location``,
    ``ready``) and ``buffers[bid]['reservations']``; from the instance only
    ``buffers[].id/.capacity`` and ``machines[].id/.in_buffer/.out_buffer``. Ignores jobs,
    vehicles, calendars, the engine and everything else. A candidate BLOCKS when its stage is
    ``C``, it lies in a buffer that is the output buffer of some machine, and the observed
    reservations of that buffer reach its capacity. Order: (0 if it blocks else 1, ready,
    job_id) ascending; with no blocking piece it equals oldest_request v1. Inputs are not mutated.
    """
    capacity = {b.id: b.capacity for b in instance.buffers}
    outputs = {m.out_buffer for m in instance.machines}

    def blocks(p):
        at = p['location']
        if p['stage'] != 'C' or at['kind'] != 'buffer' or at['id'] not in outputs:
            return False
        return len(view.buffers[at['id']]['reservations']) >= capacity[at['id']]

    return sorted(pieces, key=lambda item: (0 if blocks(item[1]) else 1, item[1]['ready'], item[0]))


def _earliest_completion(view, options, request):
    """earliest_completion v1: the vehicle estimated to complete the delivery first.

    estimate(vid) = empty_ticks + ceil(min(dist(pickup, d) for d in deliveries) / (speed[vid] * unit)).
    COUNTS the router's empty trip (``empty_ticks``, which already includes the reservations of
    stopped vehicles that the router considers) and a straight-line bound of the loaded leg to the
    nearest delivery dock at the vehicle's speed. IGNORES waits at pick-up and delivery docks, arm
    services (equal for every candidate), turns, reservations and obstacles of the loaded leg and
    tabulated ``fleet_transport`` times. Order: (estimate, empty_ticks, vehicle_id) ascending; with
    equal speeds it equals nearest_free v1. Reads only ``options`` and the static ``request``
    (``pickup``, ``deliveries``, ``speed``, ``unit``); the view is not read. Inputs are not mutated.
    """
    leg = min(math.dist(request.pickup, d) for d in request.deliveries)

    def key(option):
        empty, vid = option
        return (empty + math.ceil(leg / (request.speed[vid] * request.unit)), empty, vid)

    return sorted(options, key=key)


OLDEST_REQUEST = register(Policy('pick', 'oldest_request', 1, _oldest_request))
NEAREST_FREE = register(Policy('vehicle', 'nearest_free', 1, _nearest_free))
BLOCKING_BUFFER_FIRST = register(Policy('pick', 'blocking_buffer_first', 1, _blocking_buffer_first, uses_instance=True))
EARLIEST_COMPLETION = register(Policy('vehicle', 'earliest_completion', 1, _earliest_completion, uses_instance=True))
