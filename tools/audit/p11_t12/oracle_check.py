"""P11-T12 audit tool (not maintained): oracle (12,4)->(13,5) cross-check.

Builds, for one source tree, the exact instance of
tests/unit/test_spacetime_enumeration.py::test_service_yaw_uses_declared_orientation_tolerance
(tiny() of that tree, vehicles[0].profile motion=differential, turn_seconds=1.0,
source_dock yaw=required_yaw, yaw_tolerance=0.0) for required_yaw in {5e-11, 5e-10}
and records (objective, movement_objective) from:
  enum   -> fms.validation.spacetime_enumeration.enumerate_joint of the tree
  solve  -> fms.routing.spacetime_model.solve (spatial-reference) of the tree
  verify -> fms.simulation.spacetime_replay.verify_bundle of the tree (if present)

Run it with the tree's own environment, cwd inside a clone WITHOUT state/:
  PYTHONPATH=<clone>/src python oracle_check.py --tree <clone> --label <sha> [--dump DIR] [--out FILE]
--dump writes instance_<yaw>.json and graph_<yaw>.json (plain data) that
standalone_enum.py reads; it never imports fms.
"""
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

YAWS = (5e-11, 5e-10)


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'))


def parse_opts(spec, argv=None):
    """Minimal '--name value' option parser for this audit script.

    spec maps an option name to (kind, required); kind is 'str', 'list' (repeatable float) or 'flag'.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    vals = {k: [] if kind == 'list' else False if kind == 'flag' else None for k, (kind, _) in spec.items()}
    while argv:
        tok = argv.pop(0)
        key = tok[2:].replace('-', '_') if tok.startswith('--') else None
        if key not in spec:
            sys.exit(f'unknown argument: {tok}')
        kind = spec[key][0]
        if kind == 'flag':
            vals[key] = True
            continue
        if not argv:
            sys.exit(f'missing value for {tok}')
        value = argv.pop(0)
        if kind == 'list':
            vals[key].append(float(value))
        else:
            vals[key] = value
    missing = [k for k, (_, req) in spec.items() if req and vals[k] in (None, [])]
    if missing:
        sys.exit('missing required options: ' + ', '.join('--' + k for k in missing))
    return SimpleNamespace(**vals)


def main():
    args = parse_opts({'tree': ('str', True), 'label': ('str', True), 'dump': ('str', False), 'out': ('str', False)})
    tree = Path(args.tree).resolve()
    if (tree / 'state').exists() or (Path.cwd() / 'state').exists():
        sys.exit('refusing to run: a state/ directory exists in the tree or cwd')
    sys.path.insert(0, str(tree / 'src'))
    import fms
    import ortools
    fms_file = Path(fms.__file__).resolve()
    if tree not in fms_file.parents:
        sys.exit(f'fms imported from outside the tree: {fms_file}')
    from fms.domain.schemas import Instance, load_instance
    from fms.routing.graph import build_graph
    from fms.validation.spacetime_enumeration import enumerate_joint
    from fms.routing.spacetime_model import solve
    try:
        from fms.simulation.spacetime_replay import verify_bundle
    except ImportError:
        verify_bundle = None

    rows = []
    for required_yaw in YAWS:
        # Same construction as the test of the tree (tiny() + mutation).
        raw = load_instance(tree / 'instances/tiny/p6_joint.json').model_dump()
        raw = Instance.model_validate(raw).model_dump()
        raw['vehicles'][0]['profile'].update(motion='differential', turn_seconds=1.)
        for dock in raw['docks']:
            if dock['id'] == 'source_dock':
                dock.update(yaw=required_yaw, yaw_tolerance=0.)
        instance = Instance.model_validate(raw)
        graphs = {v.id: build_graph(instance, v) for v in instance.vehicles}
        instance_json = json.loads(instance.model_dump_json())
        graph_hash = hashlib.sha256(canonical(graphs).encode()).hexdigest()
        if args.dump:
            out = Path(args.dump)
            out.mkdir(parents=True, exist_ok=True)
            (out / f'instance_{required_yaw!r}.json').write_text(json.dumps(instance_json, indent=1))
            (out / f'graph_{required_yaw!r}.json').write_text(json.dumps(graphs, indent=1))
        base = dict(tree=args.label, required_yaw=required_yaw,
                    instance_hash=instance.content_hash(), graph_sha256=graph_hash)
        result = enumerate_joint(instance, graphs)
        rows.append(dict(base, method='enum', status=result['status'],
                         exhaustive=result['exhaustive'], objective=result['objective'],
                         movement_objective=result['secondary_objective'], executable=None))
        plan = solve(instance, graphs=graphs, root=tree)
        executable = None
        violations = None
        verify_note = 'verify_bundle not present in tree'
        if verify_bundle is not None and plan.status in ('OPTIMAL', 'FEASIBLE'):
            report = verify_bundle(instance, plan)['report']
            executable = bool(report['executable'])
            violations = sorted({d.get('code') for d in report.get('diagnostics', []) if isinstance(d, dict)})
            verify_note = 'verify_bundle(instance, plan)["report"]["executable"]'
        rows.append(dict(base, method='solve', status=plan.status, objective=plan.objective,
                         movement_objective=plan.movement_objective, executable=executable,
                         replay_status=None if violations is None else report.get('status'),
                         replay_violation_codes=violations, executable_source=verify_note))
    payload = dict(tree=args.label, python=sys.version.split()[0], ortools=ortools.__version__,
                   fms_file=str(fms_file.relative_to(tree)), rows=rows)
    text = json.dumps(payload, indent=1)
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == '__main__':
    main()
