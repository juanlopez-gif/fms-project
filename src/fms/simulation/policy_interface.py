"""Single operation-policy interface (ADR D-10, P17).

A policy is an immutable, named and versioned decision rule of one kind:

- ``pick``: orders the candidate pieces ``(job_id, piece)`` of the observed view;
- ``vehicle``: orders the candidate options ``(empty-trip duration, vehicle_id)``;
- ``replan``: reserved for P17-T04 (registrable, none registered here).

A policy decides only from what it receives: the observed view (``Controller.belief``
in S1; the engine state with latency 0 in the serial baseline) and the candidates.
It never receives the ``Engine``, never reads a wall clock and never draws random
numbers; ties are broken by identifier. Changing the behaviour of a policy needs a
new version; an existing version is never modified.
"""
from dataclasses import dataclass
from typing import Any, Callable

KINDS = ('pick', 'vehicle', 'replan')


@dataclass(frozen=True)
class Policy:
    kind: str
    name: str
    version: int
    decide: Callable[[Any, Any], list]

    def __call__(self, view, candidates):
        """Return the decided order of ``candidates`` (a new list)."""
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


def record(*policies):
    """Receipt entry ``{kind: {'name', 'version'}}`` of the policies used by a run."""
    return {p.kind: p.describe() for p in policies}


def _oldest_request(view, pieces):
    # Longest waiting piece first: (ready, job_id) of the observed view.
    return sorted(pieces, key=lambda item: (item[1]['ready'], item[0]))


def _nearest_free(view, options):
    # Shortest empty trip first; equal durations are decided by vehicle_id.
    return sorted(options)


OLDEST_REQUEST = register(Policy('pick', 'oldest_request', 1, _oldest_request))
NEAREST_FREE = register(Policy('vehicle', 'nearest_free', 1, _nearest_free))
