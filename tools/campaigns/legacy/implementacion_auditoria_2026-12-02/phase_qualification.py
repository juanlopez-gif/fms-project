"""Check the current release evidence and authorize exactly one reviewed local diff."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from fms.orchestration.integration import ROUNDS, qualify
from fms.orchestration.schemas import Decision, ExecutionReport, ReviewReport
from fms.orchestration.seals import read_sealed, seal
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import _locks, _read, _summary
from fms.orchestration.state import atomic_json

p=Path(__file__).resolve().parent
def sha(path):return sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_bytes())
def need(condition,reason):
    if not condition:raise ValueError(reason)
def child(name):
    path=(p/name).absolute()
    need(path.is_relative_to(p) and path.resolve()==path and path.is_file(),'evidence path outside phase')
    return path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('declaration',type=Path)
    args=parser.parse_args()
    doc=read(args.declaration)
    frozen=read(child(doc['freeze']));tree=p/frozen['source'];code=frozen['snapshot']
    need(snapshot(tree)==code,'source differs from frozen tree')
    for name,h in frozen['inputs'].items():need(sha(child(name))==h,'frozen instrument differs '+name)
    logged=read(child(doc['wheel']));wheel=child(logged['path'])
    need(logged['snapshot']==code and sha(wheel)==logged['sha256'],'wheel identity differs')
    suite=ET.parse(child(doc['suite'])).getroot();tests=list(suite.iter('testcase'))
    need(len(tests)>=1155 and all(all(t.find(k) is None for k in ('failure','error','skipped')) for t in tests),'incomplete final suite')
    controls=read(child(doc['p1']));need(controls['total']==controls['conformes']==24 and controls['snapshot']==code and controls['wheel_sha256']==sha(wheel),'processing controls differ')
    replay=read(child(doc['archive']));need(replay['build_snapshot']==code and len(replay['cases'])==14 and all(r['executable'] for r in replay['cases'].values()),'archived physical controls incomplete')
    campaign=read(child(doc['campaign']));meta=read(child(doc['campaign_meta']))
    need(meta['identity']['build_snapshot']==code and meta['identity']['wheel_sha256']==sha(wheel)
         and meta['identity']['protocol_sha256']==frozen['inputs']['planificacion/protocolo_16.json']
         and campaign['complete'] and campaign['attempts']==24,'reserved experiment incomplete')
    hist=read(child(doc['historical']));need(hist['historical_status']=='all_14_verified' and len(hist['refs'])==14,'historical original unavailable')
    history_store=p/'evidence/release/sealed'
    for name,identity in hist['refs'].items():
        need(sha256(read_sealed(history_store,identity)).hexdigest()==identity,'historical record changed '+name)
    need(sha(p/'evidence/release/anexo_historico.md')==hist['appendix_sha256'],'historical appendix changed')
    runtime=read(child(doc['cycle']))
    need(runtime['status']=='REAL_CYCLE_VERIFIED' and runtime['snapshot']==code and runtime.get('interruption') and runtime.get('recovery'),'real interruption and resume incomplete')
    smoke=read(child(doc['readme']));need(smoke['package_snapshot']==code and smoke['physical_resume_equal'] and smoke['exit_code']==0,'published commands failed')
    browser=read(child(doc['browser']));need({r['width'] for r in browser}=={390,1440} and all(not r['errors'] for r in browser),'browser control incomplete')
    controls27=read(child(doc['physical27']));controls28=read(child(doc['paired28']))
    need(controls27['protocol_sha256']==frozen['inputs']['planificacion/protocolos_27_28.json']
         and controls27['suite']['exit_code']==0 and len(controls27['run_order'])==20,'physical experiments incomplete')
    for row in controls27['run_order']:
        need(sha(child(str(Path(doc['physical27']).parent/row['file'])))==row['sha256'],'physical trial altered')
        if row['case']=='27-positive':
            need(row['verified'] and row['status']=='OPTIMAL' and (row['objective'],row['movement'])==(12,4),'physical control changed')
    need(controls27['results']['candidate']['states_no_cutoff']==2 and controls27['results']['base']['states_no_cutoff']==40000,
         'long-arc control incomplete')
    need({(r['jobs'],r['negative']) for r in controls28}=={(n,neg) for n in (1,2,4) for neg in (False,True)}
         and len(controls28)==6 and all(r['physical_equality'] for r in controls28),'physical pairs disagree')
    raw28=[json.loads(line) for line in child(doc['trials28']).read_text().splitlines()]
    expected_versions={'candidate':code,'base':read(p/'ledger.json')['baseline_snapshot']}
    expected_pairs={(version,n,neg,rep) for version in expected_versions for n in (1,2,4)
                    for neg in (False,True) for rep in range(3)}
    need(len(raw28)==36 and {(r['version'],r['jobs'],r['negative'],r['repetition']) for r in raw28}==expected_pairs
         and all(r['protocol_sha256']==controls27['protocol_sha256']
                 and r['actual_code_snapshot']==expected_versions[r['version']] for r in raw28),'pair identity differs')
    kit=read(child(doc['bundle_check']))
    need(kit['snapshot']==code and kit['verified'] and kit['files']>=150
         and sha(child(doc['kit_archive']))==kit['archive_sha256'],'offline distribution differs')
    verdict=read(child(doc['global_verdict']))
    need(verdict['completed'] and not verdict['unmet'] and verdict['snapshot']==code,'global acceptance is open')
    for file in doc['control_receipts']:
        rc=read(child(file))
        need(rc['status']=='finished' and rc['exit_code']==0 and rc['source_snapshot']==rc['snapshot_after']==code
             and rc.get('child_identity') and sha(child(rc['log']))==rc['log_sha256'],'failed or stale qualification check '+file)
    required={'installed_suite','oracle','distribution','historical_archives','holdout','paired_benchmark','published_commands','browser'}
    need(required.issubset({read(child(f))['kind'] for f in doc['control_receipts']}),'control receipts missing')
    need(any(read(child(f))['id']==kit['receipt'] and read(child(f))['log_sha256']==kit['log_sha256'] for f in doc['control_receipts']),'kit lacks a matching executed receipt')
    candidate_hashes={doc[k]:sha(child(doc[k])) for k in ['freeze','wheel','suite','p1','archive','campaign','campaign_meta','historical','cycle','readme','browser','bundle_check','independent_C','global_verdict','physical27','paired28','trials28','kit_archive']}
    c=ReviewReport.model_validate_json(child(doc['independent_C']).read_bytes());need(c.role=='final_auditor' and c.verdict=='pass' and c.snapshot==code,'final audit differs')
    roles=('independent_math_round_1','independent_software_round_1','independent_math_round_2','independent_software_round_2')
    ledger_path=p/'ledger.json'
    with _locks([ledger_path]):
        ledger=_read(ledger_path)
        need(len(ledger['agent_calls'])<=ledger['max_agent_calls'] and _summary(ledger)['charged_seconds']<=ledger['limit_seconds']
             and datetime.now(timezone.utc)<datetime.fromisoformat(ledger['deadline_at']),'phase allowance exceeded')
        identities={(c.get('session'),c['role']) for c in ledger['agent_calls']}
    bindings={};review_paths=[];reviews_hash=[];row_judgments={}
    for i, (rep,role,call_role) in enumerate(zip(doc['reviews'],ROUNDS,roles,strict=True)):
        report=ReviewReport.model_validate_json(child(rep['report']).read_bytes())
        session=report.reviewer_session_id
        need((session,call_role) in identities,'unregistered review session')
        bindings[session]=[1+i//2,role]
        rows=read(child(rep['rows']))
        need(rows['snapshot']==code and rows['session']==session and len(rows['rows'])==32
             and {r['ref'] for r in rows['rows']}=={f'{n:02d}' for n in range(1,32)}|{'runtime'}
             and all(r['verdict']=='pass' for r in rows['rows']),'individual verifications incomplete')
        candidate_hashes[rep['rows']]=sha(child(rep['rows']))
        for judgment in rows['rows']:
            row_judgments.setdefault(judgment['ref'],[]).append(dict(session=session,role=role,round=1+i//2,
                document=rep['rows'],file_sha256=candidate_hashes[rep['rows']],verdict=judgment['verdict']))
        review_paths.append(child(rep['report']));reviews_hash.append(sha(review_paths[-1]))
    need(any(session==c.reviewer_session_id and role=='independent_final_auditor' for session,role in identities),'final auditor not registered')
    need(c.reviewer_session_id not in set(bindings)|set(doc['authors'])|{'/root'},'C is not independent')
    for name in [*doc['additional_evidence'], *doc['control_receipts']]:
        candidate_hashes[name]=sha(child(name))
    changes = set(subprocess.check_output(
        ['git','-C',str(tree),'diff','--name-only',ledger.get('baseline_commit','c56bc8b5c321f131d4f4c5953047c0685273884e'),frozen['commit']],
        text=True).splitlines())
    registry = {r['ref']:r for r in read(p/'matriz.json')}
    commands = [read(child(file)) for file in doc['control_receipts']]
    need(all(r['owner']=='/root' for r in commands),'aggregate executor cannot attest another operator’s commands')
    execution_dir = p/'decisions'/code[:12]/'ejecucion'
    execution_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    def record_execution(task, files, artifacts):
        report = ExecutionReport(task_id=task, executor_session_id='/root', snapshot=code,
            changed_files=sorted(files), commands=[r['id'] for r in commands],
            exit_codes=[r['exit_code'] for r in commands], artifacts=sorted(set(artifacts)),
            unresolved_items=[])
        path=execution_dir/(task+'.json')
        if path.exists():need(read(path)==report.model_dump(),'integrated execution report differs')
        else:atomic_json(path,report.model_dump())
        name=path.relative_to(p).as_posix()
        candidate_hashes[name]=sha(path)
        return name
    record_execution('FMS-AUD-RELEASE',changes,[*doc['control_receipts'],doc['suite'],doc['global_verdict'],doc['cycle'],doc['wheel']])
    for ref,judgments in sorted(row_judgments.items()):
        spec_file=child('planificacion/tasks/'+ref+'.json')
        spec=read(spec_file)
        attributed=registry.get(ref,{})
        touched={path.split('/source/',1)[1] for path in [*attributed.get('fuentes_modificadas',[]),*attributed.get('pruebas_modificadas',[])] if '/source/' in path}
        if ref == 'runtime':
            touched = {path for path in changes if path.startswith(('src/fms/orchestration/', 'tests/orchestration/'))}
        execution=record_execution(spec['task_id'],changes & touched,
             [*doc['control_receipts'],doc['cycle'] if ref=='runtime' else doc['suite'],doc['wheel']])
        decision_id='accept-'+ref+'-'+code[:12]
        outcome=Decision(task_id=spec['task_id'],decision_id=decision_id,decider_session_id='/root',
              selected_alternative='accept',alternatives=['accept','hold'],assumptions=[],
              rationale=f"Se verificó el criterio {ref} en cuatro dictámenes independientes sobre el mismo paquete instalado.")
        row_record=dict(decision=outcome.model_dump(),ref=ref,effective_when='referenced by the matching sealed local release gate',requirements=spec['requirement_ids'],
             dependencies=spec['dependencies'],task_spec_sha256=sha(spec_file),snapshot=code,wheel_sha256=sha(wheel),
             execution_report=execution,execution_sha256=candidate_hashes[execution],
             reviewers=judgments,control_receipts=doc['control_receipts'],global_verdict_sha256=candidate_hashes[doc['global_verdict']])
        target=p/'decisions'/code[:12]/(ref+'.json')
        if target.exists():need(read(target)==row_record,'individual decision differs for '+ref)
        else:atomic_json(target,row_record)
        candidate_hashes[target.relative_to(p).as_posix()]=sha(target)
    name=f"release-{code[:12]}-decision.json"
    decision=Decision(task_id='FMS-AUD-RELEASE',decision_id='release-'+code[:12],decider_session_id='/root',
                      selected_alternative='integrate',alternatives=['integrate','hold'],
                      rationale='Se verificaron las filas y el runtime en dos rondas sobre el mismo build. La decisión global se conserva por separado.',assumptions=[])
    document=dict(decision=decision.model_dump(),source_snapshot=code,base_snapshot=ledger['baseline_snapshot'],source_commit=frozen['commit'],
                  authors=doc['authors'],blocking_findings=[],review_hashes=reviews_hash,evidence_hashes=candidate_hashes)
    if (p/name).exists():need(read(p/name)==document,'previous decision differs')
    else:atomic_json(p/name,document)
    store=p/'sealed_release'
    gate=qualify(p/'planned_base',tree,p,p/name,review_paths,store,authors=doc['authors'],bindings=bindings)
    gate_name=p/f"gate-{code[:12]}.json"
    if gate_name.exists():need(read(gate_name)==gate,'previous gate differs')
    else:atomic_json(gate_name,gate)
    print(json.dumps(dict(gate=gate_name.name,sha256=seal(gate_name,store),snapshot=code,changed_files=len(gate['changes']))))

if __name__=='__main__':main()
