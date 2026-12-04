"""Reproduce the independently measured C7 arc-direction witnesses."""
import argparse
import json
from pathlib import Path

from check_c6_regressions import read, visual_control
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    independent = read(args.archive/'summary_python.json')
    code = snapshot(Path.cwd())
    rows = {}
    for name in ('wrap_positive','wrap_negative','unwrapped_control'):
        archived = independent[name]
        tick = 2.0
        expected = archived['values'][str(tick)]['expected_yaw']
        rows[name] = visual_control(args.archive/name,args.out/name,code,tick,expected)
        rows[name]['expected_samples'] = {
            key: archived['values'][key]['expected_yaw']
            for key in ('0.0','2.0','4.0')
        }
    summary = dict(snapshot=code,visuals=rows)
    atomic_json(args.out/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
