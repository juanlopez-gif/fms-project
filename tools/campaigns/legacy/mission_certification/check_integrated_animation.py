"""Verify the useful playback interval through the integrated project CLI."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from fms.orchestration.state import atomic_json


def decode_page(path):
    marker = '<script id="fms-data" type="application/json">'
    return json.loads(path.read_text().split(marker, 1)[1].split('</script>', 1)[0])


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.root.resolve()
    state = json.loads((Path(__file__).resolve().parent / "checkpoint.json").read_text())
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(root / "src"))
    commands = {}

    def cli(label, expected, *parts):
        command = [sys.executable, "-m", "fms.cli", "--root", str(root), *map(str, parts)]
        child = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
        (args.out / f"{label}_output.txt").write_text(child.stdout + child.stderr)
        assert child.returncode == expected, (command, child.returncode, child.stderr)
        commands[label] = dict(argv=command, exit_code=child.returncode)
        return json.loads(child.stdout)

    source = subprocess.check_output([sys.executable, "-c", "from fms import cli; print(cli.__file__)"],
                                     cwd=root, env=env, text=True).strip()
    assert Path(source).resolve() == root / "src/fms/cli.py"
    digest = cli("snapshot", 0, "snapshot")["snapshot"]
    assert digest == state["animation"]["candidate"]["snapshot"]
    results = {}
    for name, end, horizon in (("cell", 173, 2000), ("joint_parking", 46, 100)):
        case = json.loads((args.inputs / f"{name}.json").read_text())
        instance, plan = args.out / f"{name}_instance.json", args.out / f"{name}_plan.json"
        atomic_json(instance, case["instance"])
        atomic_json(plan, case["plan"])
        destination = args.out / name
        result = cli(name, 0, "spatial-replay", "--instance", instance, "--plan", plan, "--out", destination)
        assert result["executable"]
        page = decode_page(destination / "animation.html")
        assert page["render"]["window"]["visual_end"] == end
        assert page["trajectories"]["segments"] == case["trajectories"]["segments"]
        assert page["trajectories"]["horizon"] == horizon
        assert json.loads((destination / "metrics.json").read_text())["denominator_ticks"] == horizon
        results[name] = page["render"]["window"]

    fault = args.out / "fault.json"
    atomic_json(fault, {"fail_action_type": "PROCESS"})
    destination = args.out / "safe_stop"
    outcome = cli("failure", 4, "simulate", "--mode", "policy", "--instance",
                  root / "instances/perturbations/portable_cell.json", "--replan", "--perturbations", fault,
                  "--out", destination)
    assert outcome["status"] == "SAFE_STOP" and not outcome["executable"]
    page = decode_page(destination / "animation.html")
    assert page["trace"]["status"] == "SAFE_STOP" and page["render"]["window"]["visual_end"] == 7
    assert any(s["type"] == "WAIT" and s["start"] == 4 and s["end"] == 7
               for s in page["render"]["observed_intervals"])
    results["safe_stop"] = page["render"]["window"]
    protected = state["protected_files"]
    assert all(file_hash(root / path) == value for path, value in protected.items())
    atomic_json(args.out / "verification.json", dict(snapshot=digest, loaded_cli=source, commands=commands,
                                                     windows=results, protected_files=protected))
    print(json.dumps(results))


if __name__ == "__main__":
    main()
