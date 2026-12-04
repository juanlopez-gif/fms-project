#!/usr/bin/env bash
set -eu

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/worktree"
prior="$root/artifacts/parallel_planner_upgrade"
venv="$prior/.venv-candidate8"
python="$venv/bin/python"
browser="$root/.venv-browser/bin/python"
inputs="$work/artifacts/animation_inputs"
out="$work/artifacts/animation_views_v4"
qualification="$work/artifacts/animation_qualification_v4"
snapshot=9b5797129539dcdd529e4a1bad62e68cdd17bd5d2d111c716995ac889117c678
commit=43d17c789f57a70ffec29dc53422f95ae42da6db
mkdir -p "$qualification" "$base/campaign_logs"

check() {
    local name="$1" timeout="$2"
    shift 2
    local receipt="animation_v4_$name" log="$base/campaign_logs/animation_v4_$name.log"
    if ! env -u PYTHONPATH "$python" "$base/run_check.py" \
        --session /root --lane animation --receipt "$receipt" --timeout "$timeout" -- \
        env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$work/src:$venv/lib/python3.12/site-packages" \
        PLAYWRIGHT_BROWSERS_PATH="$root/.venv-browser/browsers" "$@" > "$log" 2>&1; then
        if [[ ! -f "$base/receipts/$receipt.json" ]]; then
            cat "$log"
            return 1
        fi
    fi
    "$python" -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["id"],r["exit_code"],r["status"],r["solver_usage"],flush=True)' \
        "$base/receipts/$receipt.json"
}

check export 55 "$python" "$base/export_animation_cases.py" --inputs "$inputs" --out "$out"
check browser 55 "$browser" "$base/check_animation_browser.py" --inputs "$inputs" --exports "$out" \
    --out "$qualification/browser"
check interrupted_turn 65 "$browser" "$base/reproduce_animation_regression.py" \
    --review-script "$work/artifacts/animation_a2/check.py" --commit "$commit" --snapshot "$snapshot" \
    --views "$out" --out "$qualification/interrupted_turn"
check clock 85 "$browser" "$base/reproduce_animation_clock.py" \
    --review-script "$work/artifacts/animation_b2/review_player.py" --snapshot "$snapshot" \
    --views "$out" --out "$qualification/clock"
check antipodal 45 "$browser" "$prior/check_c7_antipodal.py" \
    --archive "$prior/worktree/artifacts/c7_a1/antipodal" --out "$qualification/antipodal"
check pytest 120 "$python" -m pytest -q -p no:cacheprovider tests/integration/test_spatial_artifacts.py \
    tests/integration/test_perturbations.py tests/unit/test_simulation.py tests/adversarial/test_simulation_empty_resources.py \
    --junitxml "$qualification/tests.xml"
