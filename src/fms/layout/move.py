"""Move one machine with the ADR 0011 semantics (single layout move)."""
import math

from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.geometry import validate_layout
from fms.validation import arm_separation


def _result(status, instance, reasons):
    return dict(status=status, instance=instance, reasons=reasons)


def _reject(code, detail):
    return _result('REJECTED', None, [dict(code=code, detail=detail)])


def _move(instance, group, ident, position, unknown_code):
    if ident not in {m.id for m in getattr(instance, group)}:
        return _reject(unknown_code, str(ident))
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
        field = 'machine_positions' if group == 'machines' else 'arm_positions'
        moved = apply_candidate(instance, LayoutCandidate(id='move', **{field: {ident: [x, y]}}))
    except ValueError as exc:
        return _reject('INVALID_POSITION', str(exc))
    separation = [dict(code='ARM_SEPARATION', detail=v['message'])
                  for v in arm_separation.check_arm_separation(moved)]
    verdict = validate_layout(moved)
    if not separation and verdict['status'] == 'VALID':
        return _result('ACCEPTED', moved, [])
    reasons = separation + [dict(code=r['code'], detail=r['detail']) for r in verdict['reasons']]
    unknown = not separation and verdict['status'] == 'UNKNOWN'
    return _result('UNKNOWN' if unknown else 'REJECTED', None, reasons)


def move_machine(instance, machine_id, position):
    """Return {status, instance, reasons} for moving ``machine_id`` to ``position``.

    Composes ``apply_candidate`` (exact translation of buffers and dock),
    ``check_arm_separation`` (D-05) and ``validate_layout`` (admissibility).
    The input instance is never modified.
    """
    return _move(instance, 'machines', machine_id, position, 'UNKNOWN_MACHINE')


def move_arm(instance, arm_id, position):
    """Same contract as ``move_machine`` for moving one arm base alone."""
    return _move(instance, 'arms', arm_id, position, 'UNKNOWN_ARM')
