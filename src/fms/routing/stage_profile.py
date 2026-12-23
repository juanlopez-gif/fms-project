"""Optional per-stage profile of one spatial solve (P15-T02): telemetry only.

Inactive by default: ``stage`` and ``count`` return at once and record nothing.
``session`` (used only by ``fms solve --stage-profile``) activates it. Time is
read with ``time.perf_counter`` and memory with ``resource.getrusage``; nothing
here reads or advances the deterministic clock that governs the planners, so a
profiled solve takes the same decisions as an unprofiled one.

Attribution is exclusive by stack: wall time belongs to the innermost active
stage (a graph built during a replay counts in ``graph_build`` only), so the
stage times add up to the total measured around the profiled region.
"""
from contextlib import contextmanager
from functools import wraps
import resource
import sys
import time

SCHEMA_VERSION = '1'
REQUIRED_STAGES = ('graph_build', 'model_build', 'search', 'validation')
OPTIONAL_STAGES = ('bound', 'publication')
COUNTERS = {
    'graph_build': ('graphs', 'nodes', 'edges'),
    'model_build': ('models', 'variables', 'constraints'),
    'validation': ('replays',),
}
# Declared bound on |total - sum(stages)|: only the few statements between
# top-level stages are outside every stage.
TOLERANCE_SECONDS = 0.1

_ACTIVE = None


def _peak_rss_bytes():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Linux reports KiB; macOS reports bytes.
    return int(peak) if sys.platform == 'darwin' else int(peak) * 1024


class _Profiler:
    def __init__(self):
        self.stack = []  # [name, resumed_at]
        self.stages = {}
        self.started = None
        self.total = None
        self.base_rss = _peak_rss_bytes()

    def row(self, name):
        if name not in self.stages:
            self.stages[name] = dict(wall_seconds=0.0, peak_rss_bytes=0, calls=0,
                                     **{key: 0 for key in COUNTERS.get(name, ())})
        return self.stages[name]

    def enter(self, name):
        if name not in REQUIRED_STAGES and name not in OPTIONAL_STAGES:
            raise ValueError(f'unknown profile stage {name}')
        t = time.perf_counter()
        if self.stack:
            top = self.stack[-1]
            self.row(top[0])['wall_seconds'] += t - top[1]
        self.row(name)['calls'] += 1
        self.stack.append([name, t])

    def exit(self, name):
        t = time.perf_counter()
        top = self.stack.pop()
        assert top[0] == name, (top, name)
        row = self.row(name)
        row['wall_seconds'] += t - top[1]
        row['peak_rss_bytes'] = max(row['peak_rss_bytes'], _peak_rss_bytes())
        if self.stack:
            self.stack[-1][1] = t

    def result(self):
        peak = _peak_rss_bytes()
        for name in REQUIRED_STAGES:
            self.row(name)
        stages = {}
        for name, row in self.stages.items():
            stages[name] = {**row, 'peak_rss_bytes': min(peak, row['peak_rss_bytes'] or self.base_rss)}
        return dict(schema_version=SCHEMA_VERSION, total_wall_seconds=self.total,
                    tolerance_seconds=TOLERANCE_SECONDS, peak_rss_bytes=peak, stages=stages)


def active():
    return _ACTIVE is not None


@contextmanager
def stage(name):
    """Attribute the enclosed time to ``name`` (innermost stage wins)."""
    profiler = _ACTIVE
    if profiler is None:
        yield
        return
    profiler.enter(name)
    try:
        yield
    finally:
        profiler.exit(name)


def profiled(name):
    """Decorator form of ``stage``; a plain call when profiling is inactive."""
    def decorate(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if _ACTIVE is None:
                return function(*args, **kwargs)
            with stage(name):
                return function(*args, **kwargs)
        return wrapper
    return decorate


def count(name, **values):
    """Add counters (graphs built, model variables, ...) to a stage."""
    profiler = _ACTIVE
    if profiler is None:
        return
    row = profiler.row(name)
    for key, value in values.items():
        if key not in COUNTERS.get(name, ()):
            raise ValueError(f'unknown counter {name}.{key}')
        row[key] += int(value)


@contextmanager
def session(enabled=True):
    """Profile the enclosed region; yields the profiler (``None`` if disabled).

    ``profiler.result()`` is available after the block exits.
    """
    global _ACTIVE
    if not enabled:
        yield None
        return
    if _ACTIVE is not None:
        raise RuntimeError('stage profile session already active')
    profiler = _Profiler()
    _ACTIVE = profiler
    profiler.started = time.perf_counter()
    try:
        yield profiler
    finally:
        profiler.total = time.perf_counter() - profiler.started
        _ACTIVE = None
