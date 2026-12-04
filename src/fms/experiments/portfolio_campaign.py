"""Run a predeclared, paired portfolio campaign from an installed FMS wheel."""
import argparse
import fcntl
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import resource
from statistics import median
import subprocess
import sys
import time
from zipfile import ZipFile

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.state import atomic_json
from fms.routing.geometry import segment_free
from fms.routing.parallel_bounds import analytic_bound, gap_against_validated_makespan
from fms.routing.portfolio import solve
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime import digest, plan_digest


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed_identity(wheel):
    from fms.orchestration.snapshot import build_snapshot
    import fms
    package = Path(fms.__file__).resolve().parent
    manifest = package/'_build_manifest.json'
    with ZipFile(wheel) as archive:
        names=archive.namelist()
        if (len(names)!=len(set(names)) or not manifest.is_file()
                or archive.read('fms/_build_manifest.json')!=manifest.read_bytes()):
            raise ValueError('the executing distribution must match the supplied frozen wheel')
        modules={name.removeprefix('fms/'):hashlib.sha256(archive.read(name)).hexdigest()
                 for name in names if name.startswith('fms/') and name.endswith('.py')}
        if modules!=read(manifest)['files']:
            raise ValueError('wheel module bytes differ from the installed build manifest')
        declared=read(manifest)['files']
        archived={name.removeprefix('fms/'):hashlib.sha256(archive.read(name)).hexdigest()
                  for name in archive.namelist() if name.startswith('fms/') and name.endswith('.py')}
        metadata=[name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
        if (archived!=declared or len(metadata)!=1 or archive.read(metadata[0]).decode()!=
                importlib.metadata.distribution('fms-research').read_text('METADATA')):
            raise ValueError('wheel source or metadata differs from executing distribution')
    return dict(wheel_sha256=sha(wheel),build_snapshot=build_snapshot(),module=str(package),interpreter=sys.executable)


def scheduled(protocol):
    tasks=[]
    for rep in range(protocol['reinicios_frios_independientes_por_semilla']):
        for si, seed in enumerate(protocol['semillas']):
            for mi, case in enumerate(protocol['instancias']):
                policies=protocol['politicas']
                for policy in policies if (rep+si+mi)%2==0 else reversed(policies):
                    tasks.append(dict(index=len(tasks),replicate=rep+1,seed=seed,map=case['nombre'],role=case['rol'],
                        policy=policy,case=case,workers=protocol['workers'],iterations=protocol['max_iterations'],
                        seconds=protocol['tiempo_max_busqueda_por_intento_s'],cuts=protocol['cortes_comunes_wall_s']))
    if len(tasks)!=protocol['intentos_programados'] or len({(t['replicate'],t['seed'],t['map'],t['policy']) for t in tasks})!=len(tasks):
        raise ValueError('campaign schedule must contain exactly its distinct declared attempts')
    return tasks


def configured(task,source):
    if sha(source)!=task['case']['sha256']:
        raise ValueError('reserved input bytes differ')
    instance=load_instance(source)
    if instance.content_hash()!=task['case']['instance_hash']:
        raise ValueError('reserved physical input hash differs')
    data=instance.model_dump()
    data['seeds']['solver']=task['seed']
    data['solver_config'].update(random_seed=task['seed'], workers=task['workers'])
    return Instance.model_validate(data)


def process_leases():
    from fms.orchestration.solver_budget import inherited_paths, _locks, _read
    paths=inherited_paths()
    if not paths:
        return None
    path=Path(paths[0])
    with _locks([path]):
        ledger=_read(path)
    return {key:v for key,v in ledger['leases'].items() if v.get('pid')==os.getpid()}


def solver_time(plan, before):
    leases=process_leases()
    if leases is not None:
        rows=[v for key,v in leases.items() if key not in before]
        return dict(seconds=sum(v.get('measured_seconds',0.) for v in rows),
                    source='measured leases for this child PID and attempt',calls=len(rows))
    return dict(seconds=plan.metadata.get('cp_seconds'),source='portfolio planner CP runtime',calls=None)


def observe(task,instance,folder,identity):
    code=identity['build_snapshot']
    atomic_json(folder/'instance.json',instance.model_dump(mode='json'))
    bound=analytic_bound(instance,code_snapshot=code)
    blocked=[v.id for v in instance.vehicles if not segment_free(instance,v,v.initial_position,v.initial_position)]
    curve=[]
    def retain(plan):
        # The planner calls this only after the accepting independent replay.
        at=time.monotonic()-start
        raw=plan.model_dump(mode='json')
        name=f'incumbent-{len(curve):03}.json'
        atomic_json(folder/name,raw)
        curve.append(dict(at_s=at,plan=name,sha256=sha(folder/name),plan_hash=plan_digest(raw)))
    prior_leases=process_leases()
    cpu=time.process_time()
    start=time.monotonic()
    final=solve(instance,code_snapshot=code,root=folder,max_seconds=task['seconds'],
                max_iterations=task['iterations'],policy=task['policy'],on_incumbent=retain)
    search_wall=time.monotonic()-start
    search_cpu=time.process_time()-cpu
    atomic_json(folder/'final_plan.json',final.model_dump(mode='json'))
    unit=instance.time_unit.seconds_per_tick
    for point in curve:
        plan=read(folder/point['plan'])
        bundle=verify_bundle(instance,plan,code_snapshot=code)
        if not bundle['report']['executable'] or bundle['report']['plan_hash']!=point['plan_hash']:
            raise ValueError('retained incumbent failed independent replay')
        bundle_name=point['plan'].replace('.json','-bundle.json')
        atomic_json(folder/bundle_name,{'instance':instance.model_dump(mode='json'),**bundle})
        gap=gap_against_validated_makespan(instance,bound,plan['objective'])
        point.update(bundle=bundle_name,bundle_sha256=sha(folder/bundle_name),trace_hash=bundle['report']['trace_hash'],
                     actions_hash=digest(plan['actions']),trajectories_hash=digest(plan['trajectories']),
                     custody_hash=digest(bundle['trace']['snapshots']),makespan_ticks=plan['objective'],
                     movement_ticks=plan['movement_objective'],makespan_s=plan['objective']*unit,
                     movement_s=plan['movement_objective']*unit,gap=gap)
    by_cut={str(cut):next((dict(p) for p in reversed(curve) if p['at_s']<=cut),None) for cut in task['cuts']}
    return dict(task=task,identity=identity,instance_hash=instance.content_hash(),pid=os.getpid(),status=final.status,
                stop_reason=final.metadata.get('stop_reason'),initial_footprint_blocked=blocked,
                search_wall_s=search_wall,overrun_s=max(0,search_wall-task['seconds']),search_cpu_s=search_cpu,
                wall_including_audit_s=time.monotonic()-start,cpu_including_audit_s=time.process_time()-cpu,
                peak_RSS_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,solver_time=solver_time(final,prior_leases),
                diagnostics=final.diagnostics,search_attempts=final.metadata.get('search_attempts',[]),
                seconds_per_tick=unit,bound=bound,curve=curve,cuts=by_cut,final_plan_sha256=sha(folder/'final_plan.json'))


def summarize(rows):
    summaries=[];by_map=[];pairs=[]
    for cut in rows[0]['task']['cuts']:
        key=str(cut)
        for policy in sorted({r['task']['policy'] for r in rows}):
            group=[r for r in rows if r['task']['policy']==policy]
            def coverage(group):
                times=[r['curve'][0]['at_s'] if r.get('cuts',{}).get(key) is not None else None for r in group]
                observed=[t for t in times if t is not None]
                return dict(cut_s=cut,policy=policy,attempted=len(group),executable=len(observed),
                    rate=len(observed)/len(group),censored=len(group)-len(observed),first_plan_s=times,
                    median_first_s=median(observed) if observed else None,
                    range_first_s=[min(observed),max(observed)] if observed else None)
            summaries.append(coverage(group))
            for case,role in sorted({(r['task']['map'],r['task']['role']) for r in group}):
                by_map.append(dict(map=case,role=role,**coverage([r for r in group if r['task']['map']==case and r['task']['role']==role])))
        grouped={}
        for row in rows:
            t=row['task']
            grouped.setdefault((t['map'],t['seed'],t['replicate']),{})[t['policy']]=row.get('cuts',{}).get(key)
        for (case,seed,rep),values in grouped.items():
            a,b=values['portfolio'],values['missions_first']
            pairs.append(dict(map=case,seed=seed,replicate=rep,cut_s=cut,complete=bool(a and b),
                delta_makespan_s=b['makespan_s']-a['makespan_s'] if a and b else None,
                delta_movement_s=b['movement_s']-a['movement_s'] if a and b else None))
    valid=all(r['status'] not in {'PROCESS_ERROR','INTERRUPTED'} and
              (r['task']['role']!='control_negativo' or (r['initial_footprint_blocked'] and not r['curve'])) for r in rows)
    return dict(complete=valid,attempts=len(rows),coverage=summaries,coverage_by_map=by_map,paired_differences=pairs,
        limits='Conditional on these reserved maps; solver seeds and cold restarts are repeated measures of the same geometry.')


def verify_attempt_outputs(folder, row, instance, process):
    if process and sha(folder/'process.log') != process['log_sha256']:
        raise ValueError('process log differs from its recorded hash')
    if row is None:
        return
    if sha(folder/'final_plan.json') != row['final_plan_sha256']:
        raise ValueError('final plan differs from its recorded hash')
    if read(folder/'instance.json') != instance.model_dump(mode='json'):
        raise ValueError('saved attempt inputs differ from the declared instance')
    for point in row['curve']:
        if sha(folder/point['plan'])!=point['sha256'] or sha(folder/point['bundle'])!=point['bundle_sha256']:
            raise ValueError('stored incumbent or replay changed')


def campaign(protocol_path,wheel,out,resume):
    protocol=read(protocol_path)
    identity=installed_identity(wheel)
    identity['protocol_sha256']=sha(protocol_path)
    root=protocol_path.parent.parent
    tasks=scheduled(protocol)
    out.mkdir(parents=True,exist_ok=True)
    lock=(out/'campaign.lock').open('a')
    with lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        manifest=out/'campaign.json'
        declaration=dict(identity=identity,tasks=tasks)
        if manifest.exists():
            if not resume or read(manifest)!=declaration:
                raise ValueError('existing campaign requires --resume and identical declaration and build')
        else:
            if any(p.name!='campaign.lock' for p in out.iterdir()):
                raise ValueError('campaign output must be new')
            atomic_json(manifest,declaration)
        rows=[]
        for task in tasks:
            folder=out/f"attempt-{task['index']:02}"
            folder.mkdir(exist_ok=True)
            source=(root/task['case']['archivo']).resolve()
            instance=configured(task,source)
            launch=folder/'launch.json'
            result=folder/'worker.json'
            receipt=folder/'process.json'
            argv=[sys.executable,'-I','-m','fms.experiments.portfolio_campaign','--worker',str(launch)]
            request=dict(task=task,source=str(source),wheel=str(wheel),identity=identity,argv=argv)
            if launch.exists():
                prior=read(launch)
                # A copied, self-contained campaign may have moved. Inputs and wheel are
                # authenticated independently and the historical invocation is never re-run.
                if prior.get('task')!=task or prior.get('identity')!=identity:
                    raise ValueError('stored launch differs from the declared attempt')
            else:
                atomic_json(launch,request)
                before=time.monotonic()
                with (folder/'process.log').open('w') as log:
                    # The child inherits the campaign lock if the coordinator exits.
                    child=subprocess.run(argv,cwd=folder,stdout=log,stderr=subprocess.STDOUT,pass_fds=(lock.fileno(),))
                atomic_json(receipt,dict(exit_code=child.returncode,wall_s=time.monotonic()-before,
                                         log_sha256=sha(folder/'process.log'),worker_sha256=sha(result) if result.exists() else None))
            process=read(receipt) if receipt.exists() else None
            row=read(result) if result.exists() else None
            verify_attempt_outputs(folder,row,instance,process)
            if row is not None:
                if row['task']!=task or row['identity']!=identity or row['instance_hash']!=instance.content_hash():
                    raise ValueError('worker receipt identity differs')
                if receipt.exists() and (read(receipt)['worker_sha256']!=sha(result) or read(receipt)['exit_code']!=0):
                    raise ValueError('worker result differs from recorded process outcome')
                row['process']=read(receipt) if receipt.exists() else {'exit_code':None,'recovered_after_coordinator_interruption':True}
            else:
                row=dict(task=task,identity=identity,instance_hash=instance.content_hash(),
                    status='PROCESS_ERROR' if receipt.exists() else 'INTERRUPTED',curve=[],cuts={},process=read(receipt) if receipt.exists() else None)
            rows.append(row)
            atomic_json(out/'rows.json',rows)
        summary=summarize(rows)
        atomic_json(out/'summary.json',summary)
        return summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--protocol',type=Path)
    parser.add_argument('--wheel',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--worker',type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args(argv)
    if args.worker:
        info=read(args.worker)
        identity=installed_identity(Path(info['wheel']))
        if identity!={k:v for k,v in info['identity'].items() if k!='protocol_sha256'}:
            raise ValueError('child loaded a different distribution')
        instance=configured(info['task'],Path(info['source']))
        atomic_json(args.worker.parent/'worker.json',observe(info['task'],instance,args.worker.parent,info['identity']))
        return 0
    if not (args.protocol and args.wheel and args.out):
        parser.error('--protocol, --wheel and --out are required')
    summary=campaign(args.protocol.resolve(),args.wheel.resolve(),args.out.resolve(),args.resume)
    print(json.dumps({'complete':summary['complete'],'attempts':summary['attempts']}))
    return 0 if summary['complete'] else 4


if __name__=='__main__':
    raise SystemExit(main())
