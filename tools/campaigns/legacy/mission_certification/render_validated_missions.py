"""Render preserved operational evidence with the versioned playback candidate."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.simulation.spacetime_replay import validate_bundle
from fms.visualization.spatial import export_spatial
from fms.visualization.timeline import playback_window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", nargs=2, action="append", required=True, metavar=("ID", "PATH"))
    parser.add_argument("--validation-root", type=Path, help="current planner checkout for a renderer-only candidate")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    unique = dict(args.bundle)
    if len(unique) != len(args.bundle) or any(Path(key).name != key or key in {".", ".."} for key in unique):
        parser.error("case identifiers must be unique path names")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = dict(renderer_snapshot=snapshot(Path.cwd()), views={})
    if args.validation_root:
        validation_root = args.validation_root.resolve()
        child_environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(validation_root / "src"))
        validation = """
import json
from pathlib import Path
import sys
from fms.orchestration.snapshot import snapshot
from fms.simulation.spacetime_replay import validate_bundle

for filename in sys.argv[1:]:
    bundle = json.loads(Path(filename).read_text())
    validate_bundle(bundle)
    if not bundle['report']['executable']:
        raise ValueError(f'{filename} has no executable replay')
print(snapshot(Path.cwd()))
"""
        manifest["validator_snapshot"] = subprocess.check_output(
            [sys.executable, "-c", validation, *(str(Path(path).resolve()) for path in unique.values())],
            env=child_environment, cwd=validation_root, text=True,
        ).strip()
    else:
        manifest["validator_snapshot"] = manifest["renderer_snapshot"]
    for name, value in args.bundle:
        path = Path(value)
        raw = path.read_bytes()
        bundle = json.loads(raw)
        instance = Instance.model_validate(bundle["instance"]) if args.validation_root else validate_bundle(bundle)
        if not bundle["report"]["executable"]:
            raise ValueError(f"{name} has no executable replay")
        destination = args.out / name
        export_spatial(instance, bundle["trajectories"], bundle["trace"], bundle["report"], destination)
        content = (destination / "animation.html").read_text()
        data = json.loads(content.split('<script id="fms-data" type="application/json">', 1)[1].split("</script>", 1)[0])
        assert data["trace"] == bundle["trace"] and data["trajectories"] == bundle["trajectories"]
        window = playback_window(bundle["instance"], bundle["trajectories"], bundle["trace"], bundle["report"])
        assert data["render"]["window"] == window
        manifest["views"][name] = dict(bundle=str(path.resolve()), bundle_sha256=sha256(raw).hexdigest(),
                                       solution_snapshot=bundle["plan"]["code_snapshot"], window=window,
                                       files={file.name: sha256(file.read_bytes()).hexdigest()
                                              for file in destination.iterdir() if file.is_file()})
    atomic_json(args.out / "manifest.json", manifest)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
