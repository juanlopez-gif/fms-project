"""Single operation-policy interface (ADR D-10, P17).

A policy is an immutable, named and versioned decision rule of one kind:

- ``pick``: orders the candidate pieces ``(job_id, piece)`` of the observed view;
- ``vehicle``: orders the candidate options ``(empty-trip duration, vehicle_id)``;
- ``replan``: reserved for P17-T04 (registrable, none registered here).

A policy decides only from what it receives: the observed view (``Controller.belief``
in S1; the engine state with latency 0 in the serial baseline) and the candidates.
It never receives the ``Engine``, never reads a wall clock and never draws random
numbers; ties are broken by identifier. A policy declared with ``uses_instance``
also receives static data of the instance (``static_data``: only ``buffers`` and
``machines``), never the jobs or anything about the future. Changing the behaviour of a policy needs a
new version; an existing version is never modified.
"""
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Callable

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


OLDEST_REQUEST = register(Policy('pick', 'oldest_request', 1, _oldest_request))
NEAREST_FREE = register(Policy('vehicle', 'nearest_free', 1, _nearest_free))
BLOCKING_BUFFER_FIRST = register(Policy('pick', 'blocking_buffer_first', 1, _blocking_buffer_first, uses_instance=True))
