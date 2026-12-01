"""Conservative decimal conversion and half-open interval semantics."""
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from math import isqrt, pi


def ticks(seconds: int | float | str, seconds_per_tick: int | float | str) -> int:
    duration, unit = Decimal(str(seconds)), Decimal(str(seconds_per_tick))
    if not duration.is_finite() or not unit.is_finite() or duration < 0 or unit <= 0:
        raise ValueError("durations must be finite and nonnegative; tick unit positive")
    # Integer ratios preserve every supplied decimal digit without consulting
    # the ambient Decimal precision or rounding context.
    duration_num, duration_den = duration.as_integer_ratio()
    unit_num, unit_den = unit.as_integer_ratio()
    numerator = duration_num * unit_den
    denominator = duration_den * unit_num
    return (numerator + denominator - 1) // denominator


@lru_cache(maxsize=4096)
def _fraction(text: str) -> Fraction:
    value=Decimal(text)
    if not value.is_finite():raise ValueError('motion parameters must be finite')
    return Fraction(value)


@lru_cache(maxsize=16384)
def _travel_ticks(a, b, speed, unit):
    rate=_fraction(speed);delta=_fraction(unit)
    if rate<=0 or delta<=0:raise ValueError('speed and tick unit must be positive')
    squared=sum((_fraction(y)-_fraction(x))**2 for x,y in zip(a,b))/(rate*delta)**2
    lower=isqrt(squared.numerator//squared.denominator)
    return lower+int(lower*lower*squared.denominator<squared.numerator)


def travel_ticks(origin, destination, speed, seconds_per_tick):
    """Exact ceil(distance/(speed*Delta)) for decimal-represented 2D inputs.

    Squared rational comparisons avoid both a rounded square root and a
    rounded intermediate duration. No epsilon may erase a genuine extra tick.
    """
    if len(origin)!=2 or len(destination)!=2:raise ValueError('motion positions must be 2D')
    return _travel_ticks(tuple(map(str,origin)),tuple(map(str,destination)),str(speed),str(seconds_per_tick))


@lru_cache(maxsize=16384)
def _turn_ticks(angle, seconds, unit):
    a=_fraction(angle);s=_fraction(seconds);d=_fraction(unit)
    if a<0 or s<0 or d<=0:raise ValueError('turn parameters must be nonnegative and tick unit positive')
    ratio=a*s/(_fraction(str(pi/2))*d)
    return (ratio.numerator+ratio.denominator-1)//ratio.denominator


def turn_ticks(angle, seconds_per_quarter_turn, seconds_per_tick):
    """Ceil of the complete represented-angle/rate/unit ratio.

    Angles are the finite normalized headings used by the geometric model;
    their decimal representations and that of pi/2 define this conversion.
    """
    return _turn_ticks(str(angle),str(seconds_per_quarter_turn),str(seconds_per_tick))


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    if a[0] > a[1] or b[0] > b[1]:
        raise ValueError("reversed interval")
    return max(a[0], b[0]) < min(a[1], b[1])
