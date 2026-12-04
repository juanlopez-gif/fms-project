#!/usr/bin/env bash
set -eu

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/mission_worktree"
bounds="$base/bounds_worktree"
python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
public="$work/artifacts/qualification/m1c1_controls"
out="$work/artifacts/qualification/m1c1_math_diagnostics"
archive="$bounds/artifacts/mission_bounds"
mode="${1:?choose controls or bound-resume}"
mkdir -p "$out" "$base/campaign_logs"

check() {
    local tree="$1" lane="$2" name="$3" timeout="$4"
    shift 4
    local receipt="math_diag_$name" log="$base/campaign_logs/math_diag_$name.log"
    if ! env -u PYTHONPATH "$python" "$base/run_check.py" --tree "$tree" \
        --session /root --lane "$lane" --receipt "$receipt" --timeout "$timeout" -- \
        env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$base/$tree/src" "$python" "$@" > "$log" 2>&1; then
        if [[ ! -f "$base/receipts/$receipt.json" ]]; then
            cat "$log"
            return 1
        fi
    fi
    "$python" -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["id"],r["exit_code"],r["status"],r["solver_usage"],flush=True)' \
        "$base/receipts/$receipt.json"
}

case "$mode" in
    controls)
        for name in interleaving handoff wait bounded_buffer interleaving_detour; do
            check mission_worktree prototypes "graph_$name" 20 "$base/prove_small_mission_movement.py" \
                --bundle "$public/mission_$name/bundle.json" --out "$out/graph_$name.json"
        done
        inputs="$work/artifacts/mission_implementation/warm_demo_inputs/cell"
        check mission_worktree prototypes incumbent_resume 28 "$base/check_mission_resume.py" \
            --instance "$inputs/instance.json" --seed "$inputs/plan.json" --out "$out/incumbent_resume"
        ;;
    bound-resume)
        for name in cell expanded; do
            source="$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["bundle_path"])' \
                "$archive/ladder_$name/checkpoint.json")"
            check bounds_worktree bounds "bound_resume_$name" 85 "$base/resumable_bound_ladder.py" \
                --bundle "$source" --baseline-seconds 0 --seconds-per-probe 26 --probes 2 --hint \
                --resume "$archive/ladder_$name/checkpoint.json" --resume-receipt "$base/receipts/c1_ladder_$name.json" \
                --out "$archive/resume_$name"
        done
        ;;
    *) printf 'Unknown mode: %s\n' "$mode" >&2; exit 2 ;;
esac
