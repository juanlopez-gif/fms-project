#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
project="${2:-$(cd -- "$base/../.." && pwd)}"
python="$base/../../.venv/bin/python"
map="$project/instances/demo/alvik_bottleneck.yaml"
out="$(realpath -m -- "${1:?supply a new output directory}")"
mkdir -- "$out"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$project/src"
"$python" "$base/study.py" prepare "$map" "$out"
export FMS_SOLVER_LEDGERS="$("$python" -c 'import json,sys; print(json.dumps([sys.argv[1]]))' "$out/solver_budget.json")"
"$python" -m fms.cli --root "$project" solve --instance "$map" \
    --routing-seconds 15 --max-iterations 10 --out "$out/one"
"$python" -m fms.cli --root "$project" solve --instance "$out/two_alvik.json" \
    --routing-seconds 15 --max-iterations 10 --out "$out/two"
"$python" -m fms.cli --root "$project" simulate --mode policy --replan --instance "$map" \
    --routing-seconds 8 --out "$out/reactive"
"$python" "$base/study.py" measure "$map" "$out"
"$python" "$base/plot.py" "$out"
