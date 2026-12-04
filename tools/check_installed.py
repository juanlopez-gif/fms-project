"""Smoke-test an installed wheel from independent data directories and retain a portable receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import fms
from fms.orchestration.snapshot import build_snapshot, snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('--expect', help='expected source snapshot of the installed wheel')
    args = parser.parse_args()
    project, work = args.project.resolve(), args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    package = Path(fms.__file__).resolve()
    if not package.is_relative_to(Path(sys.prefix).resolve()) or package.is_relative_to(project/'src'):
        raise RuntimeError('package did not load from the installed environment')
    identity = build_snapshot()
    if identity != (args.expect or snapshot(project)):
        raise RuntimeError('installed wheel differs from expected source')
    env = {k:v for k,v in os.environ.items() if k != 'PYTHONPATH'}
    def cli(cwd, *args):
        output = subprocess.check_output([sys.executable,'-I','-m','fms.cli',*map(str,args)],cwd=cwd,env=env)
        return json.loads(output)
    results = []
    for name in ('first','second'):
        directory = work/name
        directory.mkdir()
        probe = cli(directory,'snapshot')
        if probe['code_snapshot'] != identity or probe['data_project_snapshot'] != hashlib.sha256(b'').hexdigest():
            raise RuntimeError('empty data directory changed wheel identity')
        output = work/(name+'-solve')
        instance = project/'instances/tiny/p1_alternatives.yaml'
        result = cli(directory,'solve','--profile','processing','--instance',instance,'--out',output)
        plan = json.loads((output/'plan.json').read_bytes())
        verified = cli(directory,'verify','--instance',instance,'--plan',output/'plan.json')
        if (plan['code_snapshot'] != identity or result['code_snapshot'] != identity or plan['objective']!=5
                or plan['status']!='OPTIMAL' or not verified['valid']):
            raise RuntimeError('independent processing optimum or identity differs')
        results.append(dict(directory=name,objective=5,verified=True))
    replay = cli(work/'second','spatial-replay','--instance',project/'instances/tiny/p5_spatial.yaml',
                 '--plan',project/'instances/regression/p5_spatial_plan.json','--out',work/'spatial')
    if not replay['executable']:
        raise RuntimeError('installed spatial replay failed')
    print(json.dumps(dict(code_snapshot=identity,installed_module=package.relative_to(sys.prefix).as_posix(),
                          controls=results,spatial_executable=True),indent=2))


if __name__ == '__main__':
    main()
