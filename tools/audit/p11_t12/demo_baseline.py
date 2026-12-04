"""P11-T12 audit tool (not maintained): demo baseline of a tree with the CLI defaults.

Runs, with the given interpreter and cwd = a temporary copy of the tree
WITHOUT state/:
  fms validate-instance --instance instances/demo/<demo>.yaml
  fms solve --instance instances/demo/<demo>.yaml --out <tmp>/out/<demo>_r<k>   (k = 1, 2)
  fms verify --instance instances/demo/<demo>.yaml --plan <out>/plan.json
and records status (not reinterpreted), makespan, movement, executable of
spatial_report.json, exit codes, default profile, seed/limits of the instance
solver_config, instance hash and wall time (outside any hash).

Usage: python demo_baseline.py --tree <copy> --label <sha> --python <venv python> --work <tmpdir> [--out FILE]
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

DEMOS = ['cell', 'expanded']


def run(cmd, cwd, env):
    start = time.perf_counter()
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    wall = time.perf_counter() - start
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        data = None
    return dict(exit_code=proc.returncode, wall_seconds=round(wall, 3), json=data,
                stderr_tail=proc.stderr[-400:] if proc.returncode else '')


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
    args = parse_opts({'tree': ('str', True), 'label': ('str', True), 'python': ('str', True), 'work': ('str', True), 'out': ('str', False)})
    tree = Path(args.tree).resolve()
    work = Path(args.work).resolve()
    if (tree / 'state').exists():
        sys.exit('refusing to run: tree contains state/')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([args.python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True, check=True)
    fms_file, ortools_version, python_version = probe.stdout.split()
    if tree not in Path(fms_file).resolve().parents:
        sys.exit(f'fms imported from outside the tree: {fms_file}')
    import yaml  # available in the tree environment (pyyaml is a dependency)
    cli = [args.python, '-m', 'fms.cli']
    demos = {}
    for demo in DEMOS:
        rel = f'instances/demo/{demo}.yaml'
        raw = yaml.safe_load((tree / rel).read_text())
        validate = run(cli + ['validate-instance', '--instance', rel], tree, env)
        runs = []
        for k in (1, 2):
            out = work / 'out' / f'{demo}_r{k}'
            solve = run(cli + ['solve', '--instance', rel, '--out', str(out)], tree, env)
            report = json.loads((out / 'spatial_report.json').read_text()) if (out / 'spatial_report.json').exists() else {}
            plan = (out / 'plan.json')
            verify = run(cli + ['verify', '--instance', rel, '--plan', str(plan)], tree, env) if plan.exists() else None
            s = solve['json'] or {}
            runs.append(dict(
                solve_exit_code=solve['exit_code'], status=s.get('status'), makespan=s.get('objective'),
                movement=s.get('movement_objective'), best_bound=s.get('best_bound'), profile=s.get('profile'),
                method=s.get('method'), solve_reported_executable=s.get('executable'),
                spatial_report_executable=report.get('executable'), spatial_report_status=report.get('status'),
                verify_exit_code=None if verify is None else verify['exit_code'],
                verify_summary=None if verify is None or not isinstance(verify['json'], dict) else dict(
                    valid=verify['json'].get('valid'), executable=verify['json'].get('executable'),
                    scope=verify['json'].get('scope'), geometry_validated=verify['json'].get('geometry_validated'),
                    violations=len(verify['json'].get('violations') or []),
                    diagnostics=len(verify['json'].get('diagnostics') or [])),
                code_snapshot=s.get('code_snapshot'), wall_seconds=solve['wall_seconds'],
                stderr_tail=solve['stderr_tail']))
        demos[demo] = dict(
            instance=rel, instance_hash=(validate['json'] or {}).get('instance_hash'),
            validate_exit_code=validate['exit_code'],
            validate_valid=(validate['json'] or {}).get('valid'),
            default_solver_profile=raw.get('default_solver_profile'),
            cli_profile_argument='auto (default of fms solve --profile)',
            solver_config=raw.get('solver_config'), seeds=raw.get('seeds'),
            spatial_config=raw.get('spatial_config'), horizon=raw.get('horizon'),
            runs=runs,
            deterministic_makespan=len({r['makespan'] for r in runs}) == 1,
            deterministic_status=len({r['status'] for r in runs}) == 1)
    ledgers = [str(p.relative_to(tree)) for p in tree.rglob('solver_budget*.json')]
    payload = dict(tree=args.label, python=python_version, ortools=ortools_version,
                   fms_file=str(Path(fms_file).resolve().relative_to(tree)),
                   state_dir_created=(tree / 'state').exists() or (work / 'state').exists(),
                   budget_ledgers_found=ledgers, demos=demos,
                   note='wall_seconds are informative and excluded from any hash')
    text = json.dumps(payload, indent=1)
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == '__main__':
    main()
