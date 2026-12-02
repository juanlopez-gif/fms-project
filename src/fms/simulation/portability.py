"""Data-only simulated mobile profile substitution and reproducible comparison."""
from copy import deepcopy
from pathlib import Path
from typing import Annotated, Literal
from pydantic import Field,StrictInt
from fms.domain.schemas import StrictModel,MobileProfile,Instance,load_instance
from fms.simulation.perturbations import PerturbationConfig
from fms.validation.spacetime import digest

class ProfileCase(StrictModel):
    name: str=Field(min_length=1)
    profile: MobileProfile

class PortabilityConfig(StrictModel):
    instance: str
    profiles: Annotated[list[ProfileCase],Field(min_length=2)]
    seeds: Annotated[list[StrictInt],Field(min_length=1)] = [0]
    perturbations: PerturbationConfig=Field(default_factory=PerturbationConfig)
    max_seconds: float=Field(default=10.,gt=0,allow_inf_nan=False)
    incompatible_instances: list[str]=[]
    expectations: dict[str,dict[str,Literal['executable','initial_geometry_rejection']]]=Field(default_factory=dict)


def apply_profile(instance,profile):
    """Full schema validation plus profile-sensitive graph keys; no brand branch."""
    profile=MobileProfile.model_validate(profile)
    raw=instance.model_dump(mode='json')
    for vehicle in raw['vehicles']:vehicle['profile']=profile.model_dump(mode='json')
    return Instance.model_validate(raw)


def _export_interrupted(instance, receipt, out, verified=None):
    from math import isfinite, pi
    from fms.validation.perturbations import verify_checkpoint
    from fms.visualization.spatial import export_spatial

    trace = receipt['actual_trace']
    checkpoint = receipt.get('checkpoint')
    diagnostics = [*receipt.get('diagnostics', []), *trace.get('diagnostics', [])]
    segments, terminal_poses, observed_intervals, recorded_turn_arcs = [], {}, [], {}
    if checkpoint is not None:
        if verified is None:
            verified = verify_checkpoint(instance, checkpoint, include_geometry=True)
        diagnostics.extend(verified['diagnostics'])
        if verified['valid']:
            # The controller reports the outcome separately from the prefix's
            # replay status. Both must describe the same recorded batch history.
            if trace == dict(checkpoint['trace'], status=trace['status']):
                segments = [*checkpoint['paths'], *checkpoint['pending_segments']]
                terminal_poses = checkpoint['poses']
                # The checker establishes stationary gaps and an active service
                # from the recorded commands. Only their observed portion is
                # presented; the full validation footprint remains available to
                # the checker. Recorded moves keep their original interpolation.
                existing = {(s['vehicle_id'], s['start'], s['end']) for s in segments}
                stop = checkpoint['timestamp']
                observed_intervals = [
                    {**s, 'end': min(s['end'], stop)} for s in verified['verified_segments']
                    if s['type'] in {'WAIT', 'SERVICE'} and s['start'] < stop
                    and (s['vehicle_id'], s['start'], s['end']) not in existing
                ]
                # Recorded controller poses during a turn use this signed
                # modulo-2π convention. Preserve it in checkpoint views so
                # playback meets the authenticated last pose continuously.
                for index, segment in enumerate(segments):
                    if segment['type'] == 'TURN' and segment['start'] < stop:
                        arc = (segment['end_yaw'] - segment['start_yaw'] + pi) % (2*pi) - pi
                        recorded_turn_arcs[index] = arc if isfinite(arc) else None
            else:
                diagnostics.append(dict(code='TRACE_PREFIX_MISMATCH',
                                        detail='actual trace differs from verified checkpoint'))
    trajectories = dict(horizon=instance.horizon, segments=segments, instance_hash=trace['instance_hash'],
                        code_snapshot=trace['code_snapshot'], plan_hash=trace['plan_hash'], trace_hash=digest(trace))
    report = dict(status=receipt['status'], executable=False, geometry_validated=False, diagnostics=diagnostics)
    export_spatial(instance, trajectories, trace, report, out, terminal_poses=terminal_poses,
                   observed_intervals=observed_intervals, recorded_turn_arcs=recorded_turn_arcs)


def export_run(receipt,out,*,instance=None):
    from fms.orchestration.state import atomic_json
    from fms.orchestration.publication import RunOutput, claim_output
    run_output = out if isinstance(out, RunOutput) else claim_output(out)
    out = run_output.path
    bundle = receipt.get('bundle')
    source_instance = instance
    if bundle is not None:
        from fms.validation.perturbations import verify_execution
        if source_instance is None:
            source_instance = Instance.model_validate(bundle['instance'])
        report = verify_execution(source_instance, bundle)
        if (receipt.get('executable', False) != report['executable'] or report != bundle['report']
                or receipt['actual_trace']['events'] != bundle['trace']['events']):
            raise ValueError('execution changed before publication: ' + str(report['diagnostics']))
        if report['executable'] and receipt['actual_trace'] != bundle['trace']:
            raise ValueError('execution changed before publication: actual trace differs')
    elif receipt.get('executable'):
        raise ValueError('executable receipt lacks its execution bundle')
    verified = None
    if 'checkpoint' in receipt:
        from fms.validation.perturbations import verify_checkpoint
        checkpoint = receipt['checkpoint']
        # Legacy callers may export a diagnostic-only receipt without an
        # instance. Restoration always authenticates that recorded candidate.
        name = 'checkpoint.json'
        if source_instance is not None:
            verified = verify_checkpoint(source_instance, checkpoint, include_geometry=not receipt.get('executable'))
            if not verified['valid']:
                name = 'rejected_checkpoint.json'
        atomic_json(out/name, checkpoint, compact=True)
    for name,key in [('actual_trace','actual_trace'),('metrics','metrics'),('replay_report','safe_stop_report')]:
        if key in receipt:atomic_json(out/(name+'.json'),receipt[key],compact=True)
    for name in ['observations','commands','acknowledgements','replans','safe_stops','retries']:
        (out/(name+'.jsonl')).write_text(''.join(__import__('json').dumps(r,sort_keys=True)+'\n' for r in receipt.get(name,[])))
    if 'bundle' in receipt:
        bundle=receipt['bundle'];atomic_json(out/'perturbation_bundle.json',bundle,compact=True)
        for key in ['plan','trajectories','report']:atomic_json(out/(key+'.json'),bundle[key],compact=True)
    else:
        bundle = None
    if bundle is not None and (bundle['report']['executable'] or instance is None or 'actual_trace' not in receipt):
        from fms.visualization.spatial import export_spatial
        export_spatial(Instance.model_validate(bundle['instance']),bundle['trajectories'],bundle['trace'],bundle['report'],out)
    elif instance is not None and 'actual_trace' in receipt:
        _export_interrupted(instance, receipt, out, verified)
    atomic_json(out/'receipt.json',receipt,compact=True)
    return str(out/'receipt.json')


def expected_matrix(config):
    maps = [config.instance, *config.incompatible_instances]
    profiles = [p.name for p in config.profiles]
    if len(set(maps)) != len(maps):
        raise ValueError('portability scenario paths must be distinct')
    matrix = config.expectations or ({p: {config.instance:'executable'} for p in profiles} if len(maps)==1 else {})
    if set(matrix) != set(profiles) or any(set(values) != set(maps) for values in matrix.values()):
        raise ValueError('declare exactly one expectation for each profile and scenario')
    return matrix


def assess_expectation(instance, receipt, expectation):
    from fms.routing.geometry import segment_free
    blocked = [v.id for v in instance.vehicles if not segment_free(instance,v,v.initial_position,v.initial_position)]
    status = receipt['status']
    timed_out = status in {'TIMEOUT','BUDGET_EXHAUSTED'} or any(s.get('reason')=='TIMEOUT' for s in receipt.get('safe_stops',[]))
    cp = receipt.get('checkpoint',{})
    if timed_out:
        observed = 'inconclusive'
    elif receipt.get('executable') and status in {'OPTIMAL','FEASIBLE'}:
        observed = 'executable'
    elif (blocked and status=='SAFE_STOP_FAILED' and cp.get('timestamp')==0
          and cp.get('trace',{}).get('events')==[] and receipt.get('safe_stop_report',{}).get('valid') is False):
        observed = 'initial_geometry_rejection'
    elif status in {'UNKNOWN','SAFE_STOP','STALLED_ENGINE'}:
        observed = 'inconclusive'
    else:
        observed = 'other_failure'
    verdict = 'matched' if observed==expectation else 'inconclusive' if observed=='inconclusive' else 'contradiction'
    return dict(expectation=expectation,observed=observed,verdict=verdict,blocked_initial_vehicles=blocked)


def portability_verdict(rows):
    verdicts = {r['assessment']['verdict'] for r in rows}
    if 'contradiction' in verdicts:
        return 'PORTABILITY_CONTRADICTION'
    return 'SIMULATED_PORTABILITY_COMPLETED' if verdicts=={'matched'} else 'PORTABILITY_INCOMPLETE'


def compare(config,out,*,root=None,code_snapshot=None):
    from fms.simulation.controller import run
    from fms.routing.graph import build_graph,clear_cache
    from fms.orchestration.state import atomic_json
    config=PortabilityConfig.model_validate(config);root=Path(root or Path.cwd());out=Path(out)
    if out.exists() and any(out.iterdir()):raise ValueError('portability output must be empty; prior evidence is retained')
    out.mkdir(parents=True,exist_ok=True)
    names=[p.name for p in config.profiles]
    if len(set(names))!=len(names) or len(set(config.seeds))!=len(config.seeds) or any(s<0 for s in config.seeds):raise ValueError('profile names/seeds must be unique and seeds nonnegative')
    if len({digest(p.profile) for p in config.profiles})!=len(config.profiles):raise ValueError('profiles must differ')
    matrix = expected_matrix(config)
    rows=[]
    for index,case in enumerate(config.profiles):
        for scenario,path in enumerate([config.instance]+config.incompatible_instances):
            instance=apply_profile(load_instance(root/path),case.profile)
            graphs={v.id:build_graph(instance,v,use_cache=False) for v in instance.vehicles}
            for seed in config.seeds:
                cfg=config.perturbations.model_copy(update={'seed':seed})
                clear_cache()
                result=run(instance,cfg,max_seconds=config.max_seconds,code_snapshot=code_snapshot)
                folder=out/f'profile-{index}'/f'scenario-{scenario}'/f'seed-{seed}'
                evidence=export_run(result,folder,instance=instance)
                rows.append(dict(profile=case.name,profile_data=case.profile.model_dump(mode='json'),scenario=path,seed=seed,
                    status=result['status'],executable=result.get('executable',False),metrics=result.get('metrics'),
                    instance_hash=instance.content_hash(),config_hash=digest(cfg),graph_keys={v:g['cache_key'] for v,g in graphs.items()},
                    graph_statuses={v:g['status'] for v,g in graphs.items()},evidence=evidence,
                    expected_compatible=matrix[case.name][path]=='executable',assessment=assess_expectation(instance,result,matrix[case.name][path]),diagnostics=result.get('diagnostics',[])))
                atomic_json(out/'rows.json',rows)
    report=dict(status=portability_verdict(rows),
        simulated=True,hardware_validated=False,rows=rows,config=config.model_dump(mode='json'),
        scope='same serial residual controller and adapters; regenerated finite disk graphs, speed and turn timing; hypothetical profiles, no hardware certification')
    atomic_json(out/'portability_report.json',report)
    return report
