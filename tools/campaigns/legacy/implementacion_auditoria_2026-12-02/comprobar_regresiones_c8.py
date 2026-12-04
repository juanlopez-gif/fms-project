"""Re-run the original two reviewers' experiments on this installed distribution."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

phase = Path(__file__).resolve().parent
build = phase/'builds'/sys.argv[1]
wheel = json.loads((build/'wheel.json').read_bytes())
out = phase/'evidence'/('regresiones_c8_'+build.name)
out.mkdir(mode=0o700)
(out/'exterior').mkdir()
(out/'externo_b').mkdir()
original = {
    'revision_a8/sonda_grafo.py':'052cde194929a9c8721dde1928c80140569d4e6f39046d81258285fbdbc1cecd',
    'revision_b8/control_operativo.py':'f12c55b60b5d0daf9b277dd68437796e49a1487f81b5d31575b77b72f86f6536',
}
previous = json.loads((phase/'builds/corregida8/wheel.json').read_bytes())
for name, expected in original.items():
    raw = (phase/'evidence'/name).read_bytes()
    if sha256(raw).hexdigest() != expected:raise ValueError('Cambió el testigo '+name)
    script = out/Path(name).name
    new = raw.replace(b'builds/corregida8', ('builds/'+build.name).encode())
    for field in ('snapshot','sha256'):
        new = new.replace(previous[field].encode(), wheel[field].encode())
    script.write_bytes(new)
    with (out/(script.name+'.log')).open('xb') as log:
        subprocess.run([sys.executable,'-I',str(script)],cwd=out/('externo_b' if name.startswith('revision_b') else 'exterior'),stdout=log,stderr=subprocess.STDOUT,check=True)
def read(name):return json.loads((out/name).read_bytes())
a = read('grafo_resultados.json')
b = read('observaciones.json')
if a['snapshot'] != b['snapshot'] or b['snapshot'] != wheel['snapshot'] or b['wheel_sha256'] != wheel['sha256']:
    raise ValueError('Controles de otra versión')
if a['nearby_edges']:raise ValueError('La malla aún introduce una traslación fuera de la resolución admitida')
c = a['cases']
if c['automatico_decimal']['status'] not in ('FEASIBLE','OPTIMAL','UNKNOWN'):
    raise ValueError('Caso decimal rechazado '+str(c['automatico_decimal']['diagnostics']))
for case in ('limite_ordinario','limite_finito'):
    row=c[case]
    if row['status']!='UNKNOWN' or row['exit_code']!=4 or row['metadata']['stage']!='graph' or row['solver_invoked']:
        raise ValueError('Agotamiento de presupuesto no diagnosticado '+case)
graph = phase/'evidence/revision_a8/subgrafo_testigo-graph.json'
if sha256(graph.read_bytes()).hexdigest()!='0202318d04f5c01982009671a4fc674680a33363201e3b133cdf30bb5bd0a215':
    raise ValueError('Subgrafo original distinto')
base_cli=[sys.executable,'-I','-m','fms.cli','--root',str(build/'source')]
inst=out/'automatico_decimal.json'
def cli(name,args):
    capture = subprocess.run(base_cli+list(map(str,args)),cwd=out/'exterior',capture_output=True,check=True)
    (out/(name+'.stdout')).write_bytes(capture.stdout)
    return json.loads(capture.stdout)
witness=cli('subgrafo',['solve','--instance',inst,'--graphs',graph,'--profile','spatial-reference','--out',out/'subgrafo'])
replay=cli('replay-subgrafo',['spatial-replay','--instance',inst,'--plan',out/'subgrafo/plan.json','--out',out/'replay-subgrafo'])
if (witness['status'],witness['objective'],witness['movement_objective'])!=('OPTIMAL',12,4) or not replay['executable']:
    raise ValueError('El subgrafo verificable dejó de reproducir el óptimo 12/4')
responses={k:v['exit_code'] for k,v in b['runs'].items()}
expected={'simulacion':0, 'verificacion_original':0,'salida_reutilizada':2,'reanudar_original':0,
          'orden_pendiente':4,'acuse_futuro':4,'reanudar_futuro':2,'reanudar_prefijo':2,
          'orden_iniciada_sin_evento':4,'reanudar_pendiente':2,'muelle_inicial_discrepante':2,
          'sin_giro':4,'con_giro':0}
if responses != expected or b['prefijo']['check']['valid'] or b['prefijo']['hold']['valid'] or b['checkpoint_futuro']['valid'] or b['checkpoint']['valid']:
    raise ValueError('Controles de custodia inconsistentes: '+str(responses))
summary=dict(snapshot=wheel['snapshot'],wheel=wheel['sha256'],testigos=original,casos_B=responses,
                grafo_decimal=c['automatico_decimal']['status'],subgrafo_optimo=[12,4],replay_subgrafo=True,
                presupuesto={k:c[k]['status'] for k in ('limite_ordinario','limite_finito')})
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary))
