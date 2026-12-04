#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
phase=$(dirname -- "$here")
root=$(cd -- "$phase/../.." && pwd)
python="$root/.venv/bin/python"
id=${1:?provide a fresh experiment ID}
source=${2:-"$phase/operational_v1"}
output="$here/$id"
mkdir "$output"
prepared="$output/prepared"

run() {
    local step=$1 timeout=$2
    shift 2
    "$python" "$phase/phase.py" run --id "$id-$step" --kind control --owner /root/opt_controls \
        --cwd "$source" --seconds "$timeout" -- "$python" "$@" ||
        printf 'Control %s recorded a nonzero exit code\n' "$step" >&2
}

run prepare 6 "$here/prepare.py" --source "$source" --out "$prepared"
test -f "$prepared/oracle.json"
for case in machine_mode static_blocker; do
    run "reference-$case" 28 "$here/run_reference.py" "$case" --prepared "$prepared" --out "$output/reference-$case"
done
for profile in parallel missions portfolio; do
    run "warm-machine-$profile" 15 "$phase/run_case.py" --instance "$prepared/machine_mode.json" \
        --profile "$profile" --seconds 8 --iterations 5 --warm-start "$prepared/warm_machine_M1.json" \
        --out "$output/warm-machine-$profile" --render
done
run machine-no-modes 15 "$phase/run_case.py" --instance "$prepared/machine_mode.json" \
    --profile portfolio --seconds 8 --iterations 5 --warm-start "$prepared/warm_machine_M1.json" \
    --policy no_modes --out "$output/machine-no-modes"
run cold-static-blocker 15 "$phase/run_case.py" --instance "$prepared/static_blocker.json" \
    --profile portfolio --seconds 8 --iterations 5 --out "$output/cold-static-blocker" --render
