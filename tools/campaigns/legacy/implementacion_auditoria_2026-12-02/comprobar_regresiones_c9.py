"""Execute the three original C9 reviewer probes on the selected installed wheel."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from fms.orchestration.snapshot import build_snapshot

base = Path(__file__).resolve().parent
build = base/'builds'/sys.argv[1]
wheel = json.loads((build/'wheel.json').read_bytes())
if build_snapshot() != wheel['snapshot']:
    raise ValueError('El intérprete no ejecuta la distribución solicitada')
target = base/'evidence'/('regresiones_c9_'+build.name)
target.mkdir(mode=0o700)
sources = {
    'revision_b9/sonda_operativa.py': 'bc6f183b1ec9f284a30dd98aa1475bf93ba0678bb2623690817fff16f38071f8',
    'revision_a9/orden_tabla.py': '35bddcf7a35e499bb88cfd43c2ae1e4ef191034d8d01b4cadfe4fc11ff054040',
    'revision_a9/angulo_libre/sonda.py': '101652e6c444a5956a125d8193d45436bddedb65c8923d1da33fa95a5befca51',
}
for name, expected in sources.items():
    original = (base/'evidence'/name).read_bytes()
    if sha256(original).hexdigest() != expected:
        raise ValueError('Cambió la sonda original '+name)
    script = target/name
    script.parent.mkdir(parents=True,exist_ok=True)
    ext = script.parent/('vacio' if 'revision_b9' in name else 'exterior')
    ext.mkdir(mode=0o700)
    # Rebind only the release location and the phase root (one extra directory).
    copied = original.replace(b"builds/corregida9", ('builds/'+build.name).encode())
    copied = copied.replace(b'P=E.parent.parent',b'P=E.parent.parent.parent')
    copied = copied.replace(b'phase = here.parents[2]',b'phase = here.parents[3]') if 'angulo_libre' in name else copied.replace(b'phase = here.parents[1]',b'phase = here.parents[2]')
    script.write_bytes(copied)
    with (script.parent/(script.stem+'.log')).open('xb') as stream:
        subprocess.run([sys.executable,'-I',str(script)],cwd=ext,stdout=stream,stderr=subprocess.STDOUT,check=True)

def load(file):
    return json.loads((target/file).read_bytes())

results = {}
for name in ('revision_a9/','revision_a9/angulo_libre/'):
    table = load(name+('comparacion_tolerancias.json' if 'angulo_libre' in name else 'comparacion_tablas.json'))
    real = load(name+'campana_observada.json')
    if table['snapshot'] != wheel['snapshot'] or real['snapshot'] != wheel['snapshot']:
        raise ValueError('Otra versión en los resultados de agrupación')
    for case, pair in table['unicos'].items():
        if pair['grupos'] != 1 or pair['intervalo'] is not None or len(set(pair['keys'])) != 1:
            raise ValueError('La realización se contó varias veces '+name+case)
    if real['grupos'].get('e1') != real['grupos'].get('e2') or len(real['resultados']) != 6:
        raise ValueError('La campaña contabilizó mal la realización o sus seis intentos')
    if any(row['eligible_scenarios'] > 1 or row['objective_delta_seconds']['interval95'] is not None for row in real['comparaciones']):
        raise ValueError('La campaña declaró incertidumbre entre realizaciones de un solo grupo')
    if 'angulo_libre' in name:
        if any(row[2:] != [13,4,'FEASIBLE'] for row in real['resultados']):
            raise ValueError('El cambio de agrupación alteró un resultado de producción')
        for method, by_scenario in real['huellas_fisicas'].items():
            if by_scenario['e1'] != by_scenario['e2']:
                raise ValueError('Diferencia de acciones, trayectorias o estados para '+method)
    results[name] = {'agrupacion':real['grupos'], 'intentos':real['resultados'],
                     'comparaciones':[(c['eligible_scenarios'],c['objective_delta_seconds']['interval95']) for c in real['comparaciones']]}
if not any(r[4] in ('FEASIBLE','OPTIMAL') for r in results['revision_a9/angulo_libre/']['intentos']):
    raise ValueError('Falta un caso positivo en el benchmark con orientación libre')
obs = load('revision_b9/observacion.json')
if obs['snapshot'] != wheel['snapshot'] or obs['wheel'] != wheel['sha256']:
    raise ValueError('Otra versión en la ejecución del controlador')
checks = obs['comparisons']; runs = obs['runs']
if not all(checks['resume']['same'][k] for k in ('commands','physical_actions','acknowledgements')):
    raise ValueError('La reanudación cambió una orden, efecto o acuse')
if checks['counter']['verified']['valid'] or checks['counter']['hold']['checkpoint_valid'] or runs['reanuda_contador']['returncode'] != 2:
    raise ValueError('El contador inventado entró en el controlador')
if checks['last_reconciliation']['returncode'] != 4 or checks['last_reconciliation']['verdict']:
    raise ValueError('Se certificó la última conciliación suprimida')
for mode in ['antes','durante']:
    r = checks['parking_'+mode]
    if r['status'] != 'FEASIBLE' or r['halted'] or not r['checkpoint_valid'] or r['terminal_location'] != {'kind':'parking','id':'park0'} or r['timestamp']!=200:
        raise ValueError('La reparación de parking no completó en una invocación '+mode)
summary = dict(snapshot=wheel['snapshot'],wheel=wheel['sha256'],sondas=sources,agrupacion=results,
               simulacion={k:row['returncode'] for k,row in runs.items()},reanudacion=checks['resume'],
               rechazo_contador=checks['counter']['verified'],conciliacion=checks['last_reconciliation'])
(target/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False))
