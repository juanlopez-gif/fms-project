"""Exercise the integrated project and compare its replay with frozen evidence."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    state = read(base / "checkpoint.json")
    integration = read(base / "integration_receipt.json")
    root, out = args.root.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    assert integration["status"] == "integrated"
    assert state["integration_snapshot"] == integration["snapshot"]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    checks = {}

    def cli(name, *argv):
        command = [sys.executable, "-m", "fms.cli", "--root", str(root), *map(str, argv)]
        result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
        log = out / f"{name}.json"
        log.write_text(result.stdout)
        if result.stderr:
            (out / f"{name}.stderr.txt").write_text(result.stderr)
        result.check_returncode()
        checks[name] = {"argv": command, "exit_code": result.returncode, "result": log.name}
        return read(log)

    loaded = subprocess.check_output(
        [sys.executable, "-c", "from fms import cli; print(cli.__file__)"], cwd=root, env=env, text=True,
    ).strip()
    assert Path(loaded).resolve() == root / "src/fms/cli.py"
    assert cli("snapshot", "snapshot")["snapshot"] == integration["snapshot"]
    protected = state["protected_files"]
    assert all(sha256((root / path).read_bytes()).hexdigest() == digest
               for path, digest in protected.items())
    artifacts = base / "worktree/artifacts"
    fresh_instance = root / "instances/tiny/parallel_two_jobs.json"
    fresh_out = out / "fresh"
    cli("fresh_solve", "solve", "--profile", "spatial-parallel", "--instance", fresh_instance,
        "--routing-seconds", "6", "--max-iterations", "3", "--out", fresh_out)
    assert read(fresh_out / "spatial_report.json")["executable"]
    assert cli("fresh_verify", "verify", "--instance", fresh_instance,
               "--plan", fresh_out / "plan.json")["valid"]
    replays = {}
    for name, relative in (("cell", "candidate8/cell_parallel_180"),
                           ("expanded", "warm_candidate8/expanded"),
                           ("static_detour", "candidate8/static_parallel")):
        original = read(artifacts / relative / "bundle.json")
        instance = out / f"{name}_instance.json"
        instance.write_text(json.dumps(original["instance"]) + "\n")
        plan, destination = artifacts / relative / "plan.json", out / name
        assert cli(f"{name}_verify", "verify", "--instance", instance, "--plan", plan)["valid"]
        assert cli(f"{name}_replay", "spatial-replay", "--instance", instance, "--plan", plan,
                   "--out", destination)["executable"]
        replay = read(destination / "spatial_bundle.json")
        assert replay["trace"] == original["trace"]
        assert replay["trajectories"] == original["trajectories"]
        assert replay["report"]["trace_hash"] == original["report"]["trace_hash"]
        replays[name] = {"plan_hash": replay["report"]["plan_hash"],
                         "trace_hash": replay["report"]["trace_hash"]}
    assert all(sha256((root / path).read_bytes()).hexdigest() == digest
               for path, digest in protected.items())
    proof = {"snapshot": integration["snapshot"], "loaded_cli": loaded,
             "protected_files": protected, "commands": checks, "matching_replays": replays}
    (out / "verification.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"snapshot": proof["snapshot"], "checks": list(checks), "replays": replays}))


if __name__ == "__main__":
    main()
