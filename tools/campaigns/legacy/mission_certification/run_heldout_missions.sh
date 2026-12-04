#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/mission_release_worktree"
python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
session="${1:?supply the independent verifier session}"
run="${2:?supply a fresh run identifier}"
variant="${3:-primary}"
continuation="${4:-new}"
out="$work/artifacts/$run"
config="$base/checkpoint.json"
policy="$base/architecture/heldout_policy.json"
[[ "$run" =~ ^[a-z][a-z0-9_]+$ ]]
case "$continuation" in
    new) [[ ! -e "$out" ]] ;;
    resume) [[ -d "$out/inputs" ]] ;;
    *) exit 2 ;;
esac
snapshot="$(jq -er '.certification.candidate.snapshot' "$config")"
[[ "$(jq -er '.certification.public_round_1.snapshot' "$config")" == "$snapshot" ]]
[[ "$(sha256sum "$policy" | cut -d' ' -f1)" == "$(jq -er '.certification.benchmarks.heldout_policy_sha256' "$config")" ]]
[[ "$(jq -er '.exclusive_solver_owner' "$config")" == "$session" ]]
[[ "$(jq -er '.certification.heldout_driver_sha256' "$config")" == "$(sha256sum "$base/run_portfolio_case.py" | cut -d' ' -f1)" ]]
mkdir -p "$out" "$base/campaign_logs"

check() {
    local tag="$1" timeout="$2" log="$base/campaign_logs/${run}_${1}.log" status=0
    shift 2
    [[ ! -e "$base/receipts/${run}_${tag}.json" ]]
    env -u PYTHONPATH "$python" "$base/run_check.py" --tree mission_release_worktree --session "$session" \
        --lane independent --receipt "${run}_${tag}" --timeout "$timeout" -- \
        env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$work/src" "$python" "$@" > "$log" || status=$?
    if [[ ! -f "$base/receipts/${run}_${tag}.json" ]]; then
        cat "$log"
        return 1
    fi
    jq '{id,exit_code,runtime,solver_usage}' "$base/receipts/${run}_${tag}.json"
    return "$status"
}

configuration=()
case "$variant" in
    primary) ;;
    fallback) configuration=(--fallback) ;;
    *) exit 2 ;;
esac
manifest="$out/inputs/manifest.json"
if [[ "$continuation" == new ]]; then
    check prepare 24 "$base/prepare_mission_heldout.py" --policy "$policy" --snapshot "$snapshot" \
        --out "$out/inputs" "${configuration[@]}"
else
    prepare_receipt="$base/receipts/${run}_prepare.json"
    saved="$(jq -er --arg key "artifacts/$run/inputs/manifest.json" '.output_artifacts[$key]' "$prepare_receipt")"
    [[ "$(sha256sum "$manifest" | cut -d' ' -f1)" == "$saved" ]]
    [[ "$(jq -er .snapshot "$manifest")" == "$snapshot" ]]
    if [[ "$variant" == primary ]]; then
        [[ "$(jq -r .fallback "$manifest")" == false ]]
    else
        [[ "$(jq -r .fallback "$manifest")" == true ]]
    fi
fi
seconds="$(jq -er '.policy.planning_seconds_per_attempt' "$manifest")"
iterations="$(jq -er '.policy.max_iterations' "$manifest")"
test "$(jq '.inputs | length' "$manifest")" -eq 6
mapfile -t cases < <(jq -r '.inputs | keys[]' "$manifest")
counter=0
for name in "${cases[@]}"; do
    input="$out/inputs/$name.json"
    hash="$(jq -er --arg key "$name" '.inputs[$key].instance_sha256' "$manifest")"
    [[ "$(sha256sum "$input" | cut -d' ' -f1)" == "$hash" ]]
    if ((counter % 2 == 0)); then profiles=(parallel missions); else profiles=(missions parallel); fi
    for profile in "${profiles[@]}"; do
        completed="$base/receipts/${run}_${name}_${profile}.json"
        if [[ "$continuation" == resume && -f "$completed" ]]; then
            [[ "$(jq -er .snapshot "$completed")" == "$snapshot" ]]
            [[ "$(jq -er .session_id "$completed")" == "$session" ]]
            case "$(jq -er .exit_code "$completed")" in 0|4|124) continue ;; *) exit 2 ;; esac
        fi
        [[ ! -e "$out/${name}_$profile" ]] || {
            printf 'Partial output without command receipt, reconcile supervisor state first: %s\n' "$out/${name}_$profile" >&2
            exit 2
        }
        status=0
        check "${name}_${profile}" "$((seconds+30))" "$base/run_portfolio_case.py" --profile "$profile" \
            --seconds "$seconds" --iterations "$iterations" --instance "$input" --out "$out/${name}_$profile" || status=$?
        case "$status" in 0|4|124) ;; *) exit "$status" ;; esac
    done
    counter=$((counter+1))
done
