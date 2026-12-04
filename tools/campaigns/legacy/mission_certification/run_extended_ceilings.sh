#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/bounds_worktree"
python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
data="$work/artifacts/mission_bounds"
tier="${1:-first}"
mkdir -p "$base/campaign_logs"
for name in cell expanded; do
    case "$tier" in
        first)
            if [[ "$name" == cell ]]; then ceiling=84; else ceiling=119; fi
            archive="resume_$name"
            parent_receipt="math_diag_bound_resume_$name"
            seconds=120
            target="extended_$name"
            ;;
        next)
            if [[ "$name" == cell ]]; then ceiling=85; else ceiling=120; fi
            archive="ladder_$name"
            parent_receipt="c1_ladder_$name"
            seconds=60
            target="extended_next_$name"
            ;;
        *) exit 2 ;;
    esac
    result="c1_$target"
    env -u PYTHONPATH "$python" "$base/run_check.py" --tree bounds_worktree --session /root --lane bounds \
        --receipt "$result" --timeout 158 -- env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$work/src" \
        "$python" "$base/retry_ordered_ceiling.py" --parent "$data/$archive/checkpoint.json" \
        --receipt "$base/receipts/$parent_receipt.json" --ceiling "$ceiling" \
        --seconds "$seconds" --workers 4 --seed 1 --out "$data/$target" > "$base/campaign_logs/$result.log"
    jq '{id,exit_code,runtime,solver_usage}' "$base/receipts/$result.json"
done
