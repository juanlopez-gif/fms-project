#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
audit_python="$root/artifacts/parallel_planner_upgrade/.venv-candidate8/bin/python"
live_python="$root/.venv/bin/python"
console="$root/.venv/bin/fms"
deployment="$base/certification_integration.json"
snapshot="$(jq -er 'select(.status == "integrated").candidate.snapshot' "$deployment")"
out="$base/mission_release_worktree/artifacts/integration_cli"
test -x "$live_python" && test -x "$console"
test ! -e "$out"

check() {
    local name="$1" limit="$2"
    shift 2
    env -u PYTHONPATH "$audit_python" "$base/run_check.py" --tree mission_release_worktree --session /root --lane prototypes \
        --receipt "$name" --timeout "$limit" -- env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 "$@" \
        > "$base/campaign_logs/$name.log"
    jq '{id,exit_code,runtime,solver_usage}' "$base/receipts/$name.json"
}

check deployment_missions_cli 75 "$live_python" "$base/check_integrated_missions.py" --root "$root" \
    --snapshot "$snapshot" --out "$out"
check deployment_missions_console 25 "$console" --root "$root" certify-missions \
    --instance "$root/instances/tiny/mission_handoff.json" --plan "$out/handoff/plan.json" \
    --solver-seconds 0 --out "$out/console_certificate.json"
