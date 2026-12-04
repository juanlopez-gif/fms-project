"""Materialize the precommitted independent evaluation partition without solving it."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.layout.candidates import scenario_identity
from fms.orchestration.state import atomic_json

BASE = Path(__file__).absolute().parent
WORK = BASE/'worktree'
CONTRACT = BASE/'architecture/experiment_contract.json'


def index(items, count):
    encoded = json.dumps(items, separators=(',',':'), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).digest()[0] % count


def transform(base, physical_base_name, seed):
    data=base.model_dump(mode='json')
    data['instance_id']+=f'-evaluation-{seed}'
    delta=Fraction(str(base.time_unit.seconds_per_tick))
    factors=(Fraction(3,4),Fraction(1),Fraction(5,4),Fraction(3,2))
    for job in data['jobs']:
        key=[seed,physical_base_name,job['id']]
        job['release']=float(Fraction(str(job['release'])) + index(key+['release'],7)*delta)
        for operation in job['operations']:
            for alternative in operation['alternatives']:
                factor=factors[index(key+[operation['id'],alternative['machine_id'],'duration'],4)]
                alternative['duration']=float(Fraction(str(alternative['duration']))*factor)
    return Instance.model_validate(data)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--fallback',action='store_true')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    contract=json.loads(CONTRACT.read_text())
    heldout=contract['heldout_precommitment']
    seeds=heldout['fallback_seeds'] if args.fallback else heldout['seeds']
    checkpoint=json.loads((BASE/'checkpoint.json').read_text())
    rows=[]
    for relative in heldout['new_original_geometries']:
        path=WORK/relative
        base=load_instance(path)
        for seed in seeds:
            instance=transform(base,path.stem,seed)
            assert scenario_identity(instance)!=scenario_identity(base)
            name=f'{path.stem}_{seed}'
            target=args.out/f'{name}.json'
            atomic_json(target,instance.model_dump(mode='json'))
            rows.append(dict(case=name,path=str(target.absolute()),seed=seed,
                             base_instance_hash=base.content_hash(),instance_hash=instance.content_hash(),
                             sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                             physical_identity=scenario_identity(instance)))
    assert len({row['physical_identity'] for row in rows})==len(rows)
    atomic_json(args.out/'precommit.json',dict(snapshot=checkpoint['candidate_snapshot'],
        contract_sha256=hashlib.sha256(CONTRACT.read_bytes()).hexdigest(),
        generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        cases=rows,solver_seconds_per_call=5.0,planning_wall_seconds_per_method=60.0,
        max_iterations=6,profiles=['serial','parallel'],opened_fallback=args.fallback))


if __name__=='__main__':
    main()
