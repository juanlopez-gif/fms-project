#!/usr/bin/env bash
set -euo pipefail

base="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$base/../.." && pwd)"
work="$base/worktree"
run_id="${1:?qualification run ID required}"
interpreter="$root/.venv-p10-final3/bin/python"
cd -- "$root"
candidate_venv="$base/.venv-$run_id"

if [[ ! -e "$candidate_venv" ]]; then
  env -u PYTHONPATH "$interpreter" -m venv "$candidate_venv"
  {
    env -u PYTHONPATH "$candidate_venv/bin/python" -m pip install --no-index \
      --find-links "$root/artifacts/p8/wheels" -r "$work/requirements.lock"
    env -u PYTHONPATH "$candidate_venv/bin/python" -m pip install --no-index \
      --no-deps --no-build-isolation "$work"
    env -u PYTHONPATH "$candidate_venv/bin/python" -m pip check
  } > "$base/$run_id-install.log" 2>&1
fi

for group in terminal smoke layout reference operations suite; do
  env -u PYTHONPATH "$interpreter" "$base/qualify_candidate.py" --run-id "$run_id" \
    --group "$group" --e1-equivalence --confirmed-seed
done
