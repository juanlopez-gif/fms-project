"""P17-T09a2 (P17-T06c-NF2): solve_residual does not propagate OR-Tools' internal IndexError
(raw_hash_map<>::at) on the captured residual call of expanded_d05 delay_high seed 1 S3_event.

The call runs in a child interpreter: pytest's ``pythonpath = ["src"]`` puts this tree's ``src`` before
``PYTHONPATH`` in-process, so only a child honours a ``PYTHONPATH`` that points at another ``src`` (the
contract's check against the base sources). Without ``PYTHONPATH`` the child imports the same ``fms`` as pytest."""
import json
import os
import subprocess
import sys
from pathlib import Path

import fms

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = 'tests/fixtures/p17_t09a2/residual_case.json.gz'

CHILD = r"""
import gzip, json, sys
import fms
from fms.cli import load_instance
from fms.scheduling.residual import prefix, solve_residual
case = json.loads(gzip.decompress(open(sys.argv[1], 'rb').read()))
assert case['instance'] == 'instances/demo/expanded_d05.yaml'
instance = load_instance(case['instance'])
# Same defaults as fms.simulation.reoptimization (max_deterministic_time=10.0, seed 0).
out = solve_residual(instance, case['plan'], case['events'], case['tick'])
started, ended = prefix(case['events'], case['tick'])
kept = None
if out['plan'] is not None:
    actions = {a['id']: a for a in out['plan']['actions']}
    rows = {r['id']: r for r in out['plan']['vehicle_timeline']}
    got = {i: actions.get(i) or rows[i] for i in out['fixed']['completed']}
    kept = all((g['start'], g['end']) == (started[i], ended[i]) for i, g in got.items())
print(json.dumps(dict(fms=fms.__file__, status=out['status'], has_plan=out['plan'] is not None,
                      diagnostics=out['diagnostics'], completed=len(out['fixed']['completed']), kept=kept)))
"""


def test_residual_call_that_raised_indexerror_returns_an_honest_status():
    own = str(Path(fms.__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (os.environ.get('PYTHONPATH'), own) if p))
    proc = subprocess.run([sys.executable, '-c', CHILD, FIXTURE], cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=110)
    assert proc.returncode == 0, proc.stderr[-3000:]
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert out['status'] in ('OPTIMAL', 'FEASIBLE', 'UNKNOWN', 'INFEASIBLE', 'MODEL_INVALID')
    assert out['completed'] > 0
    if out['status'] in ('OPTIMAL', 'FEASIBLE'):
        assert out['has_plan'] and out['kept'] is True
    else:
        assert not out['has_plan'] and out['diagnostics']
