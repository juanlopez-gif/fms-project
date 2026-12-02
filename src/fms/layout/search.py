"""Finite enumeration and seeded, bounded nearest-neighbour local descent."""
import csv
from copy import deepcopy
import json
import math
import random
from pathlib import Path
from fms.domain.schemas import load_instance, TimeUnit
from fms.domain.structured_input import read_document
from fms.layout.candidates import apply_candidate, scenario_identity
from fms.layout.config import BUDGETED_SPATIAL_PROFILES, LayoutConfig
from fms.layout.evaluator import evaluate
from fms.layout.cache import digest, VERSION
from fms.orchestration.state import atomic_json
from fms.orchestration.snapshot import build_snapshot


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
    fields=['candidate_id','scenario_id','seconds_per_tick','status','objective','movement','operational_optimal','solver_status','cache_hit','cache_key','solver_runtime','build_runtime','geometry_runtime','verification_runtime','elapsed']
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


def _score(row):
    """An unsuccessful run contributes no incumbent, regardless of its cost."""
    return (row['objective'], row['movement']) if row['status'] == 'FEASIBLE' else None


def _primary_lower_sum(rows):
    bounds = [row.get('makespan_lower_bound') for row in rows]
    if not bounds or any(
        not isinstance(bound, dict) or bound.get('scope') != 'validated_spatial_makespan'
        or type(bound.get('lower_bound_ticks')) is not int or bound['lower_bound_ticks'] < 0
        or bound.get('instance_hash') != row.get('instance_hash')
        for bound,row in zip(bounds, rows)
    ):
        return None
    return sum(bound['lower_bound_ticks'] for bound in bounds)


def _strictly_dominated(candidate_lower_sum, best_upper_sum):
    # Equality still admits a better secondary objective or ID tie-break.
    return (candidate_lower_sum is not None and best_upper_sum is not None
            and candidate_lower_sum > best_upper_sum)


def optimize(config,out,root):
    config=LayoutConfig.model_validate(config) if isinstance(config,dict) else LayoutConfig.model_validate(config.model_dump())
    root=Path(root).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    code=build_snapshot();scenarios={s.id:s for s in config.scenarios};candidates={c.id:c for c in config.candidates}
    paths={sid:(root/scenario.instance).resolve() for sid,scenario in scenarios.items()}
    if {paths[s] for s in config.design_scenario_ids}&{paths[s] for s in config.evaluation_scenario_ids}:raise ValueError('design/evaluation cannot alias the same input file')
    # Hash all input bytes now; held-out parsing/evaluation happens after selection.
    import hashlib
    hashes={sid:hashlib.sha256(path.read_bytes()).hexdigest() for sid,path in paths.items()}
    if {hashes[s] for s in config.design_scenario_ids}&{hashes[s] for s in config.evaluation_scenario_ids}:
        raise ValueError('design and evaluation contain byte-identical scenario inputs')
    bases={sid:load_instance(paths[sid]) for sid in config.design_scenario_ids}
    # Compare campaign metadata only. Held-out demand and candidate outcomes
    # do not enter selection or pruning.
    units = {sid: base.time_unit.seconds_per_tick for sid, base in bases.items()}
    for sid in config.evaluation_scenario_ids:
        document = read_document(paths[sid], label="instance")
        if not isinstance(document, dict) or 'time_unit' not in document:
            raise ValueError(f"{sid}: scenario time_unit is required")
        units[sid] = TimeUnit.model_validate(document['time_unit']).seconds_per_tick
    if len(set(units.values())) != 1:
        raise ValueError(f"layout comparison requires a common seconds_per_tick across all scenarios: {units}")
    seconds_per_tick = next(iter(units.values()))
    design_identities={scenario_identity(base) for base in bases.values()}
    manifest=dict(schema_version='1',evaluator_version=VERSION,code_snapshot=code,config=config.model_dump(),config_hash=digest(config.model_dump()),
        score_unit=dict(unit='ticks',seconds_per_tick=seconds_per_tick),
        scenarios={sid:dict(path=str(paths[sid]),sha256=hashes[sid],seconds_per_tick=units[sid],partition='design' if sid in bases else 'evaluation') for sid in scenarios},
        budget_policy='identical per scenario/candidate preset; each reference solve has at most two solver passes; global ledger may reduce allowance; cache reuse reports original work separately',
        inventory_policy='positions only; fixed IDs/capacities/profiles/jobs within each scenario',status='DESIGN_RUNNING')
    if config.search.refinement is not None:
        manifest['budget_policy'] = (
            'equal base presets, bounded finalist re-evaluation, full incumbent retention, '
            'strict validated primary domination only, held-out budget configured separately or inherited'
        )
    atomic_json(out/'manifest.json',manifest)
    design=[];oos=[];summaries=[];visited=set();history=[];cache_dir=out/'cache'
    attempts=[];observations={};retained={};deduplicated={}
    evaluated_design_identities=set()

    def measure(instance, evaluator):
        evaluated_design_identities.add(scenario_identity(instance))
        key = (instance.content_hash(), digest(evaluator.model_dump()))
        if key not in deduplicated:
            result = evaluate(instance, evaluator, root, cache_dir, code_snapshot=code)
            deduplicated[key] = result
            return result
        prior = deduplicated[key]
        row = deepcopy(prior)
        row.update(
            deduplicated=True, original_execution=prior, geometry_runtime=0.0,
            verification_runtime=0.0, solver_runtime=0.0, build_runtime=0.0,
            bound_wall_seconds=0.0, bound_solver_seconds=0.0,
            planning_wall_seconds=0.0, cache_lookup_wall_seconds=0.0, cpu_seconds=0.0,
            elapsed=0.0,
        )
        return row

    def assess(cid, evaluator=None, stage='base'):
        evaluator = evaluator or config.evaluator
        visited.add(cid);candidate=candidates[cid];rows=[];lower_rows=[]
        for sid in config.design_scenario_ids:
            try:instance=apply_candidate(bases[sid],candidate)
            except ValueError as exc:
                row=dict(status='INVALID',objective=None,movement=None,operational_optimal=False,reasons=[str(exc)],cache_hit=False,evidence={})
            else:row=measure(instance,evaluator)
            row=dict(candidate_id=cid,scenario_id=sid,stage=stage,seconds_per_tick=units[sid],**row)
            attempts.append(row)
            ident=(cid,sid)
            observations.setdefault(ident,[]).append(row)
            available=observations[ident]
            incumbent=[r for r in available if _score(r) is not None]
            retained[ident]=min(incumbent,key=_score) if incumbent else available[-1]
            rows.append(retained[ident])
            bounded=[r for r in available if _primary_lower_sum([r]) is not None]
            lower_rows.append(max(bounded,key=lambda r:_primary_lower_sum([r])) if bounded else available[-1])
        eligible=all(r['status']=='FEASIBLE' for r in rows)
        score_sum=[sum(r['objective'] for r in rows),sum(r['movement'] for r in rows)] if eligible else None
        score=[value/len(rows) for value in score_sum] if eligible else None
        summary=dict(candidate_id=cid,eligible=eligible,score=score,score_sum=score_sum,primary_lower_sum=_primary_lower_sum(lower_rows),
            feasibility_rate=sum(r['status']=='FEASIBLE' for r in rows)/len(rows),
            statuses={r['scenario_id']:r['status'] for r in rows})
        summaries[:]=[prior for prior in summaries if prior['candidate_id']!=cid]
        summaries.append(summary)
        design[:]=list(retained.values())
        with (out/'candidates.jsonl').open('a') as stream:stream.write(json.dumps(dict(candidate=candidate.model_dump(),stage=stage,**summary),sort_keys=True)+'\n')
        atomic_json(out/'design_results.json',design)
        atomic_json(out/'design_attempts.json',attempts)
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
    refinement=config.search.refinement
    if refinement is not None:
        extra=config.evaluator.model_copy(update=refinement.model_dump(exclude={'max_finalists'}))
        progressed=set()
        refined=0
        while refined<refinement.max_finalists:
            upper=min((s['score_sum'][0] for s in summaries if s['eligible']),default=None)
            pending=[]
            for summary in summaries:
                cid=summary['candidate_id']
                if cid in progressed:
                    continue
                lower=summary['primary_lower_sum']
                if _strictly_dominated(lower, upper):
                    history.append(dict(candidate_id=cid,reason='STRICT_PRIMARY_BOUND',
                                        primary_lower_sum=lower,best_primary_upper_sum=upper))
                    progressed.add(cid)
                else:
                    pending.append(summary)
            if not pending:
                break
            # An unknown lower bound remains open. Compare complete primary
            # bounds first when several contenders are available.
            choice=min(pending,key=lambda s:(
                s['primary_lower_sum'] is not None, s['primary_lower_sum'] or 0,
                s['score_sum'] or [math.inf,math.inf], s['candidate_id'],
            ))
            cid=choice['candidate_id']
            updated=assess(cid,extra,'refinement')
            progressed.add(cid)
            refined+=1
            history.append(dict(candidate_id=cid,reason='REFINED',budget=extra.model_dump(),
                                before=choice['score'],retained=updated['score']))
    eligible=[s for s in summaries if s['eligible']]
    best=min(eligible,key=lambda s:(s['score_sum'],s['candidate_id'])) if eligible else None
    # Invalid preflight is an exclusion under declared admissibility. Operational
    # INVALID/UNKNOWN cannot prove that an unobserved incumbent would be worse.
    def resolved(row):
        return row['operational_optimal'] if row['status']=='FEASIBLE' else row['status']=='INFEASIBLE' or (row['status']=='INVALID' and row.get('geometry',{}).get('status')=='INVALID')
    exact=bool(best) and config.search.method=='enumeration' and len(visited)==len(candidates) and all(resolved(r) for r in design)
    kind='NONE' if best is None else 'FINITE_SET_OPTIMAL' if exact else 'LOCAL_HEURISTIC' if config.search.method=='local' else 'BEST_CERTIFIED_INCUMBENT'
    certificate=dict(kind=kind,all_candidates_evaluated=len(visited)==len(candidates),candidate_count=len(candidates),evaluated_count=len(visited),
        scope='declared finite candidate set, admissibility, scenario average, finite graph/orientations/horizon; no continuous global optimum',
        global_continuous_optimum=False,score_unit=manifest['score_unit'])
    if config.evaluator.profile in BUDGETED_SPATIAL_PROFILES:
        competitive=[s['candidate_id'] for s in summaries if best is None or
                     not _strictly_dominated(s['primary_lower_sum'],best['score_sum'][0])]
        certificate['uncertainty']=dict(
            competitive_candidates=sorted(competitive), unvisited_candidates=sorted(set(candidates)-visited),
            primary_unit='sum of design makespans in ticks',
            intervals=[dict(candidate_id=s['candidate_id'],lower=s['primary_lower_sum'],
                            upper=s['score_sum'][0] if s['eligible'] else None) for s in summaries],
        )
        certificate['finite_primary_proven'] = (
            best is not None and len(visited)==len(candidates)
            and all(s['primary_lower_sum'] is not None and s['primary_lower_sum']>=best['score_sum'][0]
                    for s in summaries)
        )
    selected=dict(schema_version='1',selected_candidate_id=best['candidate_id'] if best else None,candidate=candidates[best['candidate_id']].model_dump() if best else None,
        score=best['score'] if best else None,selection_status='SELECTED' if best else 'NO_ELIGIBLE_LAYOUT',certificate=certificate,
        design_scenario_ids=config.design_scenario_ids,design_results_hash=digest(design),code_snapshot=code,config_hash=manifest['config_hash'])
    atomic_json(out/'selected_layout.json',selected);selection_hash=digest(selected)
    # This write is the irreversible *logical* freeze: no OOS value participates
    # in any ranking or subsequent candidate proposal.
    manifest.update(status='SELECTION_FROZEN',selection_hash=selection_hash);atomic_json(out/'manifest.json',manifest)
    if best:
        heldout_evaluator=config.evaluation_evaluator or config.evaluator
        for sid in config.evaluation_scenario_ids:
            if hashlib.sha256(paths[sid].read_bytes()).hexdigest()!=hashes[sid]:raise ValueError('held-out input changed after selection freeze')
            base=load_instance(paths[sid])
            if scenario_identity(base) in design_identities:
                raise ValueError('held-out scenario duplicates the physical design inputs')
            try:instance=apply_candidate(base,candidates[best['candidate_id']])
            except ValueError as exc:row=dict(status='INVALID',objective=None,movement=None,operational_optimal=False,reasons=[str(exc)],cache_hit=False,evidence={})
            else:
                if scenario_identity(instance) in evaluated_design_identities:
                    raise ValueError('held-out scenario duplicates an evaluated design layout')
                row=evaluate(instance,heldout_evaluator,root,cache_dir,code_snapshot=code)
            oos.append(dict(candidate_id=best['candidate_id'],scenario_id=sid,selection_hash=selection_hash,seconds_per_tick=units[sid],**row))
    if digest(json.loads((out/'selected_layout.json').read_text()))!=selection_hash:raise ValueError('selection changed during held-out evaluation')
    exclusions=[dict(candidate_id=r['candidate_id'],scenario_id=r['scenario_id'],status=r['status'],reasons=r.get('reasons',[])) for r in design if r['status']!='FEASIBLE']
    for name,value in [('oos_results',oos),('exclusions',exclusions),('search_history',history),('evaluation_receipts',attempts+oos)]:atomic_json(out/(name+'.json'),value)
    _table(out/'design_results.csv',design);_table(out/'oos_results.csv',oos)
    _plot(out/'design_scores.svg',summaries)
    result=dict(selected_candidate_id=selected['selected_candidate_id'],selection_status=selected['selection_status'],certificate=certificate,design_results=design,oos_results=oos,
        summaries=summaries,selection_hash=selection_hash,search_history=history)
    atomic_json(out/'results.json',result)
    manifest.update(status='FINISHED',artifacts={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in ['selected_layout.json','design_results.json','design_attempts.json','oos_results.json','design_results.csv','oos_results.csv','candidates.jsonl','exclusions.json','search_history.json','evaluation_receipts.json','results.json','design_scores.svg']})
    atomic_json(out/'manifest.json',manifest)
    return result
