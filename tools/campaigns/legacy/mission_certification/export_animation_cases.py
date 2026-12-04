"""Re-export fixed animation inputs through the production export functions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance
from fms.orchestration.state import atomic_json
from fms.simulation.portability import export_run
from fms.simulation.spacetime_replay import validate_bundle
from fms.validation.perturbations import verify_checkpoint
from fms.visualization.spatial import export_spatial


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = json.loads((args.inputs / "manifest.json").read_text())
    exported = {}
    for name, expected in source["cases"].items():
        path = Path(expected["path"])
        assert file_hash(path) == expected["sha256"]
        item = json.loads(path.read_text())
        destination = args.out / name
        if expected["kind"] == "bundle":
            instance = validate_bundle(item)
            export_spatial(instance, item["trajectories"], item["trace"], item["report"], destination)
        else:
            instance = Instance.model_validate(item["instance"])
            result = item["receipt"]
            assert verify_checkpoint(instance, result["checkpoint"])["valid"]
            export_run(result, destination, instance=instance)
        exported[name] = {f: file_hash(destination / f) for f in ("animation.html", "gantt.svg", "snapshot.png")}
        assert file_hash(path) == expected["sha256"]
    atomic_json(args.out / "provenance.json", {"inputs_sha256": file_hash(args.inputs / "manifest.json"),
                                               "cases": exported})
    print(json.dumps(exported))


if __name__ == "__main__":
    main()
