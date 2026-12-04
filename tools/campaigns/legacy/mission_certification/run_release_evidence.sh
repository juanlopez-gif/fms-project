#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/mission_release_worktree"
python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
cases="$work/artifacts/qualification/release_core_v1"
demos="$work/artifacts/qualification/release_demos_v1"
bounds="$base/bounds_worktree/artifacts/mission_bounds"
out="$work/artifacts/qualification/release_evidence"
mode="${1:?choose activity, visuals, scope, curves, curves-final or curves-bounds}"
mkdir -p "$out" "$base/campaign_logs"

check() {
    local tree="$1" lane="$2" name="$3" timeout="$4" result=0
    shift 4
    env -u PYTHONPATH "$python" "$base/run_check.py" --tree "$tree" --session /root --lane "$lane" \
        --receipt "$name" --timeout "$timeout" -- env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$base/$tree/src" \
        "$python" "$@" > "$base/campaign_logs/$name.log" || result=$?
    jq '{id,exit_code,runtime,solver_usage}' "$base/receipts/$name.json"
    return "$result"
}

case "$mode" in
    activity)
        for name in cell expanded; do
            for start in cold warm; do
                for profile in parallel missions; do
                    key="${name}_${start}_$profile"
                    check mission_release_worktree demos "release_activity_$key" 20 "$base/measure_concurrency.py" \
                        --bundle "$demos/$key/bundle.json" --out "$out/activity/$key.json"
                done
            done
        done
        ;;
    visuals)
        views="$base/worktree/artifacts/animation_final_missions_v4"
        alternate="$demos/expanded_cold_missions/mission_bundle.json"
        if [[ ! -f "$alternate" ]]; then
            alternate="$base/mission_next_worktree/artifacts/qualification/m3_scale/expanded_cold_missions/mission_bundle.json"
        fi
        check worktree animation animation_v4_release_examples 38 "$base/render_validated_missions.py" \
            --validation-root "$work" --bundle intercalado "$cases/interleaving/bundle.json" \
            --bundle relevo "$cases/handoff/bundle.json" --bundle desvio "$cases/interleaving_detour/bundle.json" \
            --bundle cell "$demos/cell_warm_missions/bundle.json" --bundle expanded "$demos/expanded_warm_missions/bundle.json" \
            --bundle expanded_relevo "$alternate" --out "$views"
        ;;
    scope)
        for name in cell expanded; do
            for start in cold warm; do
                for profile in parallel missions; do
                    key="${name}_${start}_$profile"
                    status=0
                    check mission_release_worktree bounds "release_scope_$key" 20 -m fms.cli --root "$work" \
                        certify-missions --instance "$demos/$key/instance.json" --plan "$demos/$key/plan.json" \
                        --solver-seconds 0 --out "$out/scope/$key.json" || status=$?
                    [[ "$status" == 0 || "$status" == 4 ]]
                done
            done
        done
        ;;
    curves|curves-final|curves-bounds)
        label=release_curves
        destination="$out/curves"
        extra=()
        if [[ "$mode" != curves ]]; then
            label=release_curves_final
            destination="$out/curves_final"
            for tier in extended extended_next; do
                extra+=(--extra Cell "$bounds/${tier}_cell/result.json" --extra Expanded "$bounds/${tier}_expanded/result.json")
            done
        fi
        if [[ "$mode" == curves-bounds ]]; then
            label=release_curves_bounds
            destination="$out/curves_bounds"
            extra+=(--extra Cell "$bounds/full_objective_cell/result.json" \
                    --extra Expanded "$bounds/full_objective_expanded/result.json")
        fi
        check mission_release_worktree demos "$label" 30 "$base/plot_search_evidence.py" \
            --curve Cell 'Paralelo · frío' "$demos/cell_cold_parallel" --curve Cell 'Misiones · frío' "$demos/cell_cold_missions" \
            --curve Cell 'Misiones · con incumbente' "$demos/cell_warm_missions" \
            --curve Expanded 'Paralelo · frío' "$demos/expanded_cold_parallel" \
            --curve Expanded 'Misiones · frío' "$demos/expanded_cold_missions" \
            --curve Expanded 'Misiones · con incumbente' "$demos/expanded_warm_missions" \
            --ladder Cell "$bounds/ladder_cell/checkpoint.json" "$bounds/resume_cell/checkpoint.json" \
            --ladder Expanded "$bounds/ladder_expanded/checkpoint.json" "$bounds/resume_expanded/checkpoint.json" \
            "${extra[@]}" --out "$destination"
        ;;
    *) printf 'Unknown evidence mode: %s\n' "$mode" >&2; exit 2 ;;
esac
