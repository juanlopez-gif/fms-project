"""Freeze archived plans and controlled recorded replays without invoking a solver."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance, load_instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.controller import run
from fms.simulation.spacetime_replay import validate_bundle
from fms.validation.perturbations import verify_checkpoint, verify_execution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.root.resolve()
    code = snapshot(root)
    campaign = root / "artifacts/parallel_planner_upgrade/worktree/artifacts"
    previous_audit = root / "artifacts/concurrency_detour_audit/implementer/experiments"
    cases = [
        ("short_lot", campaign / "candidate8/static_parallel/bundle.json", 16, 14, 14),
        ("cell", campaign / "candidate8/cell_parallel_180/bundle.json", 2000, 155, 173),
        ("expanded", campaign / "warm_candidate8/expanded/bundle.json", 2000, 271, 279),
        ("joint_parking", previous_audit / "e1_reference_v1/bundle.json", 100, 38, 46),
    ]
    entries = {}
    for name, source, horizon, makespan, active_end in cases:
        raw = source.read_bytes()
        bundle = json.loads(raw)
        validate_bundle(bundle)
        assert bundle["report"]["executable"]
        case_path = args.out / f"{name}.json"
        case_path.write_bytes(raw)
        entries[name] = dict(kind="bundle", source=str(source), path=str(case_path),
                             horizon=horizon, makespan=makespan, operational_end=active_end,
                             visual_end=active_end, complete=True, seconds_per_tick=1,
                             sha256=sha256(raw).hexdigest())
    fixture = load_instance(root / "instances/perturbations/portable_cell.json")
    own = fixture.model_dump()
    own["instance_id"] += "-quarter-tick"
    own["time_unit"]["seconds_per_tick"] = 0.25
    own["jobs"][0]["release"] = 1.5
    quarter = Instance.model_validate(own)
    recordings = [
        ("failure", fixture, {"fail_action_type": "PROCESS"}, 100000, "SAFE_STOP", None, 7),
        ("no_activity", fixture, {}, 0, "TIMEOUT", None, 0),
        ("quarter_tick", quarter, {}, 100000, "FEASIBLE", 54, 54),
    ]
    for name, instance, fault, max_events, status, makespan, end in recordings:
        result = run(instance, fault, max_events=max_events, code_snapshot=code)
        assert result["status"] == status and result["solver_runtime"] == 0
        complete = result["executable"]
        if complete:
            assert verify_execution(instance, result["bundle"])["executable"]
            assert result["objective"] == makespan
        else:
            assert verify_checkpoint(instance, result["checkpoint"])["valid"]
            assert end == result["checkpoint"]["timestamp"]
        case_path = args.out / f"{name}.json"
        atomic_json(case_path, dict(instance=instance.model_dump(), receipt=result))
        entries[name] = dict(kind="controller", source=str(root / "instances/perturbations/portable_cell.json"),
                             path=str(case_path), horizon=instance.horizon, makespan=makespan,
                             operational_end=end if complete else None, visual_end=end, complete=complete,
                             status=status, seconds_per_tick=instance.time_unit.seconds_per_tick,
                             sha256=sha256(case_path.read_bytes()).hexdigest())
    atomic_json(args.out / "manifest.json", dict(source_snapshot=code, cases=entries))
    print(json.dumps({name: (entry["horizon"], entry["makespan"], entry["visual_end"])
                      for name, entry in entries.items()}))


if __name__ == "__main__":
    main()
