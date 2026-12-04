"""Run a check in the isolated upgrade tree using its own persistent supervisor."""
import argparse
import json
import os
from pathlib import Path
import time

from fms.orchestration.schemas import Budget
from fms.orchestration.solver_budget import ENV
from fms.orchestration.state import atomic_json, locked
from fms.orchestration.supervisor import Supervisor

BASE = Path(__file__).absolute().parent
TREES = {'main': 'worktree', 'bounds': 'bounds-worktree',
         'perf': 'perf-worktree', 'layout': 'layout-worktree'}
INDEPENDENT = {'math_verifier', 'simulation_verifier', 'final_auditor', 'independent_evaluator'}
DEVELOPMENT_LANES = {'development', 'quality_and_bounds', 'comparisons_and_layout'}
INDEPENDENT_LANES = {'independent_round1', 'independent_round2',
                     'independent_final_reproduction_and_evaluation'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    parser.add_argument('--timeout', type=float, required=True)
    parser.add_argument('--receipt', required=True)
    parser.add_argument('--lane', required=True, choices=sorted(DEVELOPMENT_LANES | INDEPENDENT_LANES))
    parser.add_argument('--tree', choices=sorted(TREES), default='main')
    parser.add_argument('argv', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    argv = args.argv[1:] if args.argv and args.argv[0] == '--' else args.argv
    if not argv:
        parser.error('command argv is required after --')
    if Path(args.receipt).name != args.receipt:
        parser.error('receipt must be a bare file name')
    out = BASE / 'receipts' / (args.receipt + '.json')
    if out.exists():
        parser.error('receipt names are unique')
    state = json.loads((BASE/'checkpoint.json').read_text())
    decision_path = state.get('architecture_decision')
    if decision_path is None:
        parser.error('register the architecture and budget decision before running a check')
    sessions = [s for s in state['sessions'] if s['session'] == args.session]
    if not sessions:
        parser.error('register the actual session before running its commands')
    if state.get('exclusive_check_owner') != args.session:
        parser.error('the session does not own the exclusive check window')
    if sessions[-1].get('tree', 'main') != args.tree:
        parser.error('the checkout does not match the registered session')
    independent = sessions[-1]['role'] in INDEPENDENT
    if independent != (args.lane in INDEPENDENT_LANES):
        parser.error('lane must match the registered session role')
    if len(state['sessions']) > state['budget']['max_agent_calls']:
        parser.error('agent-call ceiling exceeded')
    remaining = state['budget']['max_wall_time'] - (time.time()-state['started_at'])
    if remaining <= 0:
        parser.error('authorized wall time exhausted')
    paths = [str(BASE/'solver_budget.json'), str(BASE/(args.lane+'_budget.json'))]
    if not independent:
        paths.append(str(BASE/'development_solver_budget.json'))
    if any(not Path(path).is_file() for path in paths):
        parser.error('solver ledger unavailable')
    os.environ[ENV] = json.dumps(paths)
    supervisor = Supervisor(BASE / TREES[args.tree], Budget(
        max_wall_time=state['budget']['max_wall_time'],
        max_solver_seconds=state['budget']['max_solver_seconds'],
        max_agent_calls=state['budget']['max_agent_calls'],
        monetary_limit=0,
    ))
    with locked(BASE / 'check_window'):
        if out.exists():
            parser.error('receipt names are unique')
        supervisor.initialize()
        receipt = supervisor.run_check(argv, args.session, timeout=min(args.timeout, remaining))
        out.parent.mkdir(exist_ok=True)
        atomic_json(out, receipt)
    print(json.dumps(receipt, indent=2))
    return receipt['exit_code'] or 0


if __name__ == '__main__':
    raise SystemExit(main())
