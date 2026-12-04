"""Revalidate original-demo sensitivity plans under a corrected verifier."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import verify_bundle
from fms.visualization.metrics import bundle_metrics


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    code = snapshot(Path.cwd())
    results = read(args.campaign)
    args.out.mkdir(parents=True,exist_ok=False)
    rows = []
    for row in results:
        result = row['result']
        source = Path(row['directory'])/'bundle.json'
        if not result or not result['executable']:
            continue
        raw = read(source)
        instance = Instance.model_validate(raw['instance'])
        assert instance.content_hash()==result['instance_hash']
        assert raw['plan']['code_snapshot']==result['source_snapshot']
        assert instance.solver_config.random_seed==row['seed'] and raw['report']['executable']
        verification = verify_bundle(instance,raw['plan'],code_snapshot=code)
        assert verification['report']['executable'], (row['case'],row['seed'],verification['report']['diagnostics'])
        metrics = bundle_metrics(verification)
        assert (metrics['makespan'],metrics['loaded_movement']+metrics['empty_movement'])==(
            result['objective'],result['movement'])
        assert verification['report']['plan_hash']==result['plan_hash']
        assert verification['trajectories']['segments']==raw['trajectories']['segments']
        out = args.out/f'{row["case"]}_{row["profile"]}_{row["seed"]}'
        atomic_json(out/'bundle.json',dict(instance=instance.model_dump(mode='json'),**verification))
        rows.append(dict(case=row['case'],seed=row['seed'],profile=row['profile'],
                         pair=[result['objective'],result['movement']],source= str(source),
                         source_receipt=row['receipt_id'],source_snapshot=result['source_snapshot'],
                         source_sha256=sha256(source.read_bytes()).hexdigest(),
                         validated_bundle=str(out/'bundle.json'),validated_snapshot=code,
                         validated_sha256=sha256((out/'bundle.json').read_bytes()).hexdigest()))
    summary = dict(scope='archived plans revalidated without rerunning the solver',
                   campaign=str(args.campaign),campaign_sha256=sha256(args.campaign.read_bytes()).hexdigest(),
                   snapshot=code,new_solver_calls=0,rows=rows)
    atomic_json(args.out/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
