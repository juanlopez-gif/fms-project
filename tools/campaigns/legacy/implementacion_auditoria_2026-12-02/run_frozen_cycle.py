"""Validate an actual interruption under the existing P10 task of the reviewed project copy."""
import argparse,json,os,runpy
from pathlib import Path
from fms.orchestration.codex_backend import CodexBackend
from fms.orchestration.runtime_cycle import run_cycle
from fms.orchestration.supervisor import Supervisor
p=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(); parser.add_argument('root',type=Path); parser.add_argument('--resume',action='store_true');args=parser.parse_args()
root=args.root.resolve();os.umask(0o077)
charge=runpy.run_path(str(p/'real_cycle.py'))['charge']
out=root/'artifacts/global/runtime'
res=run_cycle(Supervisor(root),'P10-final-automation-audit',out,resume=args.resume,interrupt_after_review=not args.resume,
              timeout=300,backend_factory=lambda:CodexBackend(on_launch=charge))
print(json.dumps(dict(status=res['status'],snapshot=res['snapshot'],stages=res['stage'],independent_sessions=len({r['session_id'] for r in res['results']}))))
if res['status']!='REAL_CYCLE_VERIFIED':raise SystemExit(4)
