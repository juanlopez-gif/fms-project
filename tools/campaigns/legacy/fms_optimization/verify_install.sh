#!/usr/bin/env bash
set -euo pipefail

phase="$(cd -- "$(dirname -- "$0")" && pwd)"
root="$(cd -- "$phase/../.." && pwd)"
fms="$root/.venv/bin/fms"
python="$root/.venv/bin/python"
input="$root/instances/tiny/parallel_static_blocker.json"
out="$(realpath -m -- "${1:?expected a new output directory}")"
mkdir -- "$out"

(
  unset PYTHONPATH
  "$python" - "$root" >"$out/import.json" <<'PY'
from pathlib import Path
import json
import sys
from fms.routing import portfolio, mission_dock_bounds
root = Path(sys.argv[1]).resolve() / 'src'
paths = [Path(mod.__file__).resolve() for mod in (portfolio, mission_dock_bounds)]
assert all(path.is_relative_to(root) for path in paths), paths
print(json.dumps([str(path) for path in paths]))
PY
)

"$fms" --root "$root" solve --instance "$input" --profile spatial-portfolio \
  --routing-seconds 8 --max-iterations 3 --out "$out/plan" >"$out/solve.json"
"$fms" --root "$root" verify --instance "$input" --plan "$out/plan/plan.json" >"$out/verify.json"
"$fms" --root "$root" solve --instance "$input" --profile spatial-portfolio \
  --routing-seconds 0 --warm-start "$out/plan/incumbent.json" --out "$out/resumed" >"$out/resume.json"
"$fms" --root "$root" certify-missions --instance "$input" --plan "$out/plan/plan.json" \
  --bound-profile closed-docks --solver-seconds 6 --out "$out/closed-docks.json" >"$out/certify.json"
"$fms" --root "$root" visualize --trace "$out/plan/spatial_bundle.json" --out "$out/view" >"$out/visualize.json"

for file in gantt.svg snapshot.png; do
  cmp -- "$out/plan/$file" "$out/view/$file"
done

"$python" - "$out" <<'PY'
import json
from pathlib import Path
import sys
out = Path(sys.argv[1])
paths = [out / folder / 'spatial_bundle.json' for folder in ('plan', 'resumed')]
first, second = [json.loads(path.read_text()) for path in paths]
assert first['report']['executable'] and second['report']['executable']
assert first['plan']['actions'] == second['plan']['actions']
assert first['plan']['trajectories'] == second['plan']['trajectories']
assert [first['plan']['objective'], first['plan']['movement_objective']] == [14, 6]
assert second['plan']['metadata']['incumbent_history'][0]['stage'] == 'explicit_warm_start'
assert first['plan']['method'] == second['plan']['method'] == 'operational_portfolio_search'
certificate = json.loads((out / 'closed-docks.json').read_text())
assert certificate['comparison']['gap'] is not None
assert certificate['lower_bound']['scope'] == 'exact_ordered_mission_swept_disk_service_boundary_makespan'

# solve receives a typed bundle and visualize reloads JSON whose object keys
# were stored sorted. HTML and data must agree independently of key order.
def animation(directory):
    text = (out / directory / 'animation.html').read_text()
    prefix, tail = text.split('<script id="fms-data" type="application/json">', 1)
    payload, suffix = tail.split('</script>', 1)
    return prefix, json.loads(payload), suffix

assert animation('plan') == animation('view')
print('Verified installed CLI, replay, warm continuation, exact bound scope and equivalent visual evidence.')
PY
