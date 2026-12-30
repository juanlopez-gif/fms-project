"""P17-T09b: diagnóstico de las ejecuciones no completas (UNKNOWN, TIMEOUT, NO_NOMINAL_PLAN) de la campaña P17.

Uso (cwd = raíz del árbol):
  python tools/p17_policies/diagnose_t09b.py --receipts DIR --out JSON [--manifest results/p17_policies/manifest.json]
                                             [--reproduce] [--processes N]

* Sin --reproduce: SOLO biblioteca estándar (funciona con `python3 -I`; no importa fms ni yaml). Lee el manifiesto y
  los recibos gzip de la campaña (DIR/<unidad>.json.gz), calcula una fila por cada ejecución UNKNOWN, TIMEOUT o
  NO_NOMINAL_PLAN con su firma (regla fijada en el contrato P17-T09b1) y su causa (clasificación firma -> causa y
  textos de cada causa: constantes de este fichero), y los veredictos por regla. Conserva la lista
  'reproductions' del --out existente (si no existe, falla).
* Con --reproduce: además ejecuta una reproducción por firma (la primera unidad de la firma en orden de nombre)
  con el fms de <árbol>/src, como tools/p17_policies/run.py: 'rerun' = `run.py --worker <spec>` en un subproceso
  con sesión propia y tope de pared WALL_CAP_S (al agotarlo se mata el grupo y se registra 'TIMEOUT'); 'solve'
  (NO_NOMINAL_PLAN) = el comando de nominal_plan de run.py (`fms solve --profile spatial-portfolio
  --portfolio-strategy portfolio`) y, aparte, la pila del KeyError capturada con sys.settrace. Hasta --processes
  (<= 3) a la vez; los planes nominales se leen de DIR/../nominal/<stem>/plan.json y se comprueba su sha256 contra
  el manifiesto. Nada se escribe fuera de --out y de un directorio temporal.
Salida: json.dump(obj, fh, indent=1, sort_keys=True, ensure_ascii=False) + '\\n'. Sin rutas absolutas ni tiempos de
pared fuera de 'observations'. No modifica src/, el runner ni los resultados de la campaña.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

SCHEMA = 'p17-t09b-diagnosis-v1'
TARGET = ('UNKNOWN', 'TIMEOUT', 'NO_NOMINAL_PLAN')
WALL_CAP_S = 900
MAX_PROCESSES = 3
PROTOCOL = 'experiments/p17_policies.yaml'
TREE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ---------------------------------------------------------------------------------------------------------------
# Clasificación firma -> causa (fijada tras leer el código y las reproducciones; una causa por firma).
# ---------------------------------------------------------------------------------------------------------------
RS = 'UNKNOWN: S# right-shift cannot start any of # pending action'
SIGNATURE_CAUSE = {
    'UNKNOWN|S0|' + RS: 'TERMINAL_PARKING_PAST_HORIZON_S0',
    'UNKNOWN|S2|' + RS: 'TERMINAL_PARKING_PAST_HORIZON_S0',
    'UNKNOWN|S3|' + RS: 'TERMINAL_PARKING_PAST_HORIZON_S0',
    'UNKNOWN|S1|no admissible local intent; not an infeasibility proof': 'S1_HORIZON_EXHAUSTED_UNCERTIFIED',
    'UNKNOWN|S1|DOCK_WAIT_REJECTED': 'S1_HORIZON_EXHAUSTED_UNCERTIFIED',
    'UNKNOWN|S1|DOCK_WAIT_REJECTED|TIME': 'S1_HORIZON_EXHAUSTED_UNCERTIFIED',
    'UNKNOWN|S1|DOCK_WAIT_REJECTED|SPATIAL_INTERLOCK': 'S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY',
    'TIMEOUT|S1_blocking_earliest': 'S1_WALL_CAP_BEFORE_WORK_BUDGET',
    'TIMEOUT|S1_blocking_nearest': 'S1_WALL_CAP_BEFORE_WORK_BUDGET',
    'TIMEOUT|S3_periodic': 'S3_WALL_CAP_REPLAN_COST',
    'NO_NOMINAL_PLAN|instances/tiny/p1_alternatives.yaml': 'NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS',
}

CAUSES = {
    'TERMINAL_PARKING_PAST_HORIZON_S0': dict(
        description=(
            'alvik_bottleneck con S0, S2 y S3 bajo retrasos: las 4 piezas se entregan (último D_sink entre los '
            'ticks 212 y 253), pero la última acción pendiente, el EMPTY_MOVE terminal missions/timeline/32 de '
            'Alvik0 al parking park0, no puede arrancar nunca y la ejecución se detiene en el tick 278 sin '
            'certificado: UNKNOWN. No es un atasco entre recursos sino el fin del horizonte de la instancia.'),
        mechanism=(
            'El plan nominal (makespan 197, horizonte 300) programa ese EMPTY_MOVE de 22 ticks en [278, 300], tras '
            'una espera parallel/layover/32 en sink_dock: termina exactamente en el horizonte. S0 desplaza a la '
            'derecha (nunca adelanta una acción) y prepara la acción con su retraso de transporte realizado; con '
            'cualquier retraso > 0 el fin queda en 301 o más y Engine.advance la rechaza con TIME "invalid '
            'scheduled interval" (end > horizon) en la prueba de _select. Sin acciones activas ni eventos futuros, '
            '_blocked llama a classify_dispatch_wait, que devuelve STALLED_ENGINE (no hay ciclo de espera que '
            'certificar), y el certificado order_wait no se acepta porque la acción no espera a ningún recurso: el '
            'estado queda UNKNOWN. S2 (solo reprograma) y S3 (desvío a parking agotado) heredan la misma parada; '
            'en S3 solo ocurre en 3 realizaciones delay_low.'),
        src_refs=['src/fms/simulation/plan_execution.py:442', 'src/fms/simulation/plan_execution.py:453',
                  'src/fms/simulation/plan_execution.py:470', 'src/fms/simulation/plan_execution.py:484',
                  'src/fms/simulation/engine.py:92', 'src/fms/simulation/diagnostics.py:4',
                  'src/fms/simulation/controller.py:66'],
        proposed_outcome='NEEDS_DECISION',
        remedy=(
            'Ninguna corrección del código da un estado completo sin cambiar algo congelado: el plan nominal '
            '(sha256 en el manifiesto) fija el arranque en 278 y S0/S2/S3 no adelantan acciones. Opciones para el '
            'operador: (a) un certificado nuevo de horizonte agotado (la acción pendiente no cabe en [arranque más '
            'temprano admisible por la política, H] con su duración realizada), verificado por un comprobador '
            'independiente (tarea CRITICAL), y decidir si ese estado certificado cuenta como completo en la lectura '
            'de P17-GATE (no es DEADLOCK según D-04); (b) aceptar estas 21 filas como no completas explicadas. '
            'Cambiar el planificador para aparcar al terminar, o permitir adelantar el traslado terminal, cambia el '
            'plan nominal o las estrategias congeladas.')),
    'S1_HORIZON_EXHAUSTED_UNCERTIFIED': dict(
        description=(
            'S1 (las 4 combinaciones de políticas dan la misma traza) en alvik_bottleneck delay_high y en '
            'p2_competing delay_high semilla 9: la ejecución avanza hasta muy cerca del horizonte (ticks 281-300 '
            'de 300; 80 de 80) y la siguiente acción necesaria (traslado cargado a sink_dock, otra acción de la '
            'misión o el traslado terminal a park0) ya no cabe antes del horizonte. Las tres firmas solo difieren '
            'en el paso que choca con el horizonte; el estado es UNKNOWN porque ningún certificado cubre ese caso.'),
        mechanism=(
            'El despachador local (fms.experiments.local) busca la ruta con un límite de llegada igual al horizonte '
            '(reservations.route, limit = instance.horizon): sin ruta antes de H devuelve ROUTING_NOT_FOUND, o el '
            'Engine rechaza la acción con TIME "invalid scheduled interval" (end > horizon). (i) Si todas las piezas '
            'están entregadas y falla el traslado terminal al parking, local.py pone UNKNOWN sin bloqueadores y el '
            'recibo lleva el texto por defecto "no admissible local intent; not an infeasibility proof" (12 filas). '
            '(ii) Si queda una pieza, no hay intención admisible ni evento futuro: classify_dispatch_wait no '
            'certifica ciclo de custodia y el certificado dock_wait se rechaza con DOCK_WAIT_OPEN porque la pieza '
            'no espera a ningún muelle ocupado (blocked_by vacío): DOCK_WAIT_REJECTED (16 filas) o TIME + '
            'DOCK_WAIT_REJECTED (16 filas). S1 no rechaza la espera en muelle por un fallo: la rechaza porque no es '
            'una espera, es el fin del horizonte.'),
        src_refs=['src/fms/experiments/local.py:355', 'src/fms/experiments/local.py:371',
                  'src/fms/experiments/local.py:388', 'src/fms/experiments/local.py:402',
                  'src/fms/routing/reservations.py:131', 'src/fms/simulation/engine.py:92',
                  'src/fms/validation/order_deadlock.py:475'],
        proposed_outcome='NEEDS_DECISION',
        remedy=(
            'Igual que TERMINAL_PARKING_PAST_HORIZON_S0: un certificado de horizonte agotado verificado de forma '
            'independiente (cota inferior del tiempo restante: servicios pendientes + distancia en línea recta / '
            'velocidad del tramo que falta, mayor que H - t) haría de estas 44 filas una parada certificada; si eso '
            'cuenta como completo en P17-GATE lo decide el operador (no es DEADLOCK según D-04). El horizonte de la '
            'instancia y las realizaciones son congelados; no se propone cambiarlos.')),
    'S1_ZERO_LENGTH_MOVE_DELAY_WITHOUT_TRAJECTORY': dict(
        description=(
            'S1 en p2_competing (68 filas) y route_templates_d05 (44): un traslado de duración nominal 0 (AMR ya en '
            'la posición del muelle: EMPTY_MOVE inicial en p2_competing en el tick 0, MOVE entre muelles '
            'coincidentes en route_templates_d05) recibe un retraso de transporte realizado > 0 y todas las '
            'intenciones se rechazan con SPATIAL_INTERLOCK; la ejecución queda parada y el estado es UNKNOWN. Las '
            'realizaciones con retraso 0 en ese traslado salen FEASIBLE. Es un fallo del simulador.'),
        mechanism=(
            'Controller.execute aplica el retraso a la duración (prepare: end += retraso) y a la trayectoria con '
            'realize_movement, que añade una espera estacionaria al principio solo si hay segmentos: con la ruta '
            'vacía de un traslado de duración 0 devuelve la lista vacía (perturbations.py:170). La acción [t, t+d] '
            'queda sin segmentos; check_prefix_geometry valida el prefijo y el validador espacial exige cobertura '
            'exacta de toda acción de duración > 0 (ACTION_COVERAGE "transport/service action lacks exact '
            'trajectory coverage"); controller.py lo convierte en SPATIAL_INTERLOCK y la intención se descarta. '
            'Todas las intenciones posteriores repiten el fallo, no queda ninguna admisible ni evento futuro y el '
            'certificado dock_wait se rechaza (DOCK_WAIT_OPEN).'),
        src_refs=['src/fms/simulation/perturbations.py:170', 'src/fms/simulation/controller.py:66',
                  'src/fms/simulation/controller.py:186', 'src/fms/simulation/controller.py:203',
                  'src/fms/validation/perturbations.py:402', 'src/fms/validation/spatial.py:387',
                  'src/fms/experiments/local.py:371'],
        proposed_outcome='FEASIBLE_AFTER_FIX',
        remedy=(
            'BUGFIX (HIGH, simulación): cuando la ruta nominal no tiene segmentos y el retraso realizado d > 0, '
            'insertar la espera estacionaria [t, t+d] en la pose actual del AMR (Controller.positions/yaws), de '
            'modo que la trayectoria cubra la acción; test de regresión con una realización que dé retraso > 0 en '
            'un traslado de duración 0. No cambia el protocolo, los umbrales ni las realizaciones; las 112 '
            'unidades se repiten en P17-T06d. FEASIBLE es lo esperado (las mismas instancias salen FEASIBLE con '
            'retraso 0), no está demostrado hasta repetirlas.')),
    'S1_WALL_CAP_BEFORE_WORK_BUDGET': dict(
        description=(
            'S1 con pick blocking_buffer_first (nearest_free y earliest_completion) en two_alviks_high_load: las '
            '21 realizaciones de cada una agotan el tope de pared de 1800 s del runner y quedan TIMEOUT, mientras '
            'oldest_request llega a DEADLOCK certificado en 200-300 s. El tope que decide no es el presupuesto '
            'determinista de S1 (S1_WORK_BUDGET) sino la pared, que depende de la máquina.'),
        mechanism=(
            'blocking_buffer_first prioriza las piezas que bloquean un buffer de salida; en esta instancia evita el '
            'atasco temprano de oldest_request y la ejecución sigue despachando cientos de acciones. D-04 hace que '
            'el TIMEOUT de S1 lo decida el reloj de trabajo determinista (20 000 000 unidades), pero ese reloj solo '
            'cuenta búsquedas de ruta/grafo y una unidad por iteración de decisión; la preparación de cada acción '
            'en Controller.execute (copias profundas del Engine, prueba con el prefijo completo de la traza y '
            'check_prefix_geometry sobre toda la trayectoria acumulada) no se cuenta y crece con la longitud de la '
            'ejecución. Con ese trabajo no contado, la pared llega a 1800 s (900 s en la reproducción) muy por '
            'debajo del presupuesto determinista; run.py mata el grupo y escribe TIMEOUT.'),
        src_refs=['src/fms/simulation/strategies.py:124', 'src/fms/experiments/local.py:115',
                  'src/fms/experiments/local.py:116', 'src/fms/simulation/controller.py:180',
                  'src/fms/simulation/controller.py:199', 'src/fms/simulation/controller.py:202', 'src/fms/simulation/policy_interface.py:116',
                  'tools/p17_policies/run.py:264', 'tools/p17_policies/run.py:272'],
        proposed_outcome='DETERMINISTIC_WORK_CAP',
        remedy=(
            'Que el tope que decide sea determinista y se fije antes de medir, igual para todas las estrategias: '
            'contar en el reloj de trabajo el trabajo de preparación por acción (o fijar un tope de decisiones / '
            'eventos común), con la pared solo como red de seguridad muy por encima. Cambia la contabilidad del '
            'presupuesto S1 de D-04 y el papel de timeout_seconds del protocolo congelado: necesita la aprobación '
            'del operador (instrucción: solo si se fija antes de medir y se aplica igual a todas). El resultado '
            'sería un desenlace reproducible (terminado o TIMEOUT determinista); P17-T06d repetiría las 42 '
            'unidades.')),
    'S3_WALL_CAP_REPLAN_COST': dict(
        description=(
            'S3_periodic en two_alviks_high_load delay_low semillas 0-6: TIMEOUT a 1800 s de pared. Las demás '
            'ejecuciones S3_periodic de la instancia terminan FEASIBLE entre 1537 y 1707 s, es decir, el tope de '
            'pared es marginal y que una ejecución pase o no depende de la carga de la máquina (4 procesos), no '
            'de la ejecución simulada, que es determinista.'),
        mechanism=(
            'Con trigger periodic (periodo 25) S3 llama a solve_residual en cada múltiplo de 25 hasta '
            'MAX_REOPTIMIZATIONS = 20 llamadas (las demás se registran SKIPPED); cada llamada es un CP-SAT con '
            'tiempo determinista máximo 10 s, un trabajador y semilla fija, sobre el resto de un plan de unas 1188 '
            'acciones/eventos, y su construcción y resolución cuestan del orden de un minuto de pared. S3_event, '
            'sin llamadas en delay_low, tarda 100-130 s; las 20 llamadas añaden más de 1400 s. Nada en S3 lee la '
            'pared, así que el resultado no depende del tope; run.py corta a 1800 s y escribe TIMEOUT cuando la '
            'máquina va algo más lenta.'),
        src_refs=['src/fms/simulation/reoptimization.py:71', 'src/fms/simulation/reoptimization.py:73',
                  'src/fms/simulation/reoptimization.py:208', 'tools/p17_policies/run.py:264',
                  'tools/p17_policies/run.py:272'],
        proposed_outcome='DETERMINISTIC_WORK_CAP',
        remedy=(
            'S3 ya está acotada de forma determinista (20 llamadas x 10 s de tiempo determinista + presupuesto de '
            'rutas): basta con que el tope que decide sea ese presupuesto determinista, fijado antes de medir e '
            'igual para todas las estrategias, y que la pared sea solo una red de seguridad holgada (por ejemplo '
            '2 x la mayor pared observada). Cambia el papel de timeout_seconds del protocolo congelado (decisión '
            'del operador); P17-T06d repetiría las 7 unidades, que con toda probabilidad terminarían con su '
            'resultado determinista.')),
    'NOMINAL_SOLVE_KEYERROR_NO_EXPLICIT_DOCKS': dict(
        description=(
            'p1_alternatives no tiene plan nominal: fms solve --profile spatial-portfolio --portfolio-strategy '
            'portfolio sale con código 2 y {"error": "KeyError", "detail": "None"} en ~1 s, así que S0, S2 y S3 '
            '(84 filas) quedan NO_NOMINAL_PLAN. La instancia no declara layout.source_dock_id ni sink_dock_id, '
            'que el modelo de manipulación necesita; S1 declara UNSUPPORTED en el mismo caso.'),
        mechanism=(
            'El portfolio llega a production_seed de decomposed.py, que llama a build_model(instance, fleet=True, '
            'spatial=True). build_model toma source = instance.layout.source_dock_id (None en p1_alternatives) y '
            'evalúa docks[source].position: KeyError(None) en handling_model.py:108. validate_profile, que '
            'rechaza esa instancia con un ValueError explícito (HANDLING_PROFILE: explicit source_dock_id and '
            'sink_dock_id required), no se llama en este camino. El CLI captura el KeyError y sale con código 2 '
            'sin plan; run.py marca el plan como no utilizable y escribe NO_NOMINAL_PLAN en S0/S2/S3.'),
        src_refs=['src/fms/scheduling/handling_model.py:106', 'src/fms/scheduling/handling_model.py:108',
                  'src/fms/scheduling/handling_model.py:21', 'src/fms/routing/decomposed.py:49',
                  'src/fms/cli.py:783', 'src/fms/experiments/local.py:141', 'tools/p17_policies/run.py:210'],
        proposed_outcome='UNSUPPORTED',
        remedy=(
            'BUGFIX (INV-011): que el solve declare UNSUPPORTED (sin muelles explícitos de origen y destino) en '
            'lugar de un KeyError, como ya hace S1. Aun así ningún plan nominal es posible sin cambiar la instancia '
            '(congelada, content_hash en el protocolo), y run.py seguiría escribiendo NO_NOMINAL_PLAN: el operador '
            'debe decidir si p1_alternatives x {S0, S2, S3} se declara UNSUPPORTED y queda fuera de las '
            'combinaciones que P17-GATE exige completas.')),
}


# ---------------------------------------------------------------------------------------------------------------
# Filas, firmas y veredictos (solo biblioteca estándar).
# ---------------------------------------------------------------------------------------------------------------

def unit_name(r):
    stem = os.path.basename(r['instance']).rsplit('.', 1)[0]
    return f"{stem}__{r['perturbation']}__{r['realization_seed']}__{r['configuration']}"


def diag_code(d):
    if isinstance(d, dict):
        return str(d.get('code'))
    return re.sub(r'\d+', '#', str(d))[:60]


def read_receipt(receipts, unit):
    with gzip.open(os.path.join(receipts, unit + '.json.gz'), 'rt') as fh:
        return json.load(fh)


def codes_of(diagnostics):
    return sorted({diag_code(d) for d in diagnostics or []})


def signature(r, receipts):
    if r['status'] == 'UNKNOWN':
        rc = read_receipt(receipts, unit_name(r))
        return 'UNKNOWN|' + r['strategy'] + '|' + '|'.join(codes_of(rc.get('diagnostics')))
    if r['status'] == 'TIMEOUT':
        return 'TIMEOUT|' + r['configuration']
    return 'NO_NOMINAL_PLAN|' + r['instance']


def build_rows(manifest, receipts):
    rows = []
    for r in manifest['rows']:
        if r['status'] not in TARGET:
            continue
        sig = signature(r, receipts)
        if sig not in SIGNATURE_CAUSE:
            raise SystemExit(f'firma sin causa clasificada: {sig!r} ({unit_name(r)})')
        rows.append(dict(unit=unit_name(r), instance=r['instance'], perturbation=r['perturbation'],
                         realization_seed=r['realization_seed'], configuration=r['configuration'],
                         status=r['status'], signature=sig, cause=SIGNATURE_CAUSE[sig]))
    return sorted(rows, key=lambda x: x['unit'])


def assemble(manifest_bytes, manifest, receipts, reproductions):
    rows = build_rows(manifest, receipts)
    signatures, cause_rows = {}, {}
    for r in rows:
        s = signatures.setdefault(r['signature'], dict(cause=r['cause'], rows=0))
        s['rows'] += 1
        cause_rows[r['cause']] = cause_rows.get(r['cause'], 0) + 1
    missing = sorted(set(cause_rows) - set(CAUSES))
    if missing:
        raise SystemExit(f'causas usadas sin definir: {missing}')
    causes = {cid: dict(CAUSES[cid], rows=n) for cid, n in cause_rows.items()}
    by_unit = {r['unit']: r for r in rows}
    reproduced = all(rp['status_observed'] == by_unit[rp['unit']]['status'] for rp in reproductions)
    outcomes = {}
    for r in rows:
        o = causes[r['cause']]['proposed_outcome']
        outcomes[o] = outcomes.get(o, 0) + 1
    return dict(schema=SCHEMA, manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(), rows=rows,
                signatures=signatures, causes=causes, reproductions=reproductions,
                verdicts=dict(reproduced='REPRODUCED' if reproduced else 'NOT_REPRODUCED', outcomes=outcomes))


# ---------------------------------------------------------------------------------------------------------------
# Reproducciones (--reproduce): fms del árbol en subprocesos, como tools/p17_policies/run.py.
# ---------------------------------------------------------------------------------------------------------------

# Pila del KeyError(None) del solve nominal: el CLI lo captura y solo imprime {"error": "KeyError", "detail": "None"}.
TRACE_SNIPPET = r'''
import json, os, sys, traceback
import fms.cli as cli
root = os.environ['T09B_TREE']
seen = []
def tr(frame, event, arg):
    if event == 'exception' and arg[0] is KeyError and arg[1].args == (None,) and not seen:
        seen.append([f'{os.path.relpath(f.filename, root)}:{f.lineno} {f.name}' for f in traceback.extract_stack(frame)
                     if f.filename.startswith(root)])
    return tr
sys.settrace(tr)
rc = cli.main(sys.argv[1:])
sys.settrace(None)
print(json.dumps(dict(exit=rc, keyerror_stack=seen[0] if seen else None)))
'''


# Progreso de una reproducción TIMEOUT (solo observación; no cambia la ejecución): el trabajador de run.py tal cual,
# con un hilo que escribe cada PROGRESS_EVERY_S s una línea JSON con la pared, las unidades del reloj de trabajo
# determinista (fms.routing.work_budget; S1 lo agota a S1_WORK_BUDGET), la traza más larga de un Engine tras
# advance (las copias de prueba llevan el prefijo real más sus arranques) y las llamadas a solve_residual de S3 (número y pared de cada una).
PROGRESS_EVERY_S = 30
PROGRESS_SNIPPET = r'''
import json, sys, threading, time, importlib.util
progress_file, spec_file, runner = sys.argv[1], sys.argv[2], sys.argv[3]
from fms.routing import work_budget
import fms.simulation.engine as engine
import fms.simulation.reoptimization as reopt
t0 = time.perf_counter()
state = dict(max_events=0, residual_calls=[])
advance = engine.Engine.advance
def tracked(self, t, *a, **k):
    out = advance(self, t, *a, **k)
    state['max_events'] = max(state['max_events'], len(self.trace.events))
    return out
engine.Engine.advance = tracked
solve = reopt.solve_residual
def timed(*a, **k):
    s = time.perf_counter()
    try:
        return solve(*a, **k)
    finally:
        state['residual_calls'].append(round(time.perf_counter() - s, 1))
reopt.solve_residual = timed
def beat():
    while True:
        time.sleep(%d)
        line = dict(wall=round(time.perf_counter() - t0, 1), work_units=work_budget.used(), max_events=state['max_events'],
                    residual_calls=list(state['residual_calls']))
        with open(progress_file, 'a') as fh:
            fh.write(json.dumps(line) + '\n')
threading.Thread(target=beat, daemon=True).start()
spec = importlib.util.spec_from_file_location('p17_run', runner)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.worker(spec_file)
''' % PROGRESS_EVERY_S


def first_units(rows):
    out = {}
    for r in rows:  # rows ya ordenadas por unidad
        out.setdefault(r['signature'], r)
    return [out[s] for s in sorted(out)]


def run_capped(cmd, cwd, env, cap):
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)
    try:
        out, err = proc.communicate(timeout=cap)
        return proc.returncode, out, err, round(time.perf_counter() - t0, 1), False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = proc.communicate()
        return None, out, err, round(time.perf_counter() - t0, 1), True


def reproduce_rerun(row, mrow, ctx, tmp):
    import yaml  # dependencia de fms; solo con --reproduce
    with open(os.path.join(TREE, PROTOCOL), encoding='utf-8') as fh:
        proto = yaml.safe_load(fh)
    conf = {c['id']: c for c in proto['configurations']}[row['configuration']]
    pert = {p['id']: p for p in proto['perturbations']}[row['perturbation']]
    config = dict(pert.get('config') or {}, seed=row['realization_seed'])  # = unit_config de run.py
    if config != mrow['config']:
        raise SystemExit(f"{row['unit']}: config del protocolo distinto del de la fila del manifiesto")
    stem = os.path.basename(row['instance']).rsplit('.', 1)[0]
    plan_file = os.path.join(ctx['nominal'], stem, 'plan.json')
    with open(plan_file, 'rb') as fh:
        plan_sha = hashlib.sha256(fh.read()).hexdigest()
    if plan_sha != mrow['plan_sha256']:
        raise SystemExit(f"{row['unit']}: sha256 del plan nominal {plan_sha} != manifiesto {mrow['plan_sha256']}")
    work = os.path.join(tmp, row['unit'])
    os.makedirs(work)
    spec = dict(tree=TREE, instance_file=os.path.join(TREE, row['instance']), plan_file=plan_file,
                configuration=conf, config=config, max_events=ctx['max_events'],
                receipt_file=os.path.join(work, 'receipt.json.gz'), result_file=os.path.join(work, 'result.json'))
    spec_file = os.path.join(work, 'spec.json')
    with open(spec_file, 'w') as fh:
        json.dump(spec, fh, sort_keys=True)
    runner = os.path.join(TREE, 'tools/p17_policies/run.py')
    progress_file = os.path.join(work, 'progress.jsonl')
    if row['status'] == 'TIMEOUT':
        cmd = [sys.executable, '-c', PROGRESS_SNIPPET, progress_file, spec_file, runner]
    else:
        cmd = [sys.executable, runner, '--worker', spec_file]
    code, _, err, wall, killed = run_capped(cmd, work, ctx['env'], WALL_CAP_S)
    command = (f"PYTHONPATH=src python tools/p17_policies/run.py --worker <spec: {row['unit']}, config del "
               f"protocolo + seed {row['realization_seed']}, plan nominal de P17-T06b sha256 {plan_sha[:12]}, "
               f"max_events {ctx['max_events']}> (sesión propia; killpg al agotar {WALL_CAP_S} s)"
               + ('; worker() de run.py invocado tal cual tras un hilo de progreso (PROGRESS_SNIPPET)'
                  if row['status'] == 'TIMEOUT' else ''))
    progress = []
    if os.path.isfile(progress_file):
        with open(progress_file) as fh:
            progress = [json.loads(x) for x in fh if x.strip()]
    if killed:
        obs = (f"Proceso matado al agotar el tope de pared de {WALL_CAP_S} s (campaña: tope {ctx['timeout']} s, "
               f"pared registrada {mrow['wall_seconds']} s); no terminó dentro del tope. Pared {wall} s.")
        if progress:
            half = next((p for p in progress if p['wall'] >= progress[-1]['wall'] / 2), progress[0])
            last = progress[-1]
            calls = last['residual_calls']
            obs += (f" Progreso (hilo de observación, cada {PROGRESS_EVERY_S} s): a {half['wall']} s, "
                    f"{half['work_units']} unidades de trabajo y {half['max_events']} eventos de traza; a "
                    f"{last['wall']} s, {last['work_units']} unidades ({last['work_units'] / 20_000_000:.1%} de "
                    f"S1_WORK_BUDGET = 20000000) y {last['max_events']} eventos de traza; llamadas a solve_residual: "
                    f"{len(calls)}" + (f" (pared por llamada {calls})" if calls else '') + '.')
        return dict(unit=row['unit'], signature=row['signature'], kind='rerun', command=command, wall_cap_s=WALL_CAP_S,
                    status_observed='TIMEOUT', observations=obs)
    res = None
    if os.path.isfile(spec['result_file']):
        with open(spec['result_file']) as fh:
            res = json.load(fh)
    if res is None or res.get('error') is not None:
        detail = res['error'] if res else f'exit {code}: {err.strip()[-200:]}'
        return dict(unit=row['unit'], signature=row['signature'], kind='rerun', command=command,
                    wall_cap_s=WALL_CAP_S, status_observed='ERROR',
                    observations=f'El trabajador falló: {detail}. Pared {wall} s.')
    with gzip.open(spec['receipt_file'], 'rt') as fh:
        rc = json.load(fh)
    status = res['status']
    obs = [f"Estado observado {status} (campaña {row['status']}); run_digest "
           f"{'IGUAL' if res['run_digest'] == mrow['run_digest'] else 'DISTINTO'} al de la fila del manifiesto; "
           f"{len(rc['actual_trace']['events'])} eventos en la traza."]
    if row['status'] == 'UNKNOWN':
        old = read_receipt(ctx['receipts'], row['unit'])
        same_codes = codes_of(rc.get('diagnostics')) == codes_of(old.get('diagnostics'))
        same_full = json.dumps(rc.get('diagnostics'), sort_keys=True) == json.dumps(old.get('diagnostics'),
                                                                                     sort_keys=True)
        obs.append(f"Diagnósticos repetidos: códigos {'COINCIDEN' if same_codes else 'NO COINCIDEN'} con los del "
                   f"recibo de la campaña ({'|'.join(codes_of(rc.get('diagnostics')))}); lista completa "
                   f"{'idéntica' if same_full else 'distinta'}.")
        first = (rc.get('diagnostics') or [None])[0]
        obs.append('Primer diagnóstico: ' + json.dumps(first, sort_keys=True, ensure_ascii=False)[:400])
    obs.append(f'Pared {wall} s.')
    return dict(unit=row['unit'], signature=row['signature'], kind='rerun', command=command, wall_cap_s=WALL_CAP_S,
                status_observed=status, observations=' '.join(obs))


def reproduce_solve(row, ctx, tmp):
    work = os.path.join(tmp, row['unit'])
    os.makedirs(work)
    args = ['--root', TREE, 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
            '--instance', os.path.join(TREE, row['instance'])]
    code, _, err, wall, killed = run_capped([sys.executable, '-m', 'fms.cli', *args, '--out',
                                             os.path.join(work, 'out')], work, ctx['env'], WALL_CAP_S)
    plan_file = os.path.join(work, 'out', 'plan.json')
    plan_status = None
    if os.path.isfile(plan_file):
        with open(plan_file) as fh:
            plan_status = json.load(fh).get('status')
    usable = not killed and code == 0 and plan_status in ('OPTIMAL', 'FEASIBLE')
    status = plan_status if usable else 'NO_NOMINAL_PLAN'
    env = dict(ctx['env'], T09B_TREE=TREE)
    tcode, tout, _, twall, tkilled = run_capped([sys.executable, '-c', TRACE_SNIPPET, *args, '--out',
                                                 os.path.join(work, 'out_trace')], work, env, WALL_CAP_S)
    stack = None
    if not tkilled and tout.strip():
        stack = json.loads(tout.strip().splitlines()[-1]).get('keyerror_stack')
    obs = (f"fms solve: exit {code if not killed else 'TIMEOUT'}, plan.json "
           f"{'presente' if plan_status else 'ausente'} (status {plan_status}), stderr "
           f"{err.strip()[-200:]!r}; sin plan utilizable -> {status}. Pared {wall} s. Segunda ejecución con "
           f"sys.settrace (misma orden; pared {twall} s): pila del primer KeyError(None) dentro del árbol: "
           f"{' > '.join(stack) if stack else 'no capturada'}.")
    command = ('python -m fms.cli --root . solve --profile spatial-portfolio --portfolio-strategy portfolio '
               f"--instance {row['instance']} --out <tmp>  (+ la misma orden bajo sys.settrace para la pila)")
    return dict(unit=row['unit'], signature=row['signature'], kind='solve', command=command, wall_cap_s=WALL_CAP_S,
                status_observed=status, observations=obs)


def reproduce(manifest, receipts, processes):
    if os.path.exists(os.path.join(TREE, 'state')):
        raise SystemExit('abortando: el árbol contiene state/')
    rows = build_rows(manifest, receipts)
    mrows = {unit_name(r): r for r in manifest['rows']}
    ctx = dict(receipts=receipts, nominal=os.path.join(os.path.dirname(os.path.abspath(receipts)), 'nominal'),
               max_events=manifest['max_events'], timeout=manifest['timeout_seconds'],
               env=dict(os.environ, PYTHONPATH=os.path.join(TREE, 'src')))
    todo = first_units(rows)
    # Las cortas primero; las TIMEOUT (hasta WALL_CAP_S cada una) al final.
    todo.sort(key=lambda r: (r['status'] == 'TIMEOUT', r['unit']))
    with tempfile.TemporaryDirectory(prefix='t09b_') as tmp:
        def one(row):
            t0 = time.perf_counter()
            rp = (reproduce_solve(row, ctx, tmp) if row['status'] == 'NO_NOMINAL_PLAN'
                  else reproduce_rerun(row, mrows[row['unit']], ctx, tmp))
            print(f"[reproduce] {row['unit']} -> {rp['status_observed']} ({time.perf_counter() - t0:.1f} s)",
                  flush=True)
            return rp
        with ThreadPoolExecutor(max_workers=processes) as pool:
            reps = list(pool.map(one, todo))
    return sorted(reps, key=lambda rp: rp['unit'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--receipts', required=True, help='directorio de recibos gzip de la campaña')
    ap.add_argument('--out', required=True, help='JSON de diagnóstico')
    ap.add_argument('--manifest', default='results/p17_policies/manifest.json')
    ap.add_argument('--reproduce', action='store_true', help='ejecutar las reproducciones (fms del árbol)')
    ap.add_argument('--processes', type=int, default=MAX_PROCESSES, help=f'1..{MAX_PROCESSES} (con --reproduce)')
    args = ap.parse_args(argv)
    if not 1 <= args.processes <= MAX_PROCESSES:
        raise SystemExit(f'--processes debe estar entre 1 y {MAX_PROCESSES}')
    with open(args.manifest, 'rb') as fh:
        mbytes = fh.read()
    manifest = json.loads(mbytes)
    if args.reproduce:
        reproductions = reproduce(manifest, args.receipts, args.processes)
    else:
        if not os.path.isfile(args.out):
            raise SystemExit(f'{args.out} no existe: sin --reproduce se conservan sus reproducciones '
                             '(ejecute antes con --reproduce)')
        with open(args.out, encoding='utf-8') as fh:
            reproductions = json.load(fh)['reproductions']
    obj = assemble(mbytes, manifest, args.receipts, reproductions)
    tmp = args.out + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    os.replace(tmp, args.out)
    print(f"{len(obj['rows'])} filas, {len(obj['signatures'])} firmas, {len(obj['causes'])} causas, "
          f"{obj['verdicts']['reproduced']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
