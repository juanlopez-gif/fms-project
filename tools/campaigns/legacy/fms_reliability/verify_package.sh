#!/usr/bin/env bash
set -euo pipefail

phase="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$phase/../.." && pwd)"
tree="$PWD"
out="$(realpath -m -- "${1:?expected a new output directory}")"
wheels="$root/artifacts/p8/wheels"
mkdir -- "$out"
mkdir -- "$out/source"
unset PYTHONPATH
export PIP_NO_INDEX=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

git archive HEAD | tar -x -C "$out/source"
"$root/.venv/bin/python" -m venv "$out/venv"
python="$out/venv/bin/python"
"$python" -m pip install --no-index --find-links "$wheels" -r "$tree/requirements.lock"
"$python" -m pip install --no-index --no-deps --no-build-isolation "$out/source"
"$python" -m pip check

"$python" - "$tree" "$out" "$(cat "$phase/release_snapshot.txt")" >"$out/install.json" <<'PY'
from importlib.metadata import version
import json
from pathlib import Path
import sys

from fms.orchestration.snapshot import snapshot
from fms.routing import portfolio

tree, out = map(Path, sys.argv[1:3])
assert snapshot(tree) == sys.argv[3]
assert snapshot(out/'source') == sys.argv[3]
module = Path(portfolio.__file__).resolve()
assert module.is_relative_to(out/'venv')
assert module.read_bytes() == (tree/'src/fms/routing/portfolio.py').read_bytes()
versions = dict(line.split('==') for line in (tree/'requirements.lock').read_text().splitlines())
assert all(version(name) == pin for name, pin in versions.items())
print(json.dumps(dict(snapshot=sys.argv[3], installed_module=str(module), versions=versions), indent=2))
PY

"$python" -m pytest -o pythonpath= -q --junitxml="$out/suite.xml"
