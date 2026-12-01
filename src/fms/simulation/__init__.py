"""Independent temporal simulation; spatial verification belongs to P5.

The optional offline checker is loaded inside replay(), never on Engine import.
"""
from .engine import Engine
from .replay import replay
from .policies import dispatch
__all__=['Engine','replay','dispatch']
