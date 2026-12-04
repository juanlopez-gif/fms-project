"""Deterministic work clock for the budgeted spatial planners (P12-T03, P-13).

This module is the only place on the spatial-portfolio path that reads a clock.
Every budget decision (stage deadlines, ``available()``, route, graph and
reservation limits, CP-SAT limits) uses ``now()``: a counter of work units, not
wall time. A deadline is a value of this counter expressed in nominal seconds
(``UNITS_PER_SECOND`` units each), so the existing arithmetic is unchanged.

* Each call to ``now()`` is one unit of counted work (a search expansion, a
  graph row, a collision pair, a neighborhood step) and always advances the
  counter, so no loop that polls its deadline can stall.
* ``charge``/``charge_seconds`` add explicit work: a full replay of a candidate,
  or CP-SAT deterministic time (``solver.deterministic_time``, one nominal
  second per deterministic second).
* ``wall()`` is telemetry only. Its value never enters control flow.

With one CP-SAT worker the counter, and hence every plan, depends only on the
input, not on CPU load or PYTHONHASHSEED. ``session`` restarts the counter for
each top-level solve so that two solves in one process stop at the same point.
"""
from contextlib import contextmanager
from functools import wraps
from math import ceil
from time import perf_counter, process_time

BUDGET_TYPE = 'deterministic'
BUDGET_UNIT = 'work_units'
# Calibration (docs/tasks/P12-T03_presupuestos_deterministas.md): on the
# reference host one unit of counted work takes about 1/UNITS_PER_SECOND s.
UNITS_PER_SECOND = 5500
# CP-SAT wall time is only a safety cap. It must not stop a search earlier
# than its deterministic limit; when it does, the session records it.
WALL_CAP_FACTOR = 20.0
WALL_CAP_FLOOR = 30.0


class _Clock:
    units = 0
    depth = 0
    cap_hit = False


_CLOCK = _Clock()
_RESET_HOOKS = []


def now():
    """Consume one unit and return the work clock in nominal seconds."""
    _CLOCK.units += 1
    return _CLOCK.units / UNITS_PER_SECOND


def charge(units):
    if units > 0:
        _CLOCK.units += int(units)


def charge_seconds(seconds):
    """Charge nominal seconds of deterministic work (e.g. CP-SAT)."""
    if seconds > 0:
        _CLOCK.units += ceil(seconds * UNITS_PER_SECOND)


def used():
    return _CLOCK.units


def wall():
    """Wall clock for telemetry only."""
    return perf_counter()


def cpu():
    """Process CPU time for telemetry only."""
    return process_time()


def cap_hit():
    return _CLOCK.cap_hit


def on_reset(hook):
    """Register state (caches) to clear when a top-level session starts."""
    _RESET_HOOKS.append(hook)


@contextmanager
def session():
    """Restart the clock for an outermost solve; nested solves share it."""
    if _CLOCK.depth == 0:
        _CLOCK.units = 0
        _CLOCK.cap_hit = False
        for hook in _RESET_HOOKS:
            hook()
    _CLOCK.depth += 1
    try:
        yield
    finally:
        _CLOCK.depth -= 1


def metered(solve):
    @wraps(solve)
    def run(*args, **kwargs):
        with session():
            return solve(*args, **kwargs)
    return run


def cp_limit(seconds):
    """Return (max_deterministic_time, max_time_in_seconds) for CP-SAT.

    The deterministic time is the effective limit; the wall time is only a
    loose safety cap that must not act (``settle_cp`` records it if it does).
    """
    limit = max(1e-6, seconds)
    return limit, WALL_CAP_FLOOR + WALL_CAP_FACTOR * limit


def cp_limits(deadline, cap_seconds):
    """CP-SAT limits for a work-clock deadline, at most ``cap_seconds``."""
    return cp_limit(min(cap_seconds, deadline - now()))


def settle_cp(solver, invoked):
    """Charge CP-SAT deterministic time and record whether the wall cap acted."""
    if not invoked:
        return
    spent = solver.deterministic_time
    if (solver.wall_time >= solver.parameters.max_time_in_seconds * 0.99
            and spent < solver.parameters.max_deterministic_time * 0.99):
        _CLOCK.cap_hit = True
    charge_seconds(spent)


def metadata(allowance):
    return {
        'budget_type': BUDGET_TYPE, 'budget_unit': BUDGET_UNIT,
        'budget_units_per_nominal_second': UNITS_PER_SECOND,
        'budget_limit_units': ceil(allowance * UNITS_PER_SECOND),
        'budget_used_units': _CLOCK.units, 'wall_safety_cap_hit': _CLOCK.cap_hit,
    }
