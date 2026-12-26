"""Move one machine with the ADR 0011 semantics (single layout move)."""
import math

from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.geometry import validate_layout


def _result(status, instance, reasons):
    return dict(status=status, instance=instance, reasons=reasons)


def _reject(code, detail):
    return _result('REJECTED', None, [dict(code=code, detail=detail)])


def move_machine(instance, machine_id, position):
    """Return {status, instance, reasons} for moving ``machine_id`` to ``position``.

    Composes ``apply_candidate`` (exact translation of buffers and dock) and
    ``validate_layout`` (admissibility). The input instance is never modified.
    """
    if machine_id not in {m.id for m in instance.machines}:
        return _reject('UNKNOWN_MACHINE', str(machine_id))
    if instance.fleet_transport is not None or instance.handling_transport is not None:
        return _reject('TRAVEL_TABLES', 'instance has temporal travel tables; geometry travel cannot be regenerated')
    try:
        x, y = (float(v) for v in position)
        ok = (math.isfinite(x) and math.isfinite(y)
              and 0 <= x <= instance.layout.width and 0 <= y <= instance.layout.height)
    except (TypeError, ValueError):
        return _reject('INVALID_POSITION', 'position must be two numbers: ' + repr(position))
    if not ok:
        return _reject('INVALID_POSITION', 'position %r outside finite zone [0,%s]x[0,%s]'
                       % (list(position), instance.layout.width, instance.layout.height))
    try:
        moved = apply_candidate(instance, LayoutCandidate(id='move', machine_positions={machine_id: [x, y]}))
    except ValueError as exc:
        return _reject('INVALID_POSITION', str(exc))
    verdict = validate_layout(moved)
    if verdict['status'] == 'VALID':
        return _result('ACCEPTED', moved, [])
    reasons = [dict(code=r['code'], detail=r['detail']) for r in verdict['reasons']]
    return _result('UNKNOWN' if verdict['status'] == 'UNKNOWN' else 'REJECTED', None, reasons)
