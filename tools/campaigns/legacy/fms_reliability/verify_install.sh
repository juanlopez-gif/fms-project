#!/usr/bin/env bash
set -euo pipefail

phase="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$phase/../.." && pwd)"
python="$root/.venv/bin/python"
fms="$root/.venv/bin/fms"
input="$root/instances/tiny/parallel_static_blocker.json"
out="$(realpath -m -- "${1:?expected a new output directory}")"
mkdir -- "$out"
unset PYTHONPATH

"$python" - "$root" "$(cat "$phase/release_snapshot.txt")" >"$out/import.json" <<'PY'
import json
from pathlib import Path
import sys

from fms.layout import evaluator
from fms.orchestration.snapshot import snapshot
from fms.routing import portfolio, portfolio_pickups

root = Path(sys.argv[1])
assert snapshot(root) == sys.argv[2]
paths = [Path(module.__file__).resolve() for module in (portfolio, portfolio_pickups, evaluator)]
assert all(path.is_relative_to(root/'src') for path in paths)
print(json.dumps({"snapshot": sys.argv[2], "sources": [str(path) for path in paths]}))
PY

for policy in arm_repair missions_first; do
  "$fms" --root "$root" solve --instance "$input" --profile spatial-portfolio \
    --portfolio-strategy "$policy" --routing-seconds 8 --max-iterations 3 \
    --out "$out/$policy" >"$out/$policy.json"
  "$fms" --root "$root" verify --instance "$input" --plan "$out/$policy/plan.json" >"$out/${policy}_verify.json"
done

"$fms" --root "$root" solve --instance "$input" --profile spatial-portfolio \
  --routing-seconds 0 --warm-start "$out/missions_first/incumbent.json" --out "$out/resumed" >"$out/resume.json"
"$fms" --root "$root" visualize --trace "$out/resumed/spatial_bundle.json" --out "$out/view" >"$out/visualize.json"

"$python" - "$out" <<'PY'
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
for folder in ('arm_repair', 'missions_first', 'resumed'):
    bundle = json.loads((out/folder/'spatial_bundle.json').read_text())
    assert bundle['report']['executable']
    plan = bundle['plan']
    assert (plan['objective'], plan['movement_objective']) == (14, 6)
    assert plan['method'] == 'operational_portfolio_search'
    if folder == 'missions_first':
        witness = plan
    if folder == 'resumed':
        assert plan['actions'] == witness['actions']
        assert plan['trajectories'] == witness['trajectories']
        assert plan['metadata']['incumbent_history'][0]['stage'] == 'explicit_warm_start'
for artifact in ('gantt.svg', 'snapshot.png'):
    assert (out/'resumed'/artifact).read_bytes() == (out/'view'/artifact).read_bytes()
PY
