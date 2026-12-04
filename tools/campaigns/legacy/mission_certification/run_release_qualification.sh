#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/mission_release_worktree"
prior="$root/artifacts/parallel_planner_upgrade"
python="$prior/.venv-candidate8/bin/python"
mode="${1:?choose core, installed, demos, layouts or cell-layouts}"
id="${2:?supply a fresh run ID}"
snapshot="$(PYTHONPATH="$work/src" PYTHONDONTWRITEBYTECODE=1 "$python" -m fms.cli --root "$work" snapshot | jq -r .snapshot)"
out="$work/artifacts/qualification/$id"
warm="$base/mission_worktree/artifacts/mission_implementation/warm_demo_inputs"
mkdir -p "$out" "$base/campaign_logs"
invoke=(env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$work/src" "$python")

check() {
    local name="$1" lane="$2" timeout="$3"
    shift 3
    local marker="${id}_$name" result log="$base/campaign_logs/${id}_$name.log"
    result=0
    env -u PYTHONPATH "$python" "$base/run_check.py" --tree mission_release_worktree \
        --session /root --lane "$lane" --receipt "$marker" --timeout "$timeout" -- \
        "${invoke[@]}" "$@" > "$log" || result=$?
    if [[ ! -f "$base/receipts/$marker.json" ]]; then
        cat "$log"
        return 1
    fi
    "$python" -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["id"],r["exit_code"],r["status"],r["solver_usage"],flush=True)' \
        "$base/receipts/$marker.json"
    return "$result"
}

case "$mode" in
    core)
        check cli prototypes 65 "$base/check_integrated_missions.py" --root "$work" --snapshot "$snapshot" --out "$out/cli"
        for name in interleaving handoff wait bounded_buffer interleaving_detour; do
            check "$name" prototypes 30 "$base/run_portfolio_case.py" --profile missions --render --seconds 12 --iterations 10 \
                --instance "$work/instances/tiny/mission_$name.json" --out "$out/$name"
            check "graph_$name" prototypes 12 "$base/prove_small_mission_movement.py" \
                --bundle "$out/$name/bundle.json" --out "$out/graph_$name.json"
        done
        check suite prototypes 420 -m pytest -q -p no:cacheprovider --junitxml "$out/suite.xml"
        ;;
    installed)
        invoke=(env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 "$work/.venv-release-local/bin/python")
        check module_and_cli prototypes 180 -m pytest -q -p no:cacheprovider \
            tests/integration/test_spatial_cli.py tests/integration/test_simulation_cli.py \
            tests/integration/test_spatial_missions.py --junitxml "$out/installed.xml"
        invoke=(env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 "$work/.venv-release-local/bin/fms")
        check certificate_entry prototypes 24 --root "$work" certify-missions \
            --instance "$work/instances/tiny/mission_handoff.json" \
            --plan "$work/artifacts/qualification/release_core_v1/handoff/plan.json" \
            --solver-seconds 0 --out "$out/ordered_certificate.json"
        ;;
    demos)
        for name in cell expanded; do
            for start in cold warm; do
                seed=()
                if [[ "$start" == warm ]]; then
                    instance="$warm/$name/instance.json"
                    seed=(--warm-start "$warm/$name/plan.json")
                    wall=120
                    iterations=20
                else
                    instance="$work/instances/demo/$name.yaml"
                    wall=90
                    iterations=12
                fi
                for profile in parallel missions; do
                    key="${name}_${start}_$profile"
                    check "$key" demos "$((wall + 30))" "$base/run_portfolio_case.py" --profile "$profile" --render \
                        --seconds "$wall" --iterations "$iterations" --instance "$instance" "${seed[@]}" --out "$out/$key"
                done
            done
        done
        ;;
    layouts)
        check inputs layouts 25 "$base/prepare_layout_comparisons.py" --template "$work/experiments/layout.yaml" --out "$out/inputs"
        for profile in joint parallel missions; do
            check "$profile" layouts 185 -m fms.cli --root "$work" optimize-layout \
                --config "$out/inputs/$profile.json" --out "$out/$profile"
        done
        ;;
    cell-layouts)
        check inputs layouts 25 "$base/prepare_cell_layouts.py" --instance "$work/instances/demo/cell.yaml" \
            --out "$out/inputs"
        for profile in parallel missions; do
            check "$profile" layouts 325 -m fms.cli --root "$work" optimize-layout \
                --config "$out/inputs/$profile.json" --out "$out/$profile"
        done
        ;;
    *) printf 'Unknown qualification mode: %s\n' "$mode" >&2; exit 2 ;;
esac
