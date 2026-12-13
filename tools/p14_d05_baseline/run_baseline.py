"""P14-T00d: línea base D-02 de las demos cell_d05 / expanded_d05 (D-05) y guardrails propios.

Uso (cwd = raíz del árbol, sin state/):
  run_baseline.py --python PY [--out results/p14_d05_baseline]

Diseño: 2 instancias x semillas 0-4 (repeat=0) + semilla 0 (repeat=1) = 12 ejecuciones, secuenciales.
Invocación por ejecución, sin más opciones (camino por defecto):
  PY -m fms.cli solve --instance <yaml> --out <dir>   y   PY -m fms.cli verify --instance <yaml> --plan <dir>/plan.json
Semilla 0 = YAML versionado; semilla s>0 = copia temporal (fuera del árbol) con solver_config.random_seed = s
y seeds.solver = s. Regla de guardrail congelada: makespan_max = (11*max + 9)//10 = ceil(1.10*max).
Solo stdlib + pyyaml.
"""
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import yaml

SCHEMA = 'p14-d05-baseline-v1'
DRIVER = 'tools/p14_d05_baseline/run_baseline.py'
INSTANCES = {'cell_d05': 'instances/demo/cell_d05.yaml', 'expanded_d05': 'instances/demo/expanded_d05.yaml'}
DESIGN = [(s, 0) for s in range(5)] + [(0, 1)]
TIMEOUT_S = 1200


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def loads_file(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def run(cmd, cwd, env, timeout=None):
    start = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stderr, time.perf_counter() - start
    except subprocess.TimeoutExpired:
        return None, 'timeout', time.perf_counter() - start


def parse_args(argv):
    python, out = None, Path('results/p14_d05_baseline')
    argv = list(argv)
    while argv:
        tok = argv.pop(0)
        if tok not in ('--python', '--out') or not argv:
            sys.exit(f'uso: run_baseline.py --python PY [--out DIR] ({tok})')
        value = argv.pop(0)
        if tok == '--python':
            python = value
        else:
            out = Path(value)
    if not python:
        sys.exit('falta --python')
    return python, out


def main():
    python, out = parse_args(sys.argv[1:])
    tree = Path.cwd().resolve()
    if (tree / 'state').exists():
        sys.exit('refusing to run: tree contains state/')
    git = lambda *a: subprocess.run(['git', *a], cwd=tree, capture_output=True, text=True)  # noqa: E731
    commit = git('rev-parse', 'HEAD').stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        sys.exit('no se pudo obtener git rev-parse HEAD')
    if git('status', '--porcelain', '--', 'src', 'instances', 'tools/p14_d05_baseline').stdout.strip():
        sys.exit('src/instances/tools/p14_d05_baseline con cambios sin commitear: abortando')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'))
    probe = subprocess.run([python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True, check=True)
    fms_file, ortools_version, python_version = probe.stdout.split()
    if tree / 'src' not in Path(fms_file).resolve().parents:
        sys.exit(f'fms importado fuera de {tree}/src: {fms_file}')
    out = out if out.is_absolute() else tree / out
    work = Path(tempfile.mkdtemp(prefix='p14_d05_'))
    if tree in work.parents:
        sys.exit('el temporal no puede estar dentro del árbol')
    cli = [python, '-m', 'fms.cli']

    def variant(name, seed):
        if seed == 0:
            return tree / INSTANCES[name]
        raw = yaml.safe_load((tree / INSTANCES[name]).read_text())
        raw.setdefault('solver_config', {})['random_seed'] = seed
        raw.setdefault('seeds', {})['solver'] = seed
        p = work / 'variants' / f'{name}_seed{seed}.yaml'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(yaml.safe_dump(raw, sort_keys=True))
        return p

    rows = []
    for name in INSTANCES:
        for seed, repeat in DESIGN:
            path = variant(name, seed)
            dest = work / 'out' / f'{name}_s{seed}_r{repeat}'
            code, stderr, wall = run(cli + ['solve', '--instance', str(path), '--out', str(dest)], tree, env, TIMEOUT_S)
            plan = loads_file(dest / 'plan.json') or {}
            metrics = loads_file(dest / 'metrics.json') or {}
            report = loads_file(dest / 'spatial_report.json') or {}
            cert = loads_file(dest / 'makespan_certificate.json') or {}
            vcode = None
            if (dest / 'plan.json').exists():
                vcode, _, _ = run(cli + ['verify', '--instance', str(path), '--plan', str(dest / 'plan.json')], tree, env)
            row = dict(instance=name, seed=seed, repeat=repeat, solve_exit_code=code, status=plan.get('status'),
                       makespan=metrics.get('makespan'),
                       lower_bound_ticks=(cert.get('lower_bound') or {}).get('lower_bound_ticks'),
                       executable=report.get('executable') is True, trace_status=report.get('trace_status'),
                       verify_exit_code=vcode, plan_hash=report.get('plan_hash'), instance_sha256=sha256(path),
                       wall_seconds=round(wall, 3))
            rows.append(row)
            print(json.dumps(row), flush=True)

    summary, guardrails = {}, {}
    for name in INSTANCES:
        sel = [r for r in rows if r['instance'] == name]
        ms0 = [r['makespan'] for r in sel if r['repeat'] == 0]
        first = next(r for r in sel if r['seed'] == 0 and r['repeat'] == 0)
        mx = max(r['makespan'] for r in sel)
        summary[name] = dict(n_runs=len(sel), min=min(ms0), median=int(statistics.median(ms0)), max=mx,
                             lower_bound_ticks=first['lower_bound_ticks'])
        guardrails[name] = dict(makespan_max=(11 * mx + 9) // 10, measured_max=mx)
    leftovers = [str(p) for p in tree.rglob('solver_budget*.json')]
    if leftovers or (tree / 'state').exists():
        sys.exit(f'ficheros solver_budget*/state en el árbol: {leftovers}')
    manifest = dict(
        schema=SCHEMA, adr='D-05', reason='D-05: separación entre brazos', measured_on=date.today().isoformat(),
        provenance=dict(commit=commit, ortools=ortools_version, python=python_version, driver=DRIVER),
        method=dict(profile='spatial-portfolio', portfolio_strategy='portfolio',
                    invocation='fms solve --instance <instance> --out <dir>'),
        guardrail_rule='ceil(1.10 * max_makespan)',
        instances={n: dict(path=p, sha256=sha256(tree / p)) for n, p in INSTANCES.items()},
        runs=rows, summary=summary, guardrails=guardrails)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps(dict(summary=summary, guardrails=guardrails)))


if __name__ == '__main__':
    main()
