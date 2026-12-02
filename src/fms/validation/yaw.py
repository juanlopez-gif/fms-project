"""Exact comparison of finite headings against declared angular tolerances."""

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


def within_yaw_tolerance(first, second, tolerance):
    """Compare represented angles modulo the real period, with no extra slack."""
    if first == second:
        return True
    if tolerance == 0:
        # A nonzero rational difference cannot be an integer multiple of tau.
        return False
    if tolerance >= 4:
        return True  # The largest circular distance is pi < 4.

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
