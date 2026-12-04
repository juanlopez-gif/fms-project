"""P12-T01: medición de selección de perfiles concurrentes (driver versionado).

Uso (cwd = raíz del árbol, sin state/):
  run_selection.py --python PY --out DIR [--only INSTANCIA:PERFIL:SEMILLA]...

Sin --only ejecuta el diseño completo (48 ejecuciones). Escribe DIR/manifest.json.
Solo stdlib + pyyaml. No modifica el planificador ni instances/.
"""
import hashlib
import itertools
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

INSTANCES = {'cell': 'instances/demo/cell.yaml', 'expanded': 'instances/demo/expanded.yaml'}
CONCURRENT = ['spatial-parallel', 'spatial-missions', 'spatial-portfolio']
BASELINE = 'spatial-decomposed'
SEEDS = [0, 1, 2, 3, 4]
BUDGET = {'type': 'wall_clock', 'routing_seconds': 60, 'max_iterations': 8, 'bound_seconds': 10,
          'per_run_timeout_seconds': 900}
SCHEMA = 'p12-selection-v1'
DRIVER = 'tools/p12_selection/run_selection.py'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_args(argv):
    python = out = None
    only = []
    argv = list(argv)
    while argv:
        tok = argv.pop(0)
        if tok not in ('--python', '--out', '--only') or not argv:
            sys.exit(f'uso: run_selection.py --python PY --out DIR [--only INSTANCIA:PERFIL:SEMILLA]... ({tok})')
        value = argv.pop(0)
        if tok == '--python':
            python = value
        elif tok == '--out':
            out = Path(value)
        else:
            only.append(value)
    if not python or out is None:
        sys.exit('faltan --python y/o --out')
    return python, out, only


def parse_only(specs):
    keys = []
    for spec in specs:
        parts = spec.split(':')
        if len(parts) != 3 or parts[0] not in INSTANCES or parts[1] not in CONCURRENT + [BASELINE] \
                or not parts[2].isdigit() or int(parts[2]) not in SEEDS:
            sys.exit(f'--only inválido: {spec}')
        keys.append((parts[0], parts[1], int(parts[2])))
    return keys


def design():
    runs = [(i, p, s, 1) for i in INSTANCES for p in CONCURRENT + [BASELINE] for s in SEEDS]
    runs += [(i, p, 0, 2) for i in INSTANCES for p in CONCURRENT + [BASELINE]]
    return runs


def run_cmd(cmd, cwd, env, timeout=None):
    """Devuelve (exit, stdout, stderr, timed_out, wall)."""
    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr, False, time.perf_counter() - start
    except subprocess.TimeoutExpired as exc:
        err = exc.stderr.decode(errors='replace') if isinstance(exc.stderr, bytes) else (exc.stderr or '')
        return None, '', err, True, time.perf_counter() - start


def loads(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def job_overlap_pairs(plan):
    spans = {}
    for action in plan.get('actions') or []:
        if action.get('presence', True) is False or action.get('job_id') is None:
            continue
        s, e = action.get('start'), action.get('end')
        if s is None or e is None:
            continue
        lo, hi = spans.get(action['job_id'], (s, e))
        spans[action['job_id']] = (min(lo, s), max(hi, e))
    return sum(1 for (a, b) in itertools.combinations(spans.values(), 2) if min(a[1], b[1]) > max(a[0], b[0]))


def main():
    python, out, only = parse_args(sys.argv[1:])
    tree = Path.cwd().resolve()
    if (tree / 'state').exists():
        sys.exit('refusing to run: tree contains state/')
    keys = parse_only(only)
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True, check=True)
    fms_file, ortools_version, python_version = probe.stdout.split()
    if tree / 'src' not in Path(fms_file).resolve().parents:
        sys.exit(f'fms imported from outside {tree}/src: {fms_file}')
    git = lambda *a: subprocess.run(['git', *a], cwd=tree, capture_output=True, text=True)  # noqa: E731
    commit = git('rev-parse', 'HEAD').stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        sys.exit('no se pudo obtener git rev-parse HEAD')
    if git('status', '--porcelain', '--', 'src', 'instances', 'tools/p12_selection').stdout.strip():
        sys.exit('src/instances/tools/p12_selection con cambios sin commitear: abortando')

    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='p12_selection_'))
    cli = [python, '-m', 'fms.cli']

    instances, variants = {}, {}
    for name, rel in INSTANCES.items():
        code, stdout, _, _, _ = run_cmd(cli + ['validate-instance', '--instance', rel], tree, env)
        instances[name] = dict(path=rel, sha256=sha256(tree / rel), instance_hash=(loads(stdout) or {}).get('instance_hash'))

    def variant(name, seed):
        if (name, seed) not in variants:
            raw = yaml.safe_load((tree / INSTANCES[name]).read_text())
            raw.setdefault('solver_config', {})['random_seed'] = seed
            raw.setdefault('seeds', {})['solver'] = seed
            path = work / 'variants' / f'{name}_seed{seed}.yaml'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump(raw, sort_keys=True))
            _, stdout, _, _, _ = run_cmd(cli + ['validate-instance', '--instance', str(path)], tree, env)
            variants[(name, seed)] = (path, sha256(path), (loads(stdout) or {}).get('instance_hash'))
        return variants[(name, seed)]

    plan_keys = design()
    if keys:
        plan_keys = [(i, p, s, 1) for (i, p, s) in keys]
    runs = []
    for inst, prof, seed, repeat in plan_keys:
        path, ysha, vhash = variant(inst, seed)
        dest = work / 'out' / f'{inst}_{prof}_s{seed}_r{repeat}'
        cmd = cli + ['solve', '--profile', prof, '--instance', str(path), '--out', str(dest),
                     '--routing-seconds', str(BUDGET['routing_seconds']), '--max-iterations', str(BUDGET['max_iterations'])]
        if prof in CONCURRENT:
            cmd += ['--bound-seconds', str(BUDGET['bound_seconds'])]
        code, stdout, stderr, timed_out, wall = run_cmd(cmd, tree, env, BUDGET['per_run_timeout_seconds'])
        res = loads(stdout) if not timed_out else None
        res = res if isinstance(res, dict) else {}
        row = dict(instance=inst, profile=prof, seed=seed, repeat=repeat, variant_instance_hash=vhash,
                   variant_yaml_sha256=ysha, solve_exit_code=code, timed_out=timed_out,
                   status=None if timed_out else res.get('status'),
                   makespan=None if timed_out else res.get('objective'),
                   movement=None if timed_out else res.get('movement_objective'),
                   executable=False if timed_out else res.get('executable') is True,
                   verify_exit_code=None, verify_valid=None, lower_bound_ticks=None, lower_bound_method=None,
                   gap=None, job_overlap_pairs=None, plan_hash=None, wall_seconds=round(wall, 3),
                   stderr_tail=stderr[-400:] if (timed_out or code != 0) else '')
        plan_path = dest / 'plan.json'
        if plan_path.exists():
            vcode, vout, _, _, _ = run_cmd(cli + ['verify', '--instance', str(path), '--plan', str(plan_path)], tree, env)
            row['verify_exit_code'] = vcode
            vdata = loads(vout)
            row['verify_valid'] = vdata.get('valid') if isinstance(vdata, dict) else None
            plan = loads(plan_path.read_text())
            if isinstance(plan, dict):
                row['job_overlap_pairs'] = job_overlap_pairs(plan)
        cert_path = dest / 'makespan_certificate.json'
        if cert_path.exists():
            cert = loads(cert_path.read_text()) or {}
            lb = cert.get('lower_bound') or {}
            row['lower_bound_ticks'] = lb.get('lower_bound_ticks')
            row['lower_bound_method'] = lb.get('method')
            row['plan_hash'] = cert.get('plan_hash')
        if row['executable'] and prof in CONCURRENT and isinstance(row['lower_bound_ticks'], int) \
                and isinstance(row['makespan'], int):
            row['gap'] = (row['makespan'] - row['lower_bound_ticks']) / max(1, row['makespan'])
        runs.append(row)

    summary = {}
    for inst in INSTANCES:
        summary[inst] = {}
        for prof in CONCURRENT + [BASELINE]:
            sel = [r for r in runs if r['instance'] == inst and r['profile'] == prof and r['repeat'] == 1]
            ms = sorted(r['makespan'] for r in sel if r['executable'] is True and r['verify_valid'] is True)
            summary[inst][prof] = dict(n=len(sel), n_executable=len(ms), makespan_min=ms[0] if ms else None,
                                       makespan_median=statistics.median(ms) if ms else None,
                                       makespan_max=ms[-1] if ms else None)
    files = {str(p.relative_to(out)): sha256(p) for p in sorted(out.rglob('*')) if p.is_file() and p.name != 'manifest.json'}
    manifest = dict(schema=SCHEMA, commit=commit, driver=DRIVER, driver_sha256=sha256(tree / DRIVER),
                    requirements_lock_sha256=sha256(tree / 'requirements.lock'), ortools=ortools_version,
                    python=python_version, budget=BUDGET, profiles=CONCURRENT, baseline_profile=BASELINE,
                    seeds=SEEDS, instances=instances, runs=runs, summary=summary, files=files)
    leftovers = [str(p) for p in tree.rglob('solver_budget*.json')] + ([str(tree / 'state')] if (tree / 'state').exists() else [])
    if leftovers:
        sys.exit(f'ficheros solver_budget*/state en el árbol: {leftovers}')
    (out / 'manifest.json').write_text(json.dumps(manifest, sort_keys=True, indent=None) + '\n')


if __name__ == '__main__':
    main()
