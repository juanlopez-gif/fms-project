#!/usr/bin/env bash
set -eu

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
tree="${3:-mission_worktree}"
work="$base/$tree"
prior="$root/artifacts/parallel_planner_upgrade"
python="$prior/.venv-candidate8/bin/python"
art="$work/artifacts/qualification"
inputs="$base/mission_worktree/artifacts/mission_implementation/warm_demo_inputs"
mode="${1:?choose controls, demos or layouts}"
run="${2:?choose a fresh run ID}"
mkdir -p "$base/campaign_logs" "$art/$run"

check() {
  local name="$1" lane="$2" timeout="$3"
  shift 3
  local label="${run}_$name"
  local log="$base/campaign_logs/$label.log"
  if ! env -u PYTHONPATH "$python" "$base/run_check.py" --tree "$tree" \
    --session /root --lane "$lane" --receipt "$label" --timeout "$timeout" -- \
    env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$work/src" "$python" "$@" > "$log" 2>&1; then
    if [[ ! -f "$base/receipts/$label.json" ]]; then
      cat "$log"
      return 1
    fi
  fi
  "$python" -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["id"],r["exit_code"],r["status"],r["solver_usage"],flush=True)' \
    "$base/receipts/$label.json"
}

case "$mode" in
  controls)
    for name in interleaving handoff wait bounded_buffer interleaving_detour; do
      instance="$work/instances/tiny/mission_$name.json"
      check "mission_$name" prototypes 40 "$base/run_operational_case.py" --instance "$instance" \
        --profile missions --seconds 12 --iterations 10 --render --out "$art/$run/mission_$name"
      check "proof_$name" prototypes 8 "$base/prove_small_mission_makespan.py" --instance "$instance" \
        --out "$art/$run/proof_$name.json"
    done
    for name in handoff wait interleaving; do
      enumeration=()
      if [[ "$name" != interleaving ]]; then
        enumeration=(--enumerate --enumeration-seconds 18)
      fi
      check "joint_$name" prototypes 125 "$prior/run_experiment.py" \
        --instance "$work/instances/tiny/mission_$name.json" --profile joint --seconds 24 \
        --solver-seconds 24 --visuals "${enumeration[@]}" --out "$art/$run/joint_$name"
    done
    check integrated_control_tests prototypes 150 -m pytest -q -p no:cacheprovider \
      tests/integration/test_spatial_missions.py tests/unit/test_ordered_mission_bounds.py \
      tests/unit/test_parallel_layout_search.py --junitxml "$art/$run/control_tests.xml"
    ;;
  demos)
    for name in cell expanded; do
      for start in cold warm; do
        startup=()
        if [[ "$start" == cold ]]; then
          instance="$work/instances/demo/$name.yaml"
          wall=90
          iterations=12
        else
          instance="$inputs/$name/instance.json"
          startup=(--warm-start "$inputs/$name/plan.json")
          wall=120
          iterations=20
        fi
        for profile in parallel missions; do
          check "${name}_${start}_$profile" demos "$((wall + 25))" "$base/run_operational_case.py" \
            --instance "$instance" --profile "$profile" --seconds "$wall" --iterations "$iterations" \
            "${startup[@]}" --render --out "$art/$run/${name}_${start}_$profile"
        done
      done
    done
    ;;
  layouts)
    check prepare_layouts layouts 20 "$base/prepare_layout_comparisons.py" \
      --template "$work/experiments/layout.yaml" --out "$art/$run/inputs"
    for profile in joint parallel missions; do
      check "layout_$profile" layouts 210 -m fms.cli --root "$work" optimize-layout \
        --config "$art/$run/inputs/$profile.json" --out "$art/$run/layout_$profile"
    done
    ;;
  *) printf 'Unknown campaign mode: %s\n' "$mode" >&2; exit 2 ;;
esac
