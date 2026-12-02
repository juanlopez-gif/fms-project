"""Reuse swept-disk collision geometry within one search."""

from bisect import bisect_left, bisect_right
from functools import lru_cache
from math import ceil, floor
from types import SimpleNamespace

from fms.routing.parallel_timing import (
    _boxes_can_meet,
    _contact_ticks,
    _deadline,
    _forbidden_differences,
)
from fms.routing.reservations import swept_distance


_MAX_EXACT_TICK = 2**50
_MAX_CACHED_PAIR_TICKS = 128
_MAX_CACHE_ENTRIES = 8192


def _shape(segment):
    return (tuple(segment['start_position']), tuple(segment['end_position']))


def _segment(shape, start, end):
    return dict(start=start, end=end, start_position=shape[0], end_position=shape[1])


def _integer_tick(value):
    return abs(value) <= _MAX_EXACT_TICK and value == int(value)


def _contact(shape, start, end, position, clearance):
    # The existing contact test rounds after adding the absolute time. Keep
    # it in the key so even rounding near an integer boundary is unchanged.
    return _contact_ticks(_segment(shape, start, end), position, clearance)


def _relative_conflicts(left, left_ticks, right, right_ticks, clearance):
    a = _segment(left, 0, left_ticks)
    return tuple(offset for offset in range(-right_ticks, left_ticks + 1)
                 if swept_distance(a, _segment(right, offset, offset + right_ticks)) <= clearance)


class CollisionCache:
    """Bounded, per-search cache for fixed segments and integer CP shifts.

    The two disk centers follow linear interpolation, including stationary
    centers during turns, transfers and waits. Only endpoints, segment times
    and clearance affect the result. Carrying status and yaw are handled
    by the full plan validator. Each use supplies its own offset domain;
    this class stores no collision-free schedule or route through traffic.
    """

    def __init__(self, max_entries=_MAX_CACHE_ENTRIES):
        if not isinstance(max_entries, int) or not 1 <= max_entries <= _MAX_CACHE_ENTRIES:
            raise ValueError(f'cache size must be between 1 and {_MAX_CACHE_ENTRIES}')
        self._relative = lru_cache(maxsize=max_entries)(_relative_conflicts)
        self._contact = lru_cache(maxsize=max_entries)(_contact)
        self._legacy_pairs = 0

    def statistics(self):
        return {
            'segment_pairs': self._relative.cache_info()._asdict(),
            'stationary_contacts': self._contact.cache_info()._asdict(),
            'legacy_pairs': self._legacy_pairs,
        }

    def forbidden_differences(self, left, right, clearance, lower, upper, deadline):
        """Return blocked B-minus-A offsets in the current CP offset domain."""
        window_exact = _integer_tick(lower) and _integer_tick(upper)
        blocked = set()
        for a in left.segments:
            _deadline(deadline)
            a_start, a_end = a['start'], a['end']
            a_shape = _shape(a)
            a_exact = window_exact and _integer_tick(a_start) and _integer_tick(a_end)
            for b in right.segments:
                b_start, b_end = b['start'], b['end']
                first = max(lower, ceil(a_start - b_end))
                last = min(upper, floor(a_end - b_start))
                if first > last or not _boxes_can_meet(a, b, clearance):
                    continue
                if (not a_exact or not _integer_tick(b_start) or not _integer_tick(b_end)
                        or a_end - a_start + b_end - b_start > _MAX_CACHED_PAIR_TICKS):
                    self._legacy_pairs += 1
                    blocked.update(_forbidden_differences(SimpleNamespace(segments=[a]),
                                                          SimpleNamespace(segments=[b]),
                                                          clearance, first, last, deadline))
                    continue
                _deadline(deadline)
                # Within the integer guard, the original overlap subtractions,
                # durations and translated offsets are exact even for floats.
                # Linear interpolation therefore receives the same fractions.
                delta = int(a_start) - int(b_start)
                offsets = self._relative(a_shape, int(a_end) - int(a_start),
                                         _shape(b), int(b_end) - int(b_start), clearance)
                lo = bisect_left(offsets, first - delta)
                hi = bisect_right(offsets, last - delta)
                blocked.update(delta + offset for offset in offsets[lo:hi])
        return blocked

    def contact_ticks(self, segment, position, clearance, deadline):
        _deadline(deadline)
        return self._contact(_shape(segment), segment['start'], segment['end'], tuple(position), clearance)
