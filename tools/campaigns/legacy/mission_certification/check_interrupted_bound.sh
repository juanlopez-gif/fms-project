#!/usr/bin/env bash
set -eu

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
tree="$base/bounds_worktree"
python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
archive="$tree/artifacts/mission_bounds"
source="$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["bundle_path"])' \
    "$archive/ladder_cell/checkpoint.json")"

check() {
    local label="$1" timeout="$2"
    shift 2
    env -u PYTHONPATH "$python" "$base/run_check.py" --tree bounds_worktree --session /root --lane bounds \
        --receipt "$label" --timeout "$timeout" -- env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$tree/src" \
        "$python" "$base/resumable_bound_ladder.py" --bundle "$source" --baseline-seconds 0 --hint "$@" \
        > "$base/campaign_logs/$label.log"
}

first=0
check math_stop_bound 6 --seconds-per-probe 24 --probes 5 --out "$archive/interrupted_ladder" || first=$?
test "$first" = 124
check math_recover_bound 24 --seconds-per-probe 8 --probes 1 \
    --resume "$archive/interrupted_ladder/checkpoint.json" --resume-receipt "$base/receipts/math_stop_bound.json" \
    --out "$archive/recovered_ladder"
"$python" - "$archive" <<'PY'
import json
from pathlib import Path
import sys

archive = Path(sys.argv[1]); stopped, recovered = (
    json.loads((archive / f'{name}_ladder/checkpoint.json').read_text()) for name in ('interrupted', 'recovered')
)
assert stopped['status'] == 'running'
assert any(r['status'] == 'finished' and r['solver']['status'] == 'INFEASIBLE' for r in stopped['steps'])
assert recovered['status'] == 'finished'
assert recovered['resumed_from']['inherited_lower_bound_ticks'] == stopped['best_lower_bound_ticks']
assert recovered['best_lower_bound_ticks'] >= stopped['best_lower_bound_ticks']
print('Stopped and retained', stopped['best_lower_bound_ticks'], 'ticks. Resumed to', recovered['best_lower_bound_ticks'])
PY
