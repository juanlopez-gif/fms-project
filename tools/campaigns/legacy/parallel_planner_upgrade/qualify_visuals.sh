#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/worktree"
run_id="${1:?qualification run ID required}"
interpreter="$root/.venv-p10-final3/bin/python"
candidate_venv="$base/.venv-$run_id"
sources="$work/artifacts/$run_id"
views="$work/artifacts/visuals_$run_id"
browser="$work/artifacts/visuals_${run_id}_browser"

cases=(cell_parallel_180 expanded_parallel_180 static_parallel static_differential e1_parallel)
if [[ -f "$sources/expanded_seed31/bundle.json" ]]; then
  cases+=(expanded_seed31)
fi
for name in "${cases[@]}"; do
  env -u PYTHONPATH "$interpreter" "$base/run_check.py" \
    --session /root --lane comparisons_and_layout --timeout 45 --receipt "${run_id}_visual_$name" \
    -- env -u PYTHONPATH "$candidate_venv/bin/python" "$base/export_witness_views.py" \
    --bundle "$sources/$name/bundle.json" --out "$views/$name" > "$base/${run_id}_visual_$name.log"
done
turn_checks=()
if [[ -f "$sources/c6_regressions/summary.json" ]]; then
  turn_checks=(--regressions "$sources/c6_regressions")
fi
if [[ -f "$sources/c7_antipodal/summary.json" ]]; then
  turn_checks+=(--regressions "$sources/c7_antipodal")
fi
env -u PYTHONPATH "$interpreter" "$base/run_check.py" \
  --session /root --lane comparisons_and_layout --timeout 110 --receipt "${run_id}_visual_browser" \
  -- env -u PYTHONPATH "$root/.venv-browser/bin/python" "$base/check_visuals.py" \
  --visuals "$views" --out "$browser" "${turn_checks[@]}" > "$base/${run_id}_visual_browser.log"
