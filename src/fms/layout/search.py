"""Finite enumeration and seeded, bounded nearest-neighbour local descent."""
import csv
import json
import math
import random
from pathlib import Path
from fms.domain.schemas import load_instance
from fms.layout.candidates import apply_candidate
from fms.layout.config import LayoutConfig
from fms.layout.evaluator import evaluate
from fms.layout.cache import digest, VERSION
from fms.orchestration.state import atomic_json
from fms.orchestration.snapshot import snapshot


def _distance(a,b,bases):
    # Fill omitted positions with the common design baseline. Candidate lists can
    # describe coupled assembly moves (machine and serving arm) without inventing
    # intermediate, invalid assembly states.
    total=0.
    base=bases[0]
    for field,group in [('machine_positions','machines'),('arm_positions','arms'),('parking_positions','parking_slots')]:
        left=getattr(a,field);right=getattr(b,field)
        for item in getattr(base,group):
            p=left.get(item.id,item.position);q=right.get(item.id,item.position)
            # Stable norm lets out-of-bounds finite candidates reach preflight.
            total=math.hypot(total,*(x-y for x,y in zip(p,q)))
    return total


def _table(path,rows):
    fields=['candidate_id','scenario_id','status','objective','movement','operational_optimal','solver_status','cache_hit','cache_key','solver_runtime','build_runtime','geometry_runtime','verification_runtime','elapsed']
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)



def _plot(path,summaries):
    from html import escape
    width=720;height=60+42*len(summaries)
    maximum=max((s['score'][0] for s in summaries if s['eligible']),default=1) or 1
    pieces=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="12" y="24" font-family="sans-serif" font-size="16">Design mean final-unload makespan (ticks)</text>']
    for index,row in enumerate(summaries):
        y=48+index*42;label=escape(row['candidate_id'])
        pieces.append(f'<text x="12" y="{y+18}" font-family="sans-serif" font-size="13">{label}</text>')
        if row['eligible']:
            value=row['score'][0];length=400*value/maximum
            pieces.append(f'<rect x="180" y="{y}" width="{length}" height="26" fill="#3279a8"/>')
            pieces.append(f'<text x="{190+length}" y="{y+18}" font-family="sans-serif" font-size="13">{value:g}</text>')
        else:pieces.append(f'<text x="180" y="{y+18}" font-family="sans-serif" font-size="13" fill="#a42d2d">INELIGIBLE; see exclusions</text>')
    path.write_text(''.join(pieces)+'</svg>')


def optimize(config,out,root):
    config=LayoutConfig.model_validate(config) if isinstance(config,dict) else LayoutConfig.model_validate(config.model_dump())
    root=Path(root).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    code=snapshot(root);scenarios={s.id:s for s in config.scenarios};candidates={c.id:c for c in config.candidates}
    paths={sid:(root/scenario.instance).resolve() for sid,scenario in scenarios.items()}
    if {paths[s] for s in config.design_scenario_ids}&{paths[s] for s in config.evaluation_scenario_ids}:raise ValueError('design/evaluation cannot alias the same input file')
    # Hash all input bytes now; held-out parsing/evaluation happens after selection.
    import hashlib
    hashes={sid:hashlib.sha256(path.read_bytes()).hexdigest() for sid,path in paths.items()}
    bases={sid:load_instance(paths[sid]) for sid in config.design_scenario_ids}
    manifest=dict(schema_version='1',evaluator_version=VERSION,code_snapshot=code,config=config.model_dump(),config_hash=digest(config.model_dump()),
        scenarios={sid:dict(path=str(paths[sid]),sha256=hashes[sid],partition='design' if sid in bases else 'evaluation') for sid in scenarios},
        budget_policy='identical per scenario/candidate preset; each reference solve has at most two solver passes; global ledger may reduce allowance; cache reuse reports original work separately',
        inventory_policy='positions only; fixed IDs/capacities/profiles/jobs within each scenario',status='DESIGN_RUNNING')
    atomic_json(out/'manifest.json',manifest)
    design=[];oos=[];summaries=[];visited=set();history=[];cache_dir=out/'cache'
    def assess(cid):
        visited.add(cid);candidate=candidates[cid];rows=[]
        for sid in config.design_scenario_ids:
            try:instance=apply_candidate(bases[sid],candidate)
            except ValueError as exc:
                row=dict(status='INVALID',objective=None,movement=None,operational_optimal=False,reasons=[str(exc)],cache_hit=False,evidence={})
            else:row=evaluate(instance,config.evaluator,root,cache_dir,code_snapshot=code)
            row=dict(candidate_id=cid,scenario_id=sid,**row);rows.append(row);design.append(row)
        eligible=all(r['status']=='FEASIBLE' for r in rows)
        score=[sum(r['objective'] for r in rows)/len(rows),sum(r['movement'] for r in rows)/len(rows)] if eligible else None
        summary=dict(candidate_id=cid,eligible=eligible,score=score,feasibility_rate=sum(r['status']=='FEASIBLE' for r in rows)/len(rows),
            statuses={r['scenario_id']:r['status'] for r in rows})
        summaries.append(summary)
        with (out/'candidates.jsonl').open('a') as stream:stream.write(json.dumps(dict(candidate=candidate.model_dump(),**summary),sort_keys=True)+'\n')
        atomic_json(out/'design_results.json',design)
        return summary
    # Deterministic overwrite avoids mixing an interrupted/previous run's rows.
    (out/'candidates.jsonl').write_text('')
    if config.search.method=='enumeration':
        for cid in candidates:assess(cid)
    else:
        rng=random.Random(config.search.seed)
        current=config.search.start_candidate_id or rng.choice(list(candidates));incumbent=assess(current)
        while len(visited)<min(config.search.max_evaluations,len(candidates)):
            distances={cid:_distance(candidates[current],candidate,list(bases.values())) for cid,candidate in candidates.items() if cid!=current}
            tie={cid:rng.random() for cid in distances}
            neighbors=sorted(distances,key=lambda cid:(distances[cid],tie[cid],cid))[:config.search.neighbor_count]
            pending=[cid for cid in neighbors if cid not in visited]
            if not pending:history.append(dict(current=current,reason='NEIGHBORHOOD_EXHAUSTED'));break
            improving=[]
            for cid in pending:
                if len(visited)>=config.search.max_evaluations:break
                result=assess(cid)
                if result['eligible'] and (not incumbent['eligible'] or result['score']<incumbent['score']):improving.append(result)
            if not improving:history.append(dict(current=current,neighbors=pending,reason='NO_IMPROVING_NEIGHBOR'));break
            better=min(improving,key=lambda r:(r['score'],r['candidate_id']))
            history.append(dict(current=current,next=better['candidate_id'],neighbors=pending,reason='IMPROVEMENT'))
            current=better['candidate_id'];incumbent=better
    eligible=[s for s in summaries if s['eligible']]
    best=min(eligible,key=lambda s:(s['score'],s['candidate_id'])) if eligible else None
    # Invalid preflight is an exclusion under declared admissibility. Operational
    # INVALID/UNKNOWN cannot prove that an unobserved incumbent would be worse.
    def resolved(row):
        return row['operational_optimal'] if row['status']=='FEASIBLE' else row['status']=='INFEASIBLE' or (row['status']=='INVALID' and row.get('geometry',{}).get('status')=='INVALID')
    exact=bool(best) and config.search.method=='enumeration' and len(visited)==len(candidates) and all(resolved(r) for r in design)
    kind='NONE' if best is None else 'FINITE_SET_OPTIMAL' if exact else 'LOCAL_HEURISTIC' if config.search.method=='local' else 'BEST_CERTIFIED_INCUMBENT'
    certificate=dict(kind=kind,all_candidates_evaluated=len(visited)==len(candidates),candidate_count=len(candidates),evaluated_count=len(visited),
        scope='declared finite candidate set, admissibility, scenario average, finite graph/orientations/horizon; no continuous global optimum',
        global_continuous_optimum=False)
    selected=dict(schema_version='1',selected_candidate_id=best['candidate_id'] if best else None,candidate=candidates[best['candidate_id']].model_dump() if best else None,
        score=best['score'] if best else None,selection_status='SELECTED' if best else 'NO_ELIGIBLE_LAYOUT',certificate=certificate,
        design_scenario_ids=config.design_scenario_ids,design_results_hash=digest(design),code_snapshot=code,config_hash=manifest['config_hash'])
    atomic_json(out/'selected_layout.json',selected);selection_hash=digest(selected)
    # This write is the irreversible *logical* freeze: no OOS value participates
    # in any ranking or subsequent candidate proposal.
    manifest.update(status='SELECTION_FROZEN',selection_hash=selection_hash);atomic_json(out/'manifest.json',manifest)
    if best:
        for sid in config.evaluation_scenario_ids:
            if hashlib.sha256(paths[sid].read_bytes()).hexdigest()!=hashes[sid]:raise ValueError('held-out input changed after selection freeze')
            base=load_instance(paths[sid])
            try:instance=apply_candidate(base,candidates[best['candidate_id']])
            except ValueError as exc:row=dict(status='INVALID',objective=None,movement=None,operational_optimal=False,reasons=[str(exc)],cache_hit=False,evidence={})
            else:row=evaluate(instance,config.evaluator,root,cache_dir,code_snapshot=code)
            oos.append(dict(candidate_id=best['candidate_id'],scenario_id=sid,selection_hash=selection_hash,**row))
    if digest(json.loads((out/'selected_layout.json').read_text()))!=selection_hash:raise ValueError('selection changed during held-out evaluation')
    exclusions=[dict(candidate_id=r['candidate_id'],scenario_id=r['scenario_id'],status=r['status'],reasons=r.get('reasons',[])) for r in design if r['status']!='FEASIBLE']
    for name,value in [('oos_results',oos),('exclusions',exclusions),('search_history',history),('evaluation_receipts',design+oos)]:atomic_json(out/(name+'.json'),value)
    _table(out/'design_results.csv',design);_table(out/'oos_results.csv',oos)
    _plot(out/'design_scores.svg',summaries)
    result=dict(selected_candidate_id=selected['selected_candidate_id'],selection_status=selected['selection_status'],certificate=certificate,design_results=design,oos_results=oos,
        summaries=summaries,selection_hash=selection_hash,search_history=history)
    atomic_json(out/'results.json',result)
    manifest.update(status='FINISHED',artifacts={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in ['selected_layout.json','design_results.json','oos_results.json','design_results.csv','oos_results.csv','candidates.jsonl','exclusions.json','search_history.json','evaluation_receipts.json','results.json','design_scores.svg']})
    atomic_json(out/'manifest.json',manifest)
    return result
