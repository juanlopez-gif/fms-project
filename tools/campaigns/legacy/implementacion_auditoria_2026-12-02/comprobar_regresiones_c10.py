"""Cross-check the independent C10 holdout and circular-equivalence experiments."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from fms.experiments.report import _campaign
from fms.orchestration.snapshot import build_snapshot

phase = Path(__file__).resolve().parent
project = phase.parents[1]
label = sys.argv[1]
build = phase/'builds'/label
wheel = json.loads((build/'wheel.json').read_bytes())
if build_snapshot()!=wheel['snapshot'] or sha256((phase/wheel['path']).read_bytes()).hexdigest()!=wheel['sha256']:
    raise ValueError('Wheel distinto del congelado')
old = phase/'evidence/revision_a10'
out = phase/'evidence'/('regresiones_c10_'+label)
out.mkdir(mode=0o700)
(out/'insumos').mkdir();(out/'exterior').mkdir()
def load(p):return json.loads(p.read_bytes())
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
hashes={'configuracion.json':'e1a2a91da681eb0286dfd849eb2174a706ea38da6fb1f43bb542b2db36d1d398',
        'solo_tolerancias.json':'25db4ec4166cf9fadacfcdaf3a9387eeddcc1b8082ed0a175558adec1af1ff5f',
        'solo_particion.json':'dfbc4d4dabacc6682822d2c429cdc3205cad7552c803dc72bdbabb95df310ddb',
        'insumos/circular.json':'b51fd0339e8b0fb4adba3548103ad236106b6ff6db8fd3659d3e538cba9099c4',
        'insumos/design.json':'1e7c55ed025b3a308b7e475d2baea4138b8854dacb7446cb349d92668b13cccd',
        'insumos/otra.json':'87c5c4c8faa16b1237aea66a3ee1f3c0540bd76e8089234b6a41946df976e8f2',
        'insumos/partida.json':'889ce21406b15c8a2a89224b5dfd6a6d9fa286e9d50bcc4de2b1717425d32440'}
for name,digest in hashes.items():
    if sha256((old/name).read_bytes()).hexdigest()!=digest:raise ValueError('Testigo modificado '+name)
    if name.startswith('insumos/'):shutil.copyfile(old/name,out/name)
cases={}
controls={}
for name in ('configuracion','solo_tolerancias','solo_particion','carga_distinta'):
    inputs=load(old/(('configuracion' if name=='carga_distinta' else name)+'.json'))
    for scenario in inputs['scenarios']:
        scenario['instance']='insumos/'+Path(scenario['instance']).name
    if name=='carga_distinta':
        next(s for s in inputs['scenarios'] if s['id']=='design')['process_scale']=0.5
    config=out/(name+'.json');write(config,inputs)
    folder=out/name
    call=subprocess.run([sys.executable,'-I','-m','fms.cli','--root',str(out),'benchmark','--config',str(config),'--out',str(folder)],cwd=out/'exterior',capture_output=True)
    (out/(name+'.stdout')).write_bytes(call.stdout);(out/(name+'.stderr')).write_bytes(call.stderr)
    if name in ('configuracion','solo_particion'):
        if call.returncode!=2 or b'duplicates design realization' not in call.stderr or (folder/'raw_runs.json').exists() or (folder/'attempts').exists():
            raise ValueError('La partición superpuesta no fue rechazada antes de evaluar '+name)
        cases[name]=dict(cli=call.returncode,estado=load(folder/'manifest.json')['status'],intentos_reservados=0)
        continue
    if call.returncode!=0:raise RuntimeError(call.stderr.decode())
    a=load(folder/'analysis/summary.json')
    count=1 if name=='solo_tolerancias' else 2
    if any(c['eligible_scenarios']!=count or (c['objective_delta_seconds']['interval95'] is None)!=(count==1) for c in a['comparisons']):
        raise ValueError('Número de grupos o intervalo de confianza distinto '+name)
    if any(not r['executable'] or (r['objective'],r['movement'])!=(13 if r['scenario_id']=='otra' else 12,4) for r in a['rows']):
        raise ValueError('El control de realización cambió la medida física')
    groups={r['scenario_id']:r['sampling_group_hash'] for r in a['rows']}
    if len(a['rows'])!=(6 if count==1 else 9) or len(set(groups.values()))!=count:raise ValueError('Cobertura física incompleta')
    cases[name]=dict(cli=0,filas=len(a['rows']),grupos=groups,comparaciones=[(c['method'],c['eligible_scenarios'],c['objective_delta_seconds']['interval95']) for c in a['comparisons']])
    controls[name]=folder

def replay(root, folder):
    rel=folder.relative_to(root)
    desc=dict(name=folder.name,raw_rows=str(rel/'raw_runs.json'),analysis=str(rel/'analysis/summary.json'),manifest=str(rel/'manifest.json'))
    version=load(folder/'manifest.json')['code_snapshot']
    return _campaign(root,desc,version,{})['attempts']

archive={}
for key,root,prefix in [('historica',project,project/'artifacts/p10/final3'),
                        ('v2',phase/'global_eval_corregida9',phase/'global_eval_corregida9/artifacts/global')]:
    archive[key]={name:replay(root,prefix/name) for name in ('benchmark','benchmark_demo')}
    if archive[key]!={'benchmark':108,'benchmark_demo':18}:raise ValueError('Archivo de ensayos incompleto')
archive['actual']={name:replay(out,folder) for name,folder in controls.items()}
try: replay(old,old/'campana')
except ValueError as exc:
    if 'duplicates design realization' not in str(exc):raise
    archive['historico_superpuesto_rechazado']=str(exc)
else:raise ValueError('El informe aceptó una campaña con su diseño en evaluación')
summary=dict(snapshot=wheel['snapshot'],wheel=wheel['sha256'],originales=hashes,casos=cases,reproduccion=archive)
write(out/'summary.json',summary)
print(json.dumps(summary,ensure_ascii=False))
