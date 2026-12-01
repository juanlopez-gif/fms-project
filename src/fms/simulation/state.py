"""Serializable physical state; ownership/reservations are not piece locations."""
from dataclasses import dataclass, field, asdict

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
    def export(self): return asdict(self)
