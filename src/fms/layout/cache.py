"""Versioned content-addressed evidence; positive hits are independently replayed."""
import hashlib
import json
from pathlib import Path
from fms.domain.spatial_solution import SpatialSolution
from fms.domain.spatial import Trajectories
from fms.domain.trace import SimulationTrace
from fms.simulation.spacetime_replay import reproduce_executable_bundle
from fms.visualization.metrics import bundle_metrics
from fms.orchestration.state import atomic_json

VERSION='layout-evaluator-v1'


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def cache_key(instance,config,code_snapshot):
    return digest(dict(version=VERSION,instance=instance.model_dump(),config=config.model_dump(),code_snapshot=code_snapshot))


def save(cache_dir,key,payload):
    atomic_json(Path(cache_dir)/(key+'.json'),dict(version=VERSION,key=key,payload_hash=digest(payload),payload=payload))


def load(cache_dir,key,instance,code_snapshot,*,expected_method=None):
    path=Path(cache_dir)/(key+'.json')
    if not path.exists():return None
    try:
        envelope=json.loads(path.read_text())
        if not isinstance(envelope,dict):return None
        payload=envelope['payload']
        if not isinstance(payload,dict) or not isinstance(payload.get('receipt'),dict):return None
        if envelope['version']!=VERSION or envelope['key']!=key or envelope['payload_hash']!=digest(payload):return None
        evidence=payload['receipt']['evidence']
        if not isinstance(evidence,dict) or set(evidence)!={'plan','bundle','metrics'}:return None
        artifacts={}
        for name,record in evidence.items():
            if not isinstance(record,dict):return None
            artifact=Path(cache_dir)/'evidence'/key/(name+'.json')
            if Path(record['path']).resolve()!=artifact.resolve():return None
            if hashlib.sha256(artifact.read_bytes()).hexdigest()!=record['sha256']:return None
            artifacts[name]=json.loads(artifact.read_text())
        bundle=payload['bundle']
        if not isinstance(bundle,dict):return None
        if any(not isinstance(bundle.get(name),dict) for name in ('instance','plan','trace','trajectories','report')):return None
        plan=SpatialSolution.model_validate(bundle['plan'])
        if expected_method is not None and plan.method != expected_method:
            return None
        SimulationTrace.model_validate(bundle['trace'])
        Trajectories.model_validate(bundle['trajectories'])
        if artifacts['bundle']!=bundle or artifacts['plan']!=bundle['plan']:return None
        if plan.instance_hash!=instance.content_hash() or plan.code_snapshot!=code_snapshot:return None
        if bundle['instance']!=instance.model_dump():return None
        # Check identities and regenerate the trace in one pass regardless of
        # saved flags. The replay must use the requested code snapshot.
        if bundle['trace'].get('code_snapshot') != code_snapshot:return None
        regenerated = reproduce_executable_bundle(bundle)
        metrics=bundle_metrics(regenerated)
        if artifacts['metrics']!=metrics:return None
        if metrics['makespan']!=plan.objective or metrics['loaded_movement']+metrics['empty_movement']!=plan.movement_objective:return None
        return dict(plan=plan,bundle=dict(instance=instance.model_dump(),**regenerated),metrics=metrics,original=payload.get('receipt',{}))
    # A cache is an optional, untrusted JSON input. Legacy validators may raise
    # shape errors from nested values; reject that entry without swallowing any
    # solver failure (solving happens outside this boundary).
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,OverflowError,OSError):return None
