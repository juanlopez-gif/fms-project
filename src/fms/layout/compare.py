"""Compare two layouts (or one layout and one machine move) under a single evaluation preset (P16-T03).

Composes existing pieces only: ``load_instance``, ``move_machine``, the ``fms solve --profile auto
--budget-seconds W --decision both`` pipeline (run as a subprocess of the same interpreter), an independent
``verify_bundle`` replay of each plan and ``bundle_metrics``. It does not redefine movement, validation or
bounds. Wall-clock fields live only under the top-level ``timing`` key of ``comparison.json``.

Schema '2' (P16-T04): each side carries ``order_hash`` and ``model_hash`` (None without an instance), each bound
of a solved side carries its ``scope`` and the document carries ``verdict`` = ``fms.layout.verdict.verdict``.
"""
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

METRICS = ('last_delivery_ticks', 'dock_waits', 'loaded_trips', 'empty_trips',
           'loaded_movement_ticks', 'empty_movement_ticks')
SCHEMA_VERSION = '2'
DECISION = 'both'


def _plain(value):
    return value.model_dump() if hasattr(value, 'model_dump') else value


def check_same_preset(a, b):
    """Raise ValueError unless both instances share solver_config and seeds (one evaluation preset)."""
    differing = [name for name in ('solver_config', 'seeds')
                 if getattr(a, name).model_dump(mode='json') != getattr(b, name).model_dump(mode='json')]
    if differing:
        raise ValueError('evaluation preset differs between A and B (%s); compare needs one preset for both '
                         'sides' % ', '.join(differing))


def preset(instance, budget_seconds):
    return dict(budget_seconds=budget_seconds, decision=DECISION,
                solver_config=instance.solver_config.model_dump(mode='json'),
                seeds=instance.seeds.model_dump(mode='json'))


def _canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def order_and_model_hashes(instance):
    """(order_hash, model_hash): sha256 of the canonical jobs, and of the timing/policy/transport/vehicle model."""
    data = instance.model_dump(mode='json')
    vehicles = sorted(({key: vehicle[key] for key in ('id', 'capacity', 'profile', 'compatible_load_classes')}
                       for vehicle in data['vehicles']), key=lambda vehicle: vehicle['id'])
    model = dict(time_unit=data['time_unit'], horizon=data['horizon'], policies=data['policies'],
                 spatial_config=data['spatial_config'], handling_transport=data['handling_transport'],
                 fleet_transport=data['fleet_transport'], vehicles=vehicles)
    return _canonical_hash(data['jobs']), _canonical_hash(model)


def empty_side(source, move, reasons, instance_hash=None, bounds=None, order_hash=None, model_hash=None):
    """A side without a validated plan: metrics are null (unavailable), never zero cost."""
    if not reasons:
        raise ValueError('a side without a validated plan needs at least one reason')
    side = dict(source=source, move=move, instance_hash=instance_hash, order_hash=order_hash, model_hash=model_hash,
                validated=False, status='NO_VALIDATED_PLAN', reasons=list(reasons), plan=None,
                bounds=list(bounds or []))
    side.update({name: None for name in METRICS})
    return side


def dock_waits(instance, trajectories):
    """Ticks of WAIT segments starting exactly at each dock position; every dock of the instance appears."""
    positions = {dock.id: list(dock.position) for dock in instance.docks}
    waits = {dock_id: 0 for dock_id in sorted(positions)}
    for segment in _plain(trajectories)['segments']:
        if segment['type'] != 'WAIT':
            continue
        for dock_id, position in positions.items():
            if list(segment['start_position']) == position:
                waits[dock_id] += segment['end'] - segment['start']
    return waits


def replay_metrics(instance, bundle):
    """The six comparison metrics from an executable replay bundle."""
    from fms.visualization.metrics import bundle_metrics
    measured = bundle_metrics(bundle)
    ended = [event['action'] for event in _plain(bundle['trace'])['events'] if event['type'] == 'END']
    sinks = [action['end'] for action in ended if action['type'] == 'D_sink']
    return dict(last_delivery_ticks=max(sinks) if sinks else measured['makespan'],
                dock_waits=dock_waits(instance, bundle['trajectories']),
                loaded_trips=sum(action['type'] == 'MOVE' for action in ended),
                empty_trips=sum(action['type'] == 'EMPTY_MOVE' for action in ended),
                loaded_movement_ticks=measured['loaded_movement'],
                empty_movement_ticks=measured['empty_movement'])


def bounds_from_selection(selection):
    return [dict(name=stage.get('bound_name'), stage=stage['name'], lower_bound_ticks=stage.get('lower_bound_ticks'),
                 certified=stage.get('certified'), status=stage.get('status'))
            for stage in selection.get('stages', []) if stage.get('kind') == 'bound']


def _solve(instance_path, out, budget_seconds, root):
    command = [sys.executable, '-m', 'fms.cli', '--root', str(root), 'solve', '--profile', 'auto',
               '--instance', str(instance_path), '--budget-seconds', repr(float(budget_seconds)),
               '--decision', DECISION, '--out', str(out)]
    return subprocess.run(command, capture_output=True, text=True)


def solve_side(label, instance, source, move, out, budget_seconds, root, timing):
    """Solve one side with the budget pipeline under <out>/<label>/ and validate its plan independently."""
    from fms.orchestration.snapshot import build_snapshot
    from fms.simulation.spacetime_replay import verify_bundle
    instance_hash = instance.content_hash()
    order_hash, model_hash = order_and_model_hashes(instance)
    hashes = dict(order_hash=order_hash, model_hash=model_hash)
    instance_path = out / ('%s_instance.json' % label)
    instance_path.write_text(json.dumps(instance.model_dump(mode='json'), indent=2))
    started = time.monotonic()
    run = _solve(instance_path, out / label, budget_seconds, root)
    timing['%s_solve_seconds' % label] = time.monotonic() - started
    (out / ('%s_solve.log' % label)).write_text(run.stdout + run.stderr)
    selection_path = out / label / 'budget_selection.json'
    bounds = bounds_from_selection(json.loads(selection_path.read_text())) if selection_path.exists() else []
    for entry in bounds:
        entry['scope'] = dict(instance_hash=instance_hash, objective='last_delivery_ticks')
    plan_path = out / label / 'plan.json'
    if run.returncode != 0 or not plan_path.exists():
        reason = 'solve exit %d' % run.returncode + ('' if plan_path.exists() else ' without plan.json')
        return empty_side(source, move, [reason], instance_hash, bounds, **hashes)
    bundle = verify_bundle(instance, json.loads(plan_path.read_text()), code_snapshot=build_snapshot())
    report = bundle['report']
    if not report.get('executable') or report.get('status') != 'SPATIOTEMPORAL_VALIDATED':
        return empty_side(source, move, ['independent replay: %s' % report.get('status')], instance_hash, bounds,
                          **hashes)
    side = dict(source=source, move=move, instance_hash=instance_hash, **hashes, validated=True, status='VALIDATED',
                reasons=[],
                plan=dict(path='%s/plan.json' % label, plan_hash=report['plan_hash'],
                          validation_status=report['status']),
                bounds=bounds)
    side.update(replay_metrics(instance, bundle))
    return side


def compare(a_path, out, budget_seconds, b_path=None, move_machine_id=None, x=None, y=None, root=None, html=False):
    """Write <out>/comparison.json (and <out>/comparison.html with html=True) and return (document, exit_code); ValueError on usage errors.

    Exit code 0 when both sides are VALIDATED, 3 when any side is NO_VALIDATED_PLAN.
    """
    from fms.domain.schemas import load_instance
    from fms.layout.move import move_machine
    from fms.layout.verdict import verdict
    started = time.monotonic()
    if (b_path is None) == (move_machine_id is None):
        raise ValueError('give exactly one of --b and --move-machine')
    if move_machine_id is not None and (x is None or y is None):
        raise ValueError('--move-machine needs --x and --y')
    if move_machine_id is None and (x is not None or y is not None):
        raise ValueError('--x/--y apply only with --move-machine')
    if budget_seconds is None or not math.isfinite(budget_seconds) or budget_seconds <= 0:
        raise ValueError('--budget-seconds must be a finite number of seconds greater than zero')
    out = Path(out)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError('--out must be a new or empty directory: %s' % out)
    root = Path.cwd() if root is None else Path(root)
    a = load_instance(Path(a_path))
    move = None
    if b_path is not None:
        b = load_instance(Path(b_path))
    else:
        moved = move_machine(a, move_machine_id, [x, y])
        b = moved['instance']
        move = dict(machine=move_machine_id, x=float(x), y=float(y), status=moved['status'], reasons=moved['reasons'])
    if b is not None:
        check_same_preset(a, b)
    out.mkdir(parents=True, exist_ok=True)
    timing = {}
    sides = dict(A=solve_side('A', a, 'file', None, out, budget_seconds, root, timing))
    if b is None:
        sides['B'] = empty_side('move', move, ['move %s: %s' % (move['status'], reason['code'])
                                               for reason in move['reasons']] or ['move %s' % move['status']])
    else:
        sides['B'] = solve_side('B', b, 'move' if move else 'file', move, out, budget_seconds, root, timing)
    timing['wall_seconds'] = time.monotonic() - started
    document = dict(schema_version=SCHEMA_VERSION, preset=preset(a, budget_seconds), sides=sides, timing=timing)
    document['verdict'] = verdict(document)
    (out / 'comparison.json').write_text(json.dumps(document, indent=2, sort_keys=True))
    if html:
        from fms.editor.report import render_report
        animations = {label: (out / label / 'animation.html').read_text(encoding='utf-8')
                      if side['validated'] and (out / label / 'animation.html').is_file() else None
                      for label, side in sides.items()}
        (out / 'comparison.html').write_text(render_report(document, animations), encoding='utf-8')
    return document, 0 if all(side['validated'] for side in sides.values()) else 3
