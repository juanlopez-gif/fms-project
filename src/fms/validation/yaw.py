"""Exact circular arithmetic over represented finite headings."""

from fractions import Fraction
from functools import lru_cache


def _atan_interval(denominator, terms):
    """Enclose atan(1 / denominator) between adjacent partial sums."""
    total = Fraction(0)
    power = denominator
    sign = 1
    for index in range(terms):
        total += Fraction(sign, (2 * index + 1) * power)
        power *= denominator * denominator
        sign = -sign
    adjacent = total + Fraction(sign, (2 * terms + 1) * power)
    return min(total, adjacent), max(total, adjacent)


@lru_cache(maxsize=None)
def _tau_interval(terms):
    # Machin's identity and the alternating-series remainder for each arctan.
    lower5, upper5 = _atan_interval(5, terms)
    lower239, upper239 = _atan_interval(239, terms)
    return 32 * lower5 - 8 * upper239, 32 * upper5 - 8 * lower239


@lru_cache(maxsize=256)
def covers_all_headings(tolerance):
    """The largest circular distance is real pi. Compare before rounding."""
    if tolerance <= 3:
        return False
    if tolerance >= 4:
        return True
    twice = 2 * Fraction(tolerance)
    terms = 8
    while True:
        lower, upper = _tau_interval(terms)
        if twice >= upper:
            return True
        if twice <= lower:
            return False
        terms *= 2


def within_yaw_tolerance(first, second, tolerance):
    """Compare represented angles modulo the real period, with no extra slack."""
    if first == second:
        return True
    if tolerance == 0:
        # A nonzero rational difference cannot be an integer multiple of tau.
        return False
    if covers_all_headings(tolerance):
        return True

    gap = abs(Fraction(first) - Fraction(second))
    allowance = Fraction(tolerance)
    if gap <= allowance:
        return True  # Exact distance to the multiple zero, including equality.
    if gap <= 3:
        return False  # Since tau > 6, zero is the nearest multiple here.

    terms = 8
    while True:
        lower, upper = _tau_interval(terms)
        turns = gap // upper
        if turns == gap // lower:
            below_upper = gap - turns * lower
            above_upper = (turns + 1) * upper - gap
            if min(below_upper, above_upper) <= allowance:
                return True
            below_lower = gap - turns * upper
            above_lower = (turns + 1) * lower - gap
            if min(below_lower, above_lower) > allowance:
                return False
        # The exact multiple and tolerance boundary cannot equal rational gap
        # for nonzero turns. The exact zero-multiple equality was handled above.
        terms *= 2


@lru_cache(maxsize=16384)
def shortest_signed_arc(origin, target):
    """Round the shortest arc only after resolving its direction exactly."""
    if origin == target:
        return 0.
    difference = Fraction(target) - Fraction(origin)
    gap = abs(difference)
    if gap <= 3:
        return float(difference)  # Half of the real period exceeds three.

    half = Fraction(1, 2)
    terms = 8
    while True:
        lower, upper = _tau_interval(terms)
        turns = (gap / upper + half) // 1
        if turns == (gap / lower + half) // 1:
            if turns == 0:
                return float(difference)
            arc_lower = gap - turns * upper
            arc_upper = gap - turns * lower
            if arc_lower > 0 or arc_upper < 0:
                rounded = float(arc_lower)
                if rounded == float(arc_upper):
                    return rounded if difference > 0 else -rounded
        # A positive multiple of the irrational period cannot place a rational
        # gap at an exact half-turn, zero residual or binary rounding boundary.
        terms *= 2

def interpolate_heading(origin, target, fraction):
    """Interpolate on the physical short arc without losing a turn at a large origin."""
    if fraction == 0 or origin == target:
        return origin
    if fraction == 1:
        return target
    return shortest_signed_arc(0, origin) + fraction * shortest_signed_arc(origin, target)
