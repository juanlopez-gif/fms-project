"""P17-T09-NF3: diagnóstico contrafactual de las variantes S1 de la campaña de políticas (hallazgo P17-T06c-NF3).

Uso (cwd = raíz del árbol; el fms usado es el de <árbol>/src, p. ej. PYTHONPATH=<árbol>/src):
  python tools/p17_policies/diagnose_nf3.py --out JSON [--instances P1,P2,...]
                                            [--realizations nominal:0,delay_high:0] [--processes N]

Pregunta: ¿oldest_request / blocking_buffer_first (pick) y nearest_free / earliest_completion (vehicle) llegan a
decidir distinto en S1? Para cada (instancia, realización):
* Ejecución A (S1_oldest_nearest) con espías: fms.experiments.local.PICK y .VEHICLE (que dispatch lee en cada
  llamada) se sustituyen por Policy con el MISMO kind, name y version (oldest_request v1, nearest_free v1) que
  devuelven el orden del original y registran, para la misma vista y los mismos candidatos, también el orden de
  la variante B (blocking_buffer_first v1 / earliest_completion v1). No se modifica src/.
* A repetida (determinismo); B pick = S1_blocking_nearest y B vehicle = S1_oldest_earliest, por nombre, sin espía.
* Contrafactual (por kind): A desde cero cambiando SOLO la llamada k de ese kind al orden de B; se prueban las
  llamadas con órdenes distintos en orden creciente, hasta la primera que cambia la traza o hasta
  min(distintas, 10).
Traza = sha256 del JSON canónico de receipt['actual_trace']['events'] (o de {'error': ...} si run() lanza).
Salida determinista (sort_keys, indent None, separadores fijos: una sola línea); veredictos por la regla del contrato P17-T09-NF3.
Solo biblioteca estándar + PyYAML (dependencia de fms) + fms del árbol.
"""
import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

PROTOCOL = 'experiments/p17_policies.yaml'
INSTANCES = [
    'instances/demo/alvik_bottleneck.yaml',
    'instances/demo/cell_d05.yaml',
    'instances/demo/expanded_d05.yaml',
    'instances/tiny/p1_alternatives.yaml',
    'instances/tiny/p2_competing.yaml',
    'instances/perturbations/portable_cell_d05.json',
    'instances/benchmarks/route_templates_d05.json',
]
REALIZATIONS = 'nominal:0,delay_high:0'
A_CONF = 'S1_oldest_nearest'
B_CONF = {'pick': 'S1_blocking_nearest', 'vehicle': 'S1_oldest_earliest'}
B_POLICY = {'pick': ('blocking_buffer_first', 'nearest_free'), 'vehicle': ('oldest_request', 'earliest_completion')}
MAX_CF = 10
MAX_LOG = 50
KINDS = ('pick', 'vehicle')


def canon_sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_config(protocol_path, perturbation, seed):
    import yaml
    with open(protocol_path, encoding='utf-8') as fh:
        proto = yaml.safe_load(fh)
    pert = {p['id']: p for p in proto['perturbations']}[perturbation]
    return dict(pert.get('config') or {}, seed=seed)   # = unit_config de tools/p17_policies/run.py


def execute(instance_path, config, pick_policy='oldest_request', vehicle_policy='nearest_free', spy=None):
    """Una ejecución S1 como tools/p17_policies/run.py. Devuelve (status, digest de la traza)."""
    from fms.cli import load_instance
    from fms.simulation.controller import run
    from fms.simulation.strategies import S1_WORK_BUDGET
    import fms.experiments.local as local
    instance = load_instance(instance_path)
    saved = (local.PICK, local.VEHICLE)
    if spy is not None:
        local.PICK, local.VEHICLE = spy.pick, spy.vehicle
    try:
        receipt = run(instance, dict(config), max_seconds=10., max_events=100000, code_snapshot=None,
                      work_budget=S1_WORK_BUDGET, pick_policy=pick_policy, vehicle_policy=vehicle_policy)
        return receipt['status'], canon_sha(receipt['actual_trace']['events'])
    except Exception as exc:  # p1_alternatives lanza TypeError en S1: se registra como ERROR
        return 'ERROR', canon_sha({'error': f'{type(exc).__name__}: {exc}'})
    finally:
        local.PICK, local.VEHICLE = saved


class Spy:
    """Espías de pick y vehicle: mismo kind/name/version que oldest_request v1 y nearest_free v1.

    Registran por kind cada llamada (n_candidates, orden A, orden B) y, si ``override == (kind, k)``, devuelven en
    la llamada k de ese kind el orden de la variante B; en el resto, el orden del original."""

    def __init__(self, override=None):
        from fms.simulation import policy_interface as pi
        self.override = override
        self.calls = {'pick': [], 'vehicle': []}
        a_pick, a_veh = pi.get_policy('pick', 'oldest_request'), pi.get_policy('vehicle', 'nearest_free')
        b_pick, b_veh = pi.get_policy('pick', 'blocking_buffer_first'), pi.get_policy('vehicle', 'earliest_completion')

        def decide_pick(view, candidates, instance):
            cands = list(candidates)
            return self._decide('pick', a_pick(view, cands), b_pick(view, cands, instance), lambda x: str(x[0]))

        def decide_vehicle(view, options, request):
            opts = list(options)
            return self._decide('vehicle', a_veh(view, opts), b_veh(view, opts, request), lambda x: str(x[1]))

        self.pick = pi.Policy('pick', a_pick.name, a_pick.version, decide_pick, uses_instance=True)
        self.vehicle = pi.Policy('vehicle', a_veh.name, a_veh.version, decide_vehicle, uses_instance=True)

    def _decide(self, kind, order_a, order_b, ident):
        k = len(self.calls[kind])
        self.calls[kind].append(([ident(x) for x in order_a], [ident(x) for x in order_b]))
        return order_b if self.override == (kind, k) else order_a


def diagnose_unit(args):
    """Todas las ejecuciones de una (instancia, realización); devuelve las dos parejas (pick, vehicle)."""
    instance_path, perturbation, seed, protocol_path = args
    config = load_config(protocol_path, perturbation, seed)
    spy = Spy()
    status_a, digest_a = execute(instance_path, config, spy=spy)
    status_r, digest_r = execute(instance_path, config, spy=Spy())
    pairs = []
    for kind in KINDS:
        calls = spy.calls[kind]
        multi = [i for i, (oa, _) in enumerate(calls) if len(oa) >= 2]
        differs = [i for i, (oa, ob) in enumerate(calls) if oa != ob]
        status_b, digest_b = execute(instance_path, config, *B_POLICY[kind])
        cfs = []
        for k in differs[:MAX_CF]:
            _, digest_cf = execute(instance_path, config, spy=Spy(override=(kind, k)))
            cfs.append({'call': k, 'real_choice': digest_cf != digest_a})
            if digest_cf != digest_a:
                break
        found = any(c['real_choice'] for c in cfs)
        complete = found or len(cfs) == len(differs)
        real_choice = True if found else (False if complete else None)
        decisions_equal = digest_a == digest_b
        pairs.append({
            'kind': kind, 'instance': instance_path, 'perturbation': perturbation, 'realization_seed': seed,
            'a_configuration': A_CONF, 'b_configuration': B_CONF[kind],
            'status_a': status_a, 'status_b': status_b,
            'feasible_both': status_a == 'FEASIBLE' and status_b == 'FEASIBLE',
            'policy_calls_a': len(calls), 'calls_multi_a': len(multi), 'calls_order_differs_a': len(differs),
            'differing_calls': [{'call': i, 'n_candidates': len(calls[i][0]), 'order_a': calls[i][0],
                                 'order_b': calls[i][1]} for i in differs[:MAX_LOG]],
            'counterfactuals': cfs, 'counterfactuals_complete': complete, 'real_choice': real_choice,
            'trace_digest_a': digest_a, 'trace_digest_a_repeat': digest_r, 'trace_digest_b': digest_b,
            'decisions_equal': decisions_equal, 'deterministic': digest_a == digest_r,
            'consistent': real_choice is None or real_choice == (not decisions_equal),
        })
        print(f'[nf3] {kind} {instance_path} {perturbation}:{seed} A={status_a} B={status_b} '
              f'calls={len(calls)} differs={len(differs)} cf={len(cfs)} real_choice={real_choice} '
              f'equal={decisions_equal}', file=sys.stderr, flush=True)
    return pairs


def verdicts(pairs):
    out = {}
    for kind in KINDS:
        ps = [p for p in pairs if p['kind'] == kind]
        if any(not p['deterministic'] or not p['consistent'] for p in ps):
            out[kind] = 'CODE_DEFECT'
        elif any(p['real_choice'] is None for p in ps):
            out[kind] = 'INCOMPLETE'
        elif any(p['real_choice'] for p in ps):
            out[kind] = 'REAL_CHOICE'
        else:
            out[kind] = 'NO_REAL_CHOICE'
    if 'CODE_DEFECT' in out.values():
        nf3 = 'CODE_DEFECT'
    elif all(p['real_choice'] is False for p in pairs if p['feasible_both']):
        nf3 = 'BATTERY_LIMITATION'
    else:
        nf3 = 'UNEXPLAINED'
    return {'pick': out['pick'], 'vehicle': out['vehicle'], 'NF3': nf3}


def parse_realizations(text):
    out = []
    for item in text.split(','):
        name, _, seed = item.strip().partition(':')
        if not name or not seed.isdigit():
            raise argparse.ArgumentTypeError(f'realización inválida {item!r} (forma perturbación:semilla)')
        out.append((name, int(seed)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--instances', default=','.join(INSTANCES))
    ap.add_argument('--realizations', default=REALIZATIONS, type=parse_realizations)
    ap.add_argument('--processes', type=int, default=1)
    args = ap.parse_args(argv)
    if not 1 <= args.processes <= 3:
        ap.error('--processes debe estar entre 1 y 3')
    instances = [p.strip() for p in args.instances.split(',') if p.strip()]
    for p in instances + [PROTOCOL]:
        if not os.path.isfile(p):
            ap.error(f'no existe {p} (ejecutar desde la raíz del árbol)')
    units = [(i, pert, seed, PROTOCOL) for i in instances for pert, seed in args.realizations]
    if args.processes == 1:
        results = [diagnose_unit(u) for u in units]
    else:
        with ProcessPoolExecutor(max_workers=args.processes) as pool:
            results = list(pool.map(diagnose_unit, units))
    pairs = [p for unit in results for p in unit]
    with open(PROTOCOL, 'rb') as fh:
        protocol_sha = hashlib.sha256(fh.read()).hexdigest()
    doc = {'schema': 'p17-nf3-diagnosis-v1', 'protocol': PROTOCOL, 'protocol_sha256': protocol_sha,
           'max_counterfactuals': MAX_CF, 'pairs': pairs, 'verdicts': verdicts(pairs)}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, sort_keys=True, indent=None, separators=(',', ':'))  # una línea: presupuesto de LOC
        fh.write('\n')
    print(json.dumps(doc['verdicts'], sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
