"""Exercise the mission profile, replay and makespan certificate via the project CLI."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from fms.orchestration.state import atomic_json

from measure_missions import analyse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONDONTWRITEBYTECODE="1")
    commands = {}

    def cli(label, *argv):
        command = [sys.executable, "-m", "fms.cli", "--root", str(root), *map(str, argv)]
        result = subprocess.run(command, cwd=root, env=environment, capture_output=True, text=True)
        (args.out / f"{label}.log").write_text(result.stdout + result.stderr)
        commands[label] = dict(argv=command, exit_code=result.returncode)
        if result.returncode != 0:
            raise RuntimeError(f"{label} exited {result.returncode}, see {args.out / f'{label}.log'}")
        return json.loads(result.stdout)

    code = cli("snapshot", "snapshot")["snapshot"]
    assert code == args.snapshot
    source = subprocess.check_output([sys.executable, "-c", "from fms import cli; print(cli.__file__)"],
                                     cwd=root, env=environment, text=True).strip()
    assert Path(source).resolve() == root / "src/fms/cli.py"
    cases = {}
    for name, interleavings, changes in (("interleaving", 1, 0), ("handoff", 0, 1),
                                        ("interleaving_detour", 1, 0)):
        path = root / "instances" / "tiny" / f"mission_{name}.json"
        directory = args.out / name
        run = cli(f"{name}_solve", "solve", "--profile", "spatial-missions", "--instance", path,
                  "--routing-seconds", "12", "--max-iterations", "10", "--out", directory)
        assert run["executable"] and run["profile"] == "FLEET_SPATIAL"
        plan_path = directory / "plan.json"
        assert cli(f"{name}_verify", "verify", "--instance", path, "--plan", plan_path)["valid"]
        result = cli(f"{name}_certify", "certify-missions", "--instance", path, "--plan", plan_path,
                     "--solver-seconds", "0", "--out", directory / "ordered_certificate.json")
        bundle = json.loads((directory / "spatial_bundle.json").read_text())
        measured = analyse(bundle)
        assert measured["executable"] and len(measured["interleavings"]) >= interleavings
        assert len(measured["handoffs"]) >= changes
        assert (directory / "gantt.svg").is_file() and (directory / "animation.html").is_file()
        cases[name] = dict(objective=run["objective"], movement=run["movement_objective"],
                           plan_sha256=sha256(plan_path.read_bytes()).hexdigest(), certification=result,
                           interleavings=len(measured["interleavings"]), handoffs=len(measured["handoffs"]))
    summary = dict(snapshot=code, root=str(root), loaded_cli=source, commands=commands, cases=cases)
    atomic_json(args.out / "verification.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
