"""Record bounded checks for the isolated animation and mission certification work."""

import argparse
import json
import os
from pathlib import Path
import time

from fms.orchestration.schemas import Budget
from fms.orchestration.solver_budget import ENV
from fms.orchestration.state import atomic_json, locked
from fms.orchestration.supervisor import Supervisor


BASE = Path(__file__).resolve().parent
LANES = ("animation", "prototypes", "bounds", "demos", "layouts", "independent")
INDEPENDENT = {"math_verifier", "simulation_verifier", "final_auditor"}


def ledger(name, limit):
    path = BASE / "ledgers" / f"{name}.json"
    if not path.is_file():
        atomic_json(path, dict(schema_version="1", limit_seconds=float(limit), legacy_charge_seconds=0.0,
                               measured_seconds=0.0, leases={}, denied_calls=0))
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True)
    parser.add_argument("--lane", choices=LANES, required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--timeout", type=float, required=True)
    parser.add_argument("--tree", choices=("worktree", "mission_worktree", "bounds_worktree", "mission_scale_worktree",
                                           "mission_next_worktree", "mission_tiny_worktree", "mission_release_worktree"),
                        default="worktree")
    parser.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    if not argv or Path(args.receipt).name != args.receipt or args.timeout <= 0:
        parser.error("a unique bare receipt name, positive timeout and explicit child command are required")
    destination = BASE / "receipts" / (args.receipt + ".json")
    with locked(BASE / "check_window"):
        state = json.loads((BASE / "checkpoint.json").read_text())
        if destination.exists():
            parser.error("receipt already exists")
        block = "animation" if args.lane == "animation" else "certification"
        budget = state[block]
        owner = state.get("exclusive_solver_owner")
        if block == "animation":
            owner = budget.get("exclusive_check_owner") or owner or "/root"
        if owner != args.session:
            parser.error("the session does not own the check window")
        sessions = [row for row in state["sessions"] if row["session"] == args.session and row["block"] == block
                    and row.get("tree", "worktree") == args.tree]
        if not sessions:
            parser.error("register the operator in this block and checkout before running a check")
        remaining = budget["max_wall_time"] - (time.time() - budget["started_at"])
        if remaining <= 0 or budget["agent_calls"] > budget["max_agent_calls"]:
            parser.error("authorized block budget exhausted")
        if block == "animation":
            paths = [ledger("animation", 0)]
        else:
            independent = sessions[-1]["role"] in INDEPENDENT
            if independent != (args.lane == "independent"):
                parser.error("independent checks and candidate development have separate lanes")
            paths = [ledger("certification", budget["max_solver_seconds"]),
                     ledger(args.lane, budget["allocation"][args.lane])]
            if not independent:
                paths.append(ledger("certification_development", budget["max_solver_seconds"] - budget["allocation"]["independent"]))
        os.environ[ENV] = json.dumps(paths)
        supervisor = Supervisor(Path(state[args.tree]), Budget(
            max_wall_time=state["certification"]["max_wall_time"],
            max_agent_calls=state["animation"]["max_agent_calls"] + state["certification"]["max_agent_calls"],
            max_solver_seconds=state["certification"]["max_solver_seconds"], monetary_limit=0,
        ))
        supervisor.initialize()
        result = supervisor.run_check(argv, args.session, timeout=min(remaining, args.timeout))
        atomic_json(destination, result)
    print(json.dumps(result, indent=2))
    return result["exit_code"] or 0


if __name__ == "__main__":
    raise SystemExit(main())
