"""Serializable physical state; ownership/reservations are not piece locations."""
from copy import deepcopy
from dataclasses import dataclass, field, fields, asdict

_ATOMS = frozenset({str, int, float, bool, type(None)})


def plain_copy(value, fallback=deepcopy):
    """Deep copy of plain JSON-like data (dict/list/atoms) without deepcopy's
    memo machinery. Atoms are immutable and returned as is, as deepcopy and
    asdict do; any other type goes to ``fallback`` unchanged."""
    t = type(value)
    if t is dict:
        return {k if type(k) in _ATOMS else fallback(k): plain_copy(v, fallback) for k, v in value.items()}
    if t is list:
        return [plain_copy(v, fallback) for v in value]
    if t in _ATOMS:
        return value
    return fallback(value)


@dataclass
class _Box:
    value: object


def _asdict_value(value):
    # Exactly what dataclasses.asdict does with a field value of a type plain_copy does not cover.
    return asdict(_Box(value))['value']


@dataclass
class State:
    timestamp: int = 0
    pieces: dict = field(default_factory=dict)
    vehicles: dict = field(default_factory=dict)
    machines: dict = field(default_factory=dict)
    arms: dict = field(default_factory=dict)
    buffers: dict = field(default_factory=dict)
    active: dict = field(default_factory=dict)
    completed: list = field(default_factory=list)
    def export(self):
        # Same value as dataclasses.asdict(self), without its generic recursion.
        return {f.name: plain_copy(getattr(self, f.name), _asdict_value) for f in fields(self)}
    def clone(self):
        """Independent State with every field deep-copied (rollback checkpoint)."""
        return State(**{f.name: plain_copy(getattr(self, f.name)) for f in fields(self)})
