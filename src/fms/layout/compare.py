"""Compare two layouts (or one layout and one machine move) under a single evaluation preset (P16-T03).

Composes existing pieces only: ``load_instance``, ``move_machine``, the ``fms solve --profile auto
--budget-seconds W --decision both`` pipeline (run as a subprocess of the same interpreter), an independent
``verify_bundle`` replay of each plan and ``bundle_metrics``. It does not redefine movement, validation or
bounds. Wall-clock fields live only under the top-level ``timing`` key of ``comparison.json``.

Schema '2' (P16-T04): each side carries ``order_hash`` and ``model_hash`` (None without an instance), each bound
of a solved side carries its ``scope`` and the document carries ``verdict`` = ``fms.layout.verdict.verdict``.

Policy comparison (P17-T07a): ``--policy-b PICK:VEHICLE`` (and optionally ``--policy-a``) makes a side the same
instance as A executed with nominal S1 under those operation policies (``source='policy'``), judged by
``verify_execution``; such a side never runs ``fms solve`` and carries ``policy``, ``execution`` and
``operation_metrics``. In a policy comparison a plan side also carries ``policy=None`` and ``operation_metrics``.
Layout comparisons (``--b`` / ``--move-machine``) write exactly the same document as before.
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
# Names accepted today by fms.simulation.controller.run for pick_policy and vehicle_policy (P17-T02/T03).
PICK_POLICIES = ('oldest_request', 'blocking_buffer_first')
VEHICLE_POLICIES = ('nearest_free', 'earliest_completion')
S1_MAX_SECONDS = 10.
S1_MAX_EVENTS = 100000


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


def parse_policy(value, option):
    """(pick, vehicle) from 'PICK:VEHICLE'; ValueError on any other form or an unknown name."""
    parts = value.split(':') if isinstance(value, str) else []
    if len(parts) != 2:
        raise ValueError('%s must be PICK:VEHICLE with exactly one ":" (got %r)' % (option, value))
    pick, vehicle = parts
    if pick not in PICK_POLICIES:
        raise ValueError('%s: unknown pick policy %r (one of %s)' % (option, pick, ', '.join(PICK_POLICIES)))
    if vehicle not in VEHICLE_POLICIES:
        raise ValueError('%s: unknown vehicle policy %r (one of %s)' % (option, vehicle, ', '.join(VEHICLE_POLICIES)))
    return pick, vehicle


def _last_sink_end(events):
    ends = [event['timestamp'] for event in events
            if event['type'] == 'END' and (event.get('action') or {}).get('type') == 'D_sink']
    return int(max(ends)) if ends else None


def policy_side(label, instance, pick, vehicle, timing):
    """The same instance executed with nominal S1 under (pick, vehicle), judged by verify_execution (INV-007)."""
    from fms.simulation.controller import run
    from fms.simulation.strategies import S1_WORK_BUDGET
    from fms.validation.operation_metrics import operation_metrics
    from fms.validation.perturbations import verify_execution
    order_hash, model_hash = order_and_model_hashes(instance)
    started = time.monotonic()
    receipt = run(instance, {}, max_seconds=S1_MAX_SECONDS, max_events=S1_MAX_EVENTS, code_snapshot=None,
                  work_budget=S1_WORK_BUDGET, pick_policy=pick, vehicle_policy=vehicle)
    receipt = json.loads(json.dumps(receipt))
    timing['%s_execution_seconds' % label] = time.monotonic() - started
    reasons, check = [], None
    if isinstance(receipt.get('bundle'), dict):
        try:
            check = verify_execution(instance, receipt['bundle'])
        except Exception as exc:  # the checker does not accept what it cannot read
            reasons.append('verify_execution: %s: %s' % (type(exc).__name__, exc))
    check = check if isinstance(check, dict) else {}
    execution = dict(strategy='S1', status=receipt['status'], executable=check.get('executable') is True,
                     validation_status=check.get('status'), config={})
    if receipt['status'] != 'FEASIBLE':
        reasons.insert(0, 'S1 %s' % receipt['status'])
    elif not reasons and not (execution['executable'] and execution['validation_status'] == 'SPATIOTEMPORAL_VALIDATED'):
        reasons.append('independent execution check: %s' % execution['validation_status'])
    last_delivery = _last_sink_end(receipt['actual_trace']['events'])
    if not reasons and last_delivery is None:
        reasons.append('S1 execution without a D_sink END event')
    side = dict(source='policy', move=None, instance_hash=instance.content_hash(), order_hash=order_hash,
                model_hash=model_hash, validated=not reasons, status='NO_VALIDATED_PLAN' if reasons else 'VALIDATED',
                reasons=reasons, plan=None, bounds=[], policy=receipt.get('policies'), execution=execution)
    side.update({name: None for name in METRICS})
    if reasons:
        try:
            measured = operation_metrics(instance, receipt['actual_trace'], None, receipt.get('replans'))
        except Exception:  # an incomplete trace (e.g. a deadlock) may have no metrics
            measured = None
    else:
        side['last_delivery_ticks'] = last_delivery
        measured = operation_metrics(instance, receipt['actual_trace'], None, receipt.get('replans'))
    side['operation_metrics'] = json.loads(json.dumps(measured))
    return side


def _plan_operation_metrics(instance, plan, bundle):
    from fms.validation.operation_metrics import operation_metrics
    return json.loads(json.dumps(operation_metrics(instance, _plain(bundle['trace']), plan, None)))


def solve_side(label, instance, source, move, out, budget_seconds, root, timing, operation=False):
    """Solve one side with the budget pipeline under <out>/<label>/ and validate its plan independently.

    With ``operation`` (a policy comparison) the side also carries ``policy=None`` and ``operation_metrics``."""
    side = _solve_side(label, instance, source, move, out, budget_seconds, root, timing, operation)
    if operation:
        side.setdefault('operation_metrics', None)
        side['policy'] = None
    return side


def _solve_side(label, instance, source, move, out, budget_seconds, root, timing, operation):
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
    plan = json.loads(plan_path.read_text())
    bundle = verify_bundle(instance, plan, code_snapshot=build_snapshot())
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
    if operation:
        side['operation_metrics'] = _plan_operation_metrics(instance, plan, bundle)
    return side


def compare(a_path, out, budget_seconds, b_path=None, move_machine_id=None, x=None, y=None, root=None, html=False,
            policy_a=None, policy_b=None):
    """Write <out>/comparison.json (and <out>/comparison.html with html=True) and return (document, exit_code); ValueError on usage errors.

    Exit code 0 when both sides are VALIDATED, 3 when any side is NO_VALIDATED_PLAN.
    """
    from fms.domain.schemas import load_instance
    from fms.layout.move import move_machine
    from fms.layout.verdict import verdict
    started = time.monotonic()
    if sum(value is not None for value in (b_path, move_machine_id, policy_b)) != 1:
        raise ValueError('give exactly one of --b, --move-machine and --policy-b')
    if policy_a is not None and policy_b is None:
        raise ValueError('--policy-a applies only with --policy-b')
    policies = {label: parse_policy(value, '--policy-' + label.lower())
                for label, value in (('A', policy_a), ('B', policy_b)) if value is not None}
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
    if policies:
        b = a
    elif b_path is not None:
        b = load_instance(Path(b_path))
    else:
        moved = move_machine(a, move_machine_id, [x, y])
        b = moved['instance']
        move = dict(machine=move_machine_id, x=float(x), y=float(y), status=moved['status'], reasons=moved['reasons'])
    if b is not None:
        check_same_preset(a, b)
    out.mkdir(parents=True, exist_ok=True)
    timing = {}
    if 'A' in policies:
        sides = dict(A=policy_side('A', a, *policies['A'], timing))
    elif policies:
        sides = dict(A=solve_side('A', a, 'file', None, out, budget_seconds, root, timing, operation=True))
    else:
        sides = dict(A=solve_side('A', a, 'file', None, out, budget_seconds, root, timing))
    if policies:
        sides['B'] = policy_side('B', a, *policies['B'], timing)
    elif b is None:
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
                      if side['validated'] and side['source'] != 'policy'
                      and (out / label / 'animation.html').is_file() else None
                      for label, side in sides.items()}
        (out / 'comparison.html').write_text(render_report(document, animations), encoding='utf-8')
    return document, 0 if all(side['validated'] for side in sides.values()) else 3
