"""Compare both exact CP model protos while preserving the prior solve receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import ortools
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import build_model
from fms.simulation.spacetime_replay import validate_bundle


def read(path):
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def no_search(*args, **kwargs):
    raise AssertionError('the equivalence check does not invoke a solver')


def fingerprint(case):
    cp_model.CpSolver.solve=no_search
    instance=Instance.model_validate(read(case/'instance.json'))
    source_graphs=read(case/'graphs.json')
    regenerated={v.id:build_graph(instance,v) for v in instance.vehicles}
    assert source_graphs==regenerated, 'finite graph input has changed'
    model=build_model(instance,source_graphs,max_build_seconds=25)
    primary=sha(model.model.proto.SerializeToString(deterministic=True))
    bundle=read(case/'bundle.json')
    primary_result,secondary_result=bundle['plan']['optimization_passes']
    assert primary_result['status']=='OPTIMAL'
    assert primary_result['objective']==primary_result['best_bound']
    # Follow the exact conditional construction in spacetime_model.solve.
    model.model.add(model.makespan==primary_result['objective'])
    model.model.minimize(model.spatial['movement'])
    secondary=sha(model.model.proto.SerializeToString(deterministic=True))
    validate_bundle(bundle)
    return dict(
        instance_hash=instance.content_hash(), graph_file_sha256=sha((case/'graphs.json').read_bytes()),
        plan_file_sha256=sha((case/'plan.json').read_bytes()),
        bundle_file_sha256=sha((case/'bundle.json').read_bytes()),
        primary_proto_sha256=primary, secondary_proto_sha256=secondary,
        solver=ortools.__version__, solver_config=instance.solver_config.model_dump(),
        primary_result=primary_result, secondary_result=secondary_result,
        historical_witness_replayed=True, new_solver_calls=0,
    )


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',type=Path,required=True)
    parser.add_argument('--old-python',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--fingerprint',action='store_true')
    args=parser.parse_args()
    current=fingerprint(args.case)
    if args.fingerprint:
        print(json.dumps(current))
        return
    if args.old_python is None or args.out is None:
        parser.error('old-python and out are required for a comparison')
    old=json.loads(subprocess.check_output(
        [str(args.old_python),str(Path(__file__).absolute()),'--case',str(args.case),'--fingerprint'],
        env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'},text=True,
    ))
    assert old==current, 'a model, solver parameter, or validated witness has changed'
    source_receipt=args.case.parents[3]/'receipts'/f'{args.case.parent.name}_e1_joint.json'
    receipt=read(source_receipt)
    assert receipt['exit_code']==0 and receipt['solver_usage']['measured_seconds']>0
    historical=read(args.case/'plan.json')['code_snapshot']
    assert receipt['snapshot']==historical
    assert receipt['output_artifacts'][str((args.case/'plan.json').relative_to(args.case.parents[2]))]==current['plan_file_sha256']
    args.out.mkdir(parents=True,exist_ok=False)
    report=dict(equivalent=True,current_snapshot=snapshot(Path.cwd()),
                measured_snapshot=historical,source_receipt_id=receipt['id'],
                source_receipt_sha256=sha(source_receipt.read_bytes()),fingerprints=current,
                source_case=str(args.case),note='Proof refers to the identical mathematical models and preserved historical solve.')
    atomic_json(args.out/'equivalence.json',report)
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
