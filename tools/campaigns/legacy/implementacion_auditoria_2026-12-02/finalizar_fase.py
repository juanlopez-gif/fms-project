"""Publish the phase index only after local promotion, ordinary CLI verification and all individual decisions."""
import argparse
from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import shutil

from fms.orchestration.seals import read_sealed
from fms.orchestration.solver_budget import _locks, _read, _summary
from fms.orchestration.state import atomic_json

phase = Path(__file__).resolve().parent
read = lambda f: json.loads(f.read_bytes())
def need(value, why):
    if not value: raise ValueError(why)
def sha(path):
    with path.open('rb') as stream: return file_digest(stream,'sha256').hexdigest()
def deliver(path, target):
    if target.exists():need(sha(path)==sha(target),'occupied publication: '+str(target))
    else:shutil.copyfile(path,target)
def main():
    a=argparse.ArgumentParser()
    a.add_argument('label');a.add_argument('publico',type=Path);a.add_argument('anexo',type=Path)
    args=a.parse_args()
    build=phase/'builds'/args.label;description=read(build/'wheel.json');code=description['snapshot']
    accepted=read(phase/'postintegracion/verificacion.json')
    need(accepted['completed'] is True and not accepted['unmet'] and accepted['snapshot']==code
         and len(accepted['phases'])==11 and set(accepted['phases'].values())=={'accepted'},'ordinary CLI not accepted')
    gatepath=phase/f'gate-{code[:12]}.json';gate=read(gatepath)
    need(gate['candidate']==code and read_sealed(phase/'sealed_release',sha(gatepath))==gatepath.read_bytes(),'release gate differs')
    pub=args.publico.resolve();annex=args.anexo.resolve()
    pi=read(pub/'indice_compartible.json');ai=read(annex/'indice_anexo.json')
    need(ai['snapshot']==code and ai['indice_previo_sha256']==sha(pub/'indice_compartible.json'),'appendix differs')
    for folder,idx in [(pub,pi),(annex,ai)]:
        for name,expected in idx['archivos'].items():need(sha(folder/name)==expected,'document index mismatch '+name)
    for name,folder in [('INFORME_IMPLEMENTACION.md',pub),('ANEXO_POSTINTEGRACION.md',annex),('consumo.json',pub)]:
        deliver(folder/name,phase/name)
    matrix=read(phase/'matriz.json')
    per_ref={row['ref']:row for row in read(annex/'matriz_posterior.json')['decisiones']}
    need(len(matrix)==31 and len(per_ref)==32 and 'runtime' in per_ref,'incomplete decisions')
    for row in matrix:
        ref=row['ref'];proof=per_ref[ref];source=phase/proof['decision'];decision=read(source)
        need(sha(source)==proof['decision_sha256'] and decision['snapshot']==code
             and len(decision['reviewers'])==4 and {r['verdict'] for r in decision['reviewers']}=={'pass'},'invalid decision '+ref)
        row.update(estado='accepted',decision=proof['decision'],decision_sha256=proof['decision_sha256'],
            candidate={'commit':description['commit'],'snapshot':code,'estado':'integrado localmente'},
            revisiones_vigentes=[r['document'] for r in decision['reviewers']])
        row['reviews']=list(dict.fromkeys(row['reviews']+row['revisiones_vigentes']))
    atomic_json(phase/'matriz.json',matrix)
    activation=read(phase/'environments/active.json')
    need(activation['verified'] and activation['snapshot']==code and activation['release_sha256']==description['sha256'],'default wheel differs')
    now=datetime.now(timezone.utc).isoformat()
    with _locks([phase/'ledger.json']):
        ledger=_read(phase/'ledger.json');bal=_summary(ledger)
        need(len(ledger['agent_calls'])<=ledger['max_agent_calls'] and bal['charged_seconds']<=ledger['limit_seconds'],'budget exceeded')
        need(all(x['status']!='running' for x in ledger['commands']),'command still running')
        need(now<ledger['deadline_at'],'phase deadline passed')
        now=ledger.setdefault('finished_at',now)
        outstanding = {k:v for k,v in ledger['leases'].items() if v['status']!='settled'}
        if 'disposicion_reservas_finales' not in ledger:
            ledger['disposicion_reservas_finales'] = {
                k:dict(segundos_cargados=v['reserved_seconds'], tiempo_medido=None,
                       proceso_ausente=isinstance(v.get('pid'),int) and not Path('/proc',str(v['pid'])).exists(),
                       disposicion='cargo completo conservado sin devolución', comprobado=now)
                for k,v in outstanding.items()}
        ledger.update(status='completed',next_action='Cierre local aprobado.',final_snapshot=code)
        atomic_json(phase/'ledger.json',ledger)
    state=read(phase/'checkpoint.json')
    state.update(status='completed',phase_status='completed',finished_at=now,updated=now,modified=now,
            next_action='Cierre local aprobado.',real_runtime_cycle='REAL_CYCLE_VERIFIED',quorum='Dos rondas A/B limpias y auditor C independiente.',
            candidate_commit=description['commit'],candidate_snapshot=code,pending_verification_rows=[],blocked_product_rows=[],
            decisions={k:v['decision'] for k,v in per_ref.items()},resources=dict(agent_calls=len(ledger['agent_calls']),solver=bal),
            global_acceptance='postintegracion/verificacion.json')
    for row in state['versions']:
        if row['snapshot']==code:row.update(status='accepted',integrated_locally=True)
    atomic_json(phase/'checkpoint.json',state)
    files=[phase/name for name in ('INFORME_IMPLEMENTACION.md','ANEXO_POSTINTEGRACION.md','matriz.json','consumo.json','checkpoint.json','ledger.json','postintegracion/verificacion.json','environments/active.json')]
    files += [pub/'indice_compartible.json',annex/'indice_anexo.json',annex/'matriz_posterior.json',gatepath,
              build/'freeze.json',build/'wheel.json',phase/description['path'],build/'kit.tar.gz',build/'kit_validation.json',
              phase/('global_eval_'+args.label)/'artifacts/global/final_verdict.json',phase/'planificacion/protocolo_16.json',
              phase/'planificacion/protocolos_27_28.json']
    for folder, manifest in [(pub,pi),(annex,ai)]:
        files.extend(folder/name for name in manifest['archivos'])
    files.extend(phase/v['decision'] for v in per_ref.values())
    index={str(f.relative_to(phase)):sha(f) for f in files}
    atomic_json(phase/'INDICE.json',dict(snapshot=code,finalizado=now,informe_compartible=str((pub/'INFORME_IMPLEMENTACION.md').relative_to(phase)),anexo_compartible=str((annex/'ANEXO_POSTINTEGRACION.md').relative_to(phase)),archivos=index))
    print(json.dumps({'snapshot':code,'decisiones':len(per_ref),'integrado':True,'llamadas':len(ledger['agent_calls']),'solver':bal,'index_sha256':sha(phase/'INDICE.json')}))
if __name__=='__main__':main()
