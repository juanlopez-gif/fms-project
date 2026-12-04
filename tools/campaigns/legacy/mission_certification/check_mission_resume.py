"""Interrupt the real CLI after its checkpoint and resume without losing that plan."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

from fms.orchestration.state import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    command = [sys.executable, "-m", "fms.cli", "--root", str(Path.cwd())]
    args_to_solve = ["solve", "--instance", str(args.instance), "--profile", "spatial-missions"]
    first = args.out / "interrupted"
    first_argv = command + args_to_solve + ["--warm-start", str(args.seed), "--routing-seconds", "30",
                                            "--max-iterations", "30", "--out", str(first)]
    with (args.out / "interrupted.log").open("w") as stream:
        work = subprocess.Popen(first_argv, stdout=stream, stderr=subprocess.STDOUT, text=True)
        try:
            checkpoint = first / "incumbent.json"
            limit = time.monotonic() + 10
            while not checkpoint.is_file() and work.poll() is None and time.monotonic() < limit:
                time.sleep(0.02)
            if not checkpoint.is_file() or work.poll() is not None:
                raise RuntimeError("the CLI did not publish a running incumbent checkpoint")
            work.terminate()
            try:
                work.wait(timeout=4)
            except subprocess.TimeoutExpired:
                work.kill()
                work.wait(timeout=4)
        finally:
            if work.poll() is None:
                work.kill()
                work.wait(timeout=4)
    assert work.returncode < 0, work.returncode
    published = checkpoint.read_bytes()
    resilient = args.out / "resumed"
    second_argv = command + args_to_solve + ["--warm-start", str(checkpoint), "--routing-seconds", "0",
                                             "--max-iterations", "1", "--out", str(resilient)]
    with (args.out / "resumed.log").open("w") as stream:
        subprocess.run(second_argv, stdout=stream, stderr=subprocess.STDOUT, text=True, check=True)
    saved = json.loads(published)
    plan = json.loads((resilient / "plan.json").read_text())
    assert all(plan[k] == saved[k] for k in ("objective", "movement_objective", "actions", "trajectories", "instance_hash"))
    assert json.loads((resilient / "spatial_report.json").read_text())["executable"]
    result = dict(interrupted_argv=first_argv, interrupted_exit_code=work.returncode,
                  checkpoint_sha256=sha256(published).hexdigest(), resumed_argv=second_argv,
                  objective=plan["objective"], movement=plan["movement_objective"], executable=True)
    atomic_json(args.out / "result.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
