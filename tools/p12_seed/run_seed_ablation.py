"""P12-T07: ablación de la búsqueda de la semilla de producción (driver versionado).

Uso (cwd = raíz del árbol de la rama, sin state/):
  run_seed_ablation.py --python PY [--out results/p12_seed]

Brazos: first_solution y to_limit (decomposed.SEED_SEARCH fijado en proceso por un
envoltorio `python -c`; sin flag de CLI ni campo de configuración). Diseño: 2 instancias
x 2 brazos x 5 semillas (repeat=0) + repeat=1 de la semilla 0 = 24 ejecuciones.
La semilla 0 usa instances/demo/<n>.yaml sin reescribir; 1-4, copias en un temporal.
Escribe OUT/manifest.json (schema p12-seed-v1) con la decisión de la regla congelada.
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
from pathlib import Path

import yaml

SCHEMA = 'p12-seed-v1'
DRIVER = 'tools/p12_seed/run_seed_ablation.py'
INSTANCES = {'cell': 'instances/demo/cell.yaml', 'expanded': 'instances/demo/expanded.yaml'}
ARMS = ('first_solution', 'to_limit')
SEEDS = (0, 1, 2, 3, 4)
GUARD = {'cell': 165, 'expanded': 285}
BUDGET = dict(profile='spatial-portfolio', portfolio_strategy='portfolio', routing_seconds=60,
              max_iterations=8, bound_seconds=10, budget_type='deterministic', timeout_s=1200)
RULE = ("Con las filas repeat=0: para cada instancia i en {cell, expanded} y brazo, valido = las 5 filas "
        "FEASIBLE, executable, verify_valid y makespan entero. to_limit se ADOPTA (SEED_SEARCH='to_limit') "
        "si y solo si para AMBAS instancias ambos brazos son validos, mediana(to_limit) <= "
        "mediana(first_solution) y max(to_limit) <= umbral D-02 (cell 165, expanded 285). Si se adopta: "
        "scientific_result POSITIVE si en alguna instancia la mediana es estrictamente menor, si no "
        "INCONCLUSIVE. Si no se adopta: SEED_SEARCH='first_solution' y scientific_result NEGATIVE. "
        "La regla no se ajusta tras medir.")
WRAPPER = ('import sys; import fms.routing.decomposed as d; d.SEED_SEARCH = sys.argv[1]; '
           'from fms.cli import main; sys.exit(main(sys.argv[2:]))')
# plan_hash = plan_digest (identidad completa; incluye code_snapshot = hash de todo el árbol).
# plan_hash_nocode = digest(logical_plan) sin las claves code_snapshot/source_plan_hash
# (recursivamente en dicts y listas): identidad del plan independiente del árbol de ficheros.
DIGEST = '''
import json, sys
from fms.validation.spacetime import digest, logical_plan, plan_digest
DROP = ('code_snapshot', 'source_plan_hash')
def strip(node):
    if isinstance(node, dict):
        return {k: strip(v) for k, v in node.items() if k not in DROP}
    if isinstance(node, list):
        return [strip(v) for v in node]
    return node
plan = json.load(open(sys.argv[1]))
print(plan_digest(plan))
print(digest(strip(logical_plan(plan))))
'''


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def loads(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def run(cmd, cwd, env, timeout=None):
    start = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr, False, time.perf_counter() - start
    except subprocess.TimeoutExpired:
        return None, '', '', True, time.perf_counter() - start


def find_seed(node):
    """First production-seed metadata (dict with 'seed_search') in a deterministic walk."""
    if isinstance(node, dict):
        if 'seed_search' in node:
            return node
        for key in sorted(node, key=lambda k: (k != 'production_seed', str(k))):
            got = find_seed(node[key])
            if got is not None:
                return got
    elif isinstance(node, list):
        for item in node:
            got = find_seed(item)
            if got is not None:
                return got
    return None


def decide(rows):
    """Regla congelada (contrato P12-T07). Devuelve (adopted, scientific_result, summary)."""
    summary, ok_all, strict = {}, True, False
    for inst in INSTANCES:
        summary[inst] = {}
        for arm in ARMS:
            sel = [r for r in rows if r['instance'] == inst and r['arm'] == arm and r['repeat'] == 0]
            ms = [r['makespan'] for r in sel]
            valid = len(sel) == len(SEEDS) and all(
                r['status'] == 'FEASIBLE' and r['executable'] is True and r['verify_valid'] is True
                and isinstance(r['makespan'], int) and not isinstance(r['makespan'], bool) for r in sel)
            lbs = sorted({r['lower_bound_ticks'] for r in sel if r['lower_bound_ticks'] is not None})
            summary[inst][arm] = dict(n=len(sel), valid=valid, median=statistics.median(ms) if valid else None,
                                      min=min(ms) if valid else None, max=max(ms) if valid else None,
                                      makespans=ms, lower_bound_ticks=lbs)
        a, b = summary[inst]['first_solution'], summary[inst]['to_limit']
        if not (a['valid'] and b['valid'] and b['median'] <= a['median'] and b['max'] <= GUARD[inst]):
            ok_all = False
        elif b['median'] < a['median']:
            strict = True
    if not ok_all:
        return 'first_solution', 'NEGATIVE', summary
    return 'to_limit', ('POSITIVE' if strict else 'INCONCLUSIVE'), summary


def parse_args(argv):
    python, out = None, Path('results/p12_seed')
    argv = list(argv)
    while argv:
        tok = argv.pop(0)
        if tok not in ('--python', '--out') or not argv:
            sys.exit(f'uso: run_seed_ablation.py --python PY [--out DIR] ({tok})')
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
    if git('status', '--porcelain', '--', 'src', 'instances', 'tools/p12_seed').stdout.strip():
        sys.exit('src/instances/tools/p12_seed con cambios sin commitear: abortando')
    env = dict(os.environ, PYTHONPATH=str(tree / 'src'), PYTHONHASHSEED='1')
    probe = subprocess.run([python, '-c', 'import fms,ortools,sys;print(fms.__file__);print(ortools.__version__);'
                            'print(sys.version.split()[0])'], cwd=tree, env=env, capture_output=True, text=True, check=True)
    fms_file, ortools_version, python_version = probe.stdout.split()
    if tree / 'src' not in Path(fms_file).resolve().parents:
        sys.exit(f'fms importado fuera de {tree}/src: {fms_file}')
    out = (tree / out).resolve() if not out.is_absolute() else out
    work = Path(tempfile.mkdtemp(prefix='p12_seed_'))
    if tree in work.parents:
        sys.exit('el temporal no puede estar dentro del árbol')
    cli = [python, '-m', 'fms.cli']

    instance_hashes = {}
    for name, rel in INSTANCES.items():
        _, stdout, _, _, _ = run(cli + ['validate-instance', '--instance', rel], tree, env)
        instance_hashes[name] = dict(path=rel, sha256=sha256(tree / rel),
                                     instance_hash=(loads(stdout) or {}).get('instance_hash'))

    variants = {}

    def variant(name, seed):
        if (name, seed) not in variants:
            if seed == 0:
                path, label = INSTANCES[name], INSTANCES[name]
            else:
                raw = yaml.safe_load((tree / INSTANCES[name]).read_text())
                raw.setdefault('solver_config', {})['random_seed'] = seed
                raw.setdefault('seeds', {})['solver'] = seed
                p = work / 'variants' / f'{name}_seed{seed}.yaml'
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(yaml.safe_dump(raw, sort_keys=True))
                path, label = str(p), f'<tmp>/variants/{name}_seed{seed}.yaml'
            _, stdout, _, _, _ = run(cli + ['validate-instance', '--instance', path], tree, env)
            variants[(name, seed)] = dict(path=path, label=label, yaml_sha256=sha256(tree / path),
                                          instance_hash=(loads(stdout) or {}).get('instance_hash'))
        return variants[(name, seed)]

    design = [(i, a, s, 0) for i in INSTANCES for a in ARMS for s in SEEDS]
    design += [(i, a, 0, 1) for i in INSTANCES for a in ARMS]
    rows = []
    for inst, arm, seed, repeat in design:
        v = variant(inst, seed)
        dest = work / 'out' / f'{inst}_{arm}_s{seed}_r{repeat}'
        cmd = [python, '-c', WRAPPER, arm, '--root', str(tree), 'solve', '--profile', BUDGET['profile'],
               '--portfolio-strategy', BUDGET['portfolio_strategy'], '--instance', v['path'],
               '--routing-seconds', str(BUDGET['routing_seconds']), '--max-iterations', str(BUDGET['max_iterations']),
               '--bound-seconds', str(BUDGET['bound_seconds']), '--out', str(dest)]
        code, stdout, stderr, timed_out, wall_s = run(cmd, tree, env, BUDGET['timeout_s'])
        row = dict(instance=inst, arm=arm, seed=seed, repeat=repeat, instance_file=v['label'],
                   variant_yaml_sha256=v['yaml_sha256'], variant_instance_hash=v['instance_hash'],
                   solve_exit_code=code, timed_out=timed_out, status=None, makespan=None,
                   lower_bound_ticks=None, executable=False, verify_exit_code=None, verify_valid=None,
                   plan_hash=None, plan_hash_nocode=None, seed_search=None, seed_status=None, seed_objective=None,
                   seed_limit_seconds=None, wall_seconds=round(wall_s, 3),
                   stderr_tail=stderr[-400:] if (timed_out or code != 0) else '')
        plan_path = dest / 'plan.json'
        plan = loads(plan_path.read_text()) if plan_path.exists() else None
        if isinstance(plan, dict):
            row['status'], row['makespan'] = plan.get('status'), plan.get('objective')
            seed_meta = find_seed(plan.get('metadata', {})) or {}
            row['seed_search'] = seed_meta.get('seed_search')
            row['seed_status'] = seed_meta.get('status')
            row['seed_objective'] = seed_meta.get('objective')
            row['seed_limit_seconds'] = seed_meta.get('seed_limit_seconds')
            dig = subprocess.run([python, '-c', DIGEST, str(plan_path)], cwd=tree, env=env, capture_output=True, text=True)
            hashes = dig.stdout.split()
            if dig.returncode == 0 and len(hashes) == 2:
                row['plan_hash'], row['plan_hash_nocode'] = hashes
            vcode, vout, _, _, _ = run(cli + ['verify', '--instance', v['path'], '--plan', str(plan_path)], tree, env)
            row['verify_exit_code'] = vcode
            vdata = loads(vout)
            row['verify_valid'] = vdata.get('valid') if isinstance(vdata, dict) else None
        rep_path = dest / 'spatial_report.json'
        rep = loads(rep_path.read_text()) if rep_path.exists() else None
        row['executable'] = isinstance(rep, dict) and rep.get('executable') is True
        cert_path = dest / 'makespan_certificate.json'
        cert = loads(cert_path.read_text()) if cert_path.exists() else None
        if isinstance(cert, dict):
            row['lower_bound_ticks'] = (cert.get('lower_bound') or {}).get('lower_bound_ticks')
        rows.append(row)
        print(json.dumps({k: row[k] for k in ('instance', 'arm', 'seed', 'repeat', 'status', 'makespan',
                                              'lower_bound_ticks', 'verify_valid', 'seed_search', 'seed_objective',
                                              'wall_seconds')}), flush=True)

    adopted, scientific, summary = decide(rows)
    leftovers = [str(p) for p in tree.rglob('solver_budget*.json')] + ([str(tree / 'state')] if (tree / 'state').exists() else [])
    if leftovers:
        sys.exit(f'ficheros solver_budget*/state en el árbol: {leftovers}')
    manifest = dict(
        schema=SCHEMA, arms=list(ARMS), seeds=list(SEEDS), seed_limit_seconds=5.0, guardrails=GUARD,
        budget=BUDGET, runs=rows, summary=summary,
        provenance=dict(commit=commit, requirements_lock_sha256=sha256(tree / 'requirements.lock'),
                        ortools_version=ortools_version, python_version=python_version,
                        instance_hashes=instance_hashes, driver=DRIVER, driver_sha256=sha256(tree / DRIVER),
                        variants={f'{k[0]}:{k[1]}': dict(file=v['label'], yaml_sha256=v['yaml_sha256'],
                                                         instance_hash=v['instance_hash'])
                                  for k, v in sorted(variants.items())}),
        decision=dict(adopted=adopted, scientific_result=scientific, rule=RULE))
    out.mkdir(parents=True, exist_ok=True)
    (out / 'manifest.json').write_text(json.dumps(manifest, sort_keys=True, indent=1) + '\n')
    print(json.dumps(dict(adopted=adopted, scientific_result=scientific)))


if __name__ == '__main__':
    main()
