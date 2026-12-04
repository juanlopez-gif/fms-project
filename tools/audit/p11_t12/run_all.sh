#!/usr/bin/env bash
# P11-T12 audit tool (not maintained). Reproduces SUITE / ORACLE / GATE / DEMOS
# from scratch in its own mktemp directory and removes it at the end.
# Usage: run_all.sh <repo> [--write-results]
#   <repo>            path of the canonical repository (read only; cloned with --no-local)
#   --write-results   copy the assembled JSON into <repo>/results/p11_t12/ (only writes there)
# Never run fms/pytest in a directory that contains state/project_state.json.
set -euo pipefail

REPO=$(cd "${1:?usage: run_all.sh <repo> [--write-results]}" && pwd)
WRITE=${2:-}
TOOLS=$(cd "$(dirname "$0")" && pwd)
LEGACY_PY=${LEGACY_PY:-$HOME/fms_venv/bin/python}
OLD=ff8f5dd; BASE=c56bc8b; CAND=851f0d1

D=$(mktemp -d /tmp/p11t12.XXXX)
trap 'rm -rf "$D"' EXIT
echo "work dir: $D"
mkdir -p "$D/res"

for pair in "$OLD:old" "$BASE:base" "$CAND:cand" "$CAND:demo"; do
  sha=${pair%%:*}; name=${pair##*:}
  git clone -q --no-local "$REPO" "$D/$name"
  git -C "$D/$name" checkout -q --detach "$sha"
  if [ -e "$D/$name/state" ]; then echo "state/ present in $name: abort" >&2; exit 3; fi
done

# Clean environment of the candidate (stop if the hashed install fails).
python3 -m venv "$D/venv915"
"$D/venv915/bin/pip" install --require-hashes -r "$D/cand/requirements.lock" > "$D/res/pip_require_hashes.log" 2>&1
"$D/venv915/bin/pip" install -q --no-deps -e "$D/cand" >> "$D/res/pip_require_hashes.log" 2>&1
V915="$D/venv915/bin/python"
"$V915" -c 'import ortools,sys; assert ortools.__version__=="9.15.6755", ortools.__version__'
"$LEGACY_PY" -c 'import ortools; assert ortools.__version__=="9.14.6206", ortools.__version__'

# SUITE
set +e
(cd "$D/cand" && "$V915" -m pytest -q -p no:cacheprovider -rs > "$D/res/suite.log" 2>&1)
echo "exit_code=$?" >> "$D/res/suite.log"
set -e
[ -e "$D/cand/state" ] && echo "state_created=1" >> "$D/res/suite.log"

# ORACLE
(cd "$D/old"  && PYTHONPATH="$D/old/src"  "$LEGACY_PY" "$TOOLS/oracle_check.py" --tree "$D/old"  --label $OLD  --dump "$D/dump/$OLD"  --out "$D/res/oracle_$OLD.json" > /dev/null)
(cd "$D/base" && PYTHONPATH="$D/base/src" "$LEGACY_PY" "$TOOLS/oracle_check.py" --tree "$D/base" --label $BASE --dump "$D/dump/$BASE" --out "$D/res/oracle_$BASE.json" > /dev/null)
(cd "$D/cand" && "$V915" "$TOOLS/oracle_check.py" --tree "$D/cand" --label $CAND --dump "$D/dump/$CAND" --out "$D/res/oracle_$CAND.json" > /dev/null)
for sem in $OLD $CAND; do
  python3 -I "$TOOLS/standalone_enum.py" --semantics $sem --dump "$D/dump/$CAND" --out "$D/res/standalone_$sem.json" > /dev/null
done

# GATE
(cd "$D/base" && PYTHONPATH="$D/base/src" "$LEGACY_PY" "$TOOLS/gate_check.py" --tree "$D/base" --label $BASE --out "$D/res/gate_$BASE.json" > /dev/null)
(cd "$D/cand" && "$V915" "$TOOLS/gate_check.py" --tree "$D/cand" --label $CAND --out "$D/res/gate_$CAND.json" > /dev/null)

# DEMOS (fresh copy of the candidate, no state/)
mkdir -p "$D/demowork"
(cd "$D/demowork" && "$V915" "$TOOLS/demo_baseline.py" --tree "$D/demo" --label $CAND --python "$V915" --work "$D/demowork" --out "$D/res/demo_baseline.json" > /dev/null)

# ASSEMBLE
for t in old base cand; do sha256sum "$D/$t/requirements.lock" | cut -c1-64 > "$D/res/lock_$t.sha256"; done
python3 -I - "$D/res" <<'PY'
import json, re, sys
from pathlib import Path
res = Path(sys.argv[1])
load = lambda name: json.loads((res / name).read_text())


def compact(obj):
    """Valid JSON: one top-level key per line, lists of objects one element per line."""
    lines = []
    for key, value in obj.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            inner = ',\n'.join('  ' + json.dumps(item) for item in value)
            lines.append(f' {json.dumps(key)}: [\n{inner}\n ]')
        elif isinstance(value, dict) and value and all(isinstance(v, dict) for v in value.values()):
            inner = ',\n'.join(f'  {json.dumps(k)}: {json.dumps(v)}' for k, v in value.items())
            lines.append(f' {json.dumps(key)}: {{\n{inner}\n }}')
        else:
            lines.append(f' {json.dumps(key)}: {json.dumps(value)}')
    return '{\n' + ',\n'.join(lines) + '\n}\n'
trees = {'old': 'ff8f5dd', 'base': 'c56bc8b', 'cand': '851f0d1'}

# environment
env = {'trees': {}}
for key, sha in trees.items():
    o = load(f'oracle_{sha}.json')
    env['trees'][sha] = dict(python=o['python'], ortools=o['ortools'], fms_file=o['fms_file'],
                             requirements_lock_sha256=(res / f'lock_{key}.sha256').read_text().strip(),
                             interpreter='venv915 (temporal, --require-hashes)' if key == 'cand'
                             else '~/fms_venv with PYTHONPATH=<clone>/src')
pip_log = (res / 'pip_require_hashes.log').read_text().splitlines()
env['pip_require_hashes_result'] = [l for l in pip_log if l.startswith('Successfully installed')]
(res / 'environment.json').write_text(compact(env))

# suite
log = (res / 'suite.log').read_text()
summary = [l for l in log.splitlines() if re.search(r'\d+ (passed|failed|error)', l)][-1]
count = lambda word: int(m.group(1)) if (m := re.search(r'(\d+) ' + word, summary)) else 0
suite = dict(tree='851f0d1', passed=count('passed'), failed=count('failed'), errors=count('error'),
             skipped=count('skipped'), ortools=env['trees']['851f0d1']['ortools'],
             exit_code=int(re.search(r'exit_code=(\d+)', log).group(1)),
             state_created='state_created=1' in log, summary_line=summary,
             skips=[l for l in log.splitlines() if l.startswith('SKIPPED')])
suite['total'] = suite['passed'] + suite['failed'] + suite['errors'] + suite['skipped']
suite['verdict'] = 'PASS' if (suite['passed'] == 1314 and not suite['failed'] and not suite['errors']
                             and suite['exit_code'] == 0 and not suite['state_created']) else 'FAIL'
(res / 'suite.json').write_text(compact(suite))

# oracle
entries = []
for sha in trees.values():
    o = load(f'oracle_{sha}.json')
    entries += o['rows']
standalone = load('standalone_ff8f5dd.json') + load('standalone_851f0d1.json')
pick = lambda tree, yaw, method: next(r for r in entries if r['tree'] == tree and r['required_yaw'] == yaw and r['method'] == method)
spick = lambda sem, yaw: next(r for r in standalone if r['semantics'] == sem and r['required_yaw'] == yaw)
pair = lambda r: (r['objective'], r['movement_objective'])
checks = {
    'standalone_old_semantics_reproduces_ff8f5dd_enum': all(pair(spick('ff8f5dd', y)) == pair(pick('ff8f5dd', y, 'enum')) for y in (5e-11, 5e-10)),
    'standalone_new_semantics_5e-11_is_13_5': pair(spick('851f0d1', 5e-11)) == (13, 5),
    'standalone_both_semantics_5e-10_is_14_6': pair(spick('ff8f5dd', 5e-10)) == (14, 6) == pair(spick('851f0d1', 5e-10)),
    'candidate_enum_and_solve_agree_with_standalone_new': all(pair(pick('851f0d1', y, m)) == pair(spick('851f0d1', y)) for y in (5e-11, 5e-10) for m in ('enum', 'solve')),
    'candidate_plans_replay_executable': all(pick('851f0d1', y, 'solve')['executable'] for y in (5e-11, 5e-10)),
    'ff8f5dd_own_replay_rejects_12_4_plan_with_SERVICE_YAW': pick('ff8f5dd', 5e-11, 'solve')['executable'] is False and 'SERVICE_YAW' in (pick('ff8f5dd', 5e-11, 'solve')['replay_violation_codes'] or []),
    'all_tree_status_optimal': all(r['status'] == 'OPTIMAL' for r in entries),
}
semantic_change = dict(
    files_lines={
        'ff8f5dd:src/fms/validation/spacetime_enumeration.py': {'128-129': 'headings canonicalized: yaw(x)=_delta(0,x)', '156': 'TURN only if |delta|>1e-10', '162': 'MOVE needs |delta(h,dir)|<=1e-10', '210': 'service accepts |delta(h,yaw)|<=yaw_tolerance+1e-10'},
        'ff8f5dd:src/fms/routing/spacetime_model.py': {'35-36': 'canon(y)=(y+pi)%(2pi)-pi applied to headings', '63': 'TURN only if d>1e-10', '71': 'MOVE needs |delta|<=1e-10', '136,176': 'dock/parking accept |delta|<=yaw_tolerance+1e-10'},
        'ff8f5dd:src/fms/validation/spatial.py': {'322': 'independent replay: SERVICE_YAW if |angle(start_yaw-dock.yaw)| > dock.yaw_tolerance (no extra slack)', '231': 'parking: same rule'},
        'ff8f5dd:docs/math/p6-spacetime.md': {'77': 'documents a 1e-10 angular comparison tolerance as model convention'},
        '851f0d1:src/fms/validation/spacetime_enumeration.py': {'135-136': 'represented headings kept (no canonicalization)', '169': 'TURN between any distinct headings', '174': 'MOVE still needs |delta|<=1e-10', '224': 'service via within_yaw_tolerance(h,yaw,yaw_tolerance)'},
        '851f0d1:src/fms/routing/spacetime_model.py': {'48': 'represented headings kept', '91': 'TURN if y != yy', '101': 'MOVE still |delta|<=1e-10', '196': 'dock service via within_yaw_tolerance'},
        '851f0d1:src/fms/validation/yaw.py': {'46-74': 'within_yaw_tolerance: exact comparison modulo real period, no extra slack; tolerance 0 => equality'},
        '851f0d1:docs/math/p6-spacetime.md': {'76-81': 'Dock and parking service use the declared angular tolerance, including exact zero; differential translation keeps the 1e-10 rad directional tolerance'},
    },
    old_rule='Service at a dock/parking with declared yaw accepts any automaton heading within yaw_tolerance + 1e-10 rad; headings canonicalized to [-pi,pi) by float arithmetic; turns shorter than 1e-10 rad do not exist.',
    new_rule='Service accepts a heading only within the declared yaw_tolerance (exact, 0 => identical represented heading); represented headings kept unchanged; a turn exists between any two distinct represented headings (>= 1 tick); differential moves keep the 1e-10 rad directional tolerance.',
    documented_in='851f0d1:docs/math/p6-spacetime.md:76-81 (the ff8f5dd version, line 77, documented the old 1e-10 comparison convention)',
    justification=('JUSTIFIED. With source_dock yaw=5e-11 and yaw_tolerance=0 the vehicle starts at heading 0. Under the declared '
                   'tolerance (0) heading 0 does not serve the dock, so one TURN tick (0 -> 5e-11) precedes C_source; the '
                   'eastbound move is still allowed (|5e-11| <= 1e-10 directional tolerance), so no turn back: (12+1, 4+1) = (13,5). '
                   'For 5e-10 a turn in and a turn back are needed under both rules: (14,6). Independent evidence: the standalone '
                   'enumerator (no fms imports) gives (12,4) under the ff8f5dd rule (reproducing the ff8f5dd enumerator) and (13,5) '
                   'under the declared-tolerance rule; and ff8f5dd\'s own independent replay validator (validation/spatial.py:322) '
                   'rejects the ff8f5dd (12,4) plan with SERVICE_YAW, i.e. the old optimum relied on a pose that the old '
                   'validator itself considers invalid for the declared tolerance.'),
)
oracle = dict(entries=entries, standalone=standalone, checks=checks, semantic_change=semantic_change,
              verdict='JUSTIFIED' if all(checks.values()) else 'UNJUSTIFIED')
(res / 'oracle.json').write_text(compact(oracle))

# gate
base, cand = load('gate_c56bc8b.json'), load('gate_851f0d1.json')
names = ['control'] + [f'M{i}' for i in range(1, 14)]
table, problems = [], []
for m in names:
    b, c = base['results'][m], cand['results'][m]
    row = dict(case=m, description=b['description'],
               c56bc8b_contract=b['contract']['result'], c56bc8b_receipt=b['receipt']['result'],
               cand_contract=c['contract']['result'], cand_receipt=c['receipt']['result'],
               c56bc8b_message=b['contract'].get('message') or b.get('reason'),
               cand_contract_message=c['contract'].get('message') or c.get('reason'),
               cand_receipt_message=c['receipt'].get('message') or c.get('reason'))
    table.append(row)
    if m == 'control':
        if row['cand_receipt'] != 'ACCEPTED' or row['c56bc8b_contract'] != 'ACCEPTED':
            problems.append('control not accepted')
        continue
    for mode in ('contract', 'receipt'):
        if row[f'c56bc8b_{mode}'] == 'REJECTED' and row[f'cand_{mode}'] != 'REJECTED':
            problems.append(f'{m} ({mode} mode): c56bc8b REJECTED, 851f0d1 {row[f"cand_{mode}"]}')
notes = []
if table[0]['cand_contract'] == 'REJECTED':
    notes.append('In contract mode (receipt_ids=[]) 851f0d1 rejects the unmodified control as well: the new gate requires a '
                 'command receipt that binds the report bytes, so that mode is not discriminating for 851f0d1; the content '
                 'checks are compared in receipt mode.')
gate = dict(trees={'c56bc8b': dict(ortools=base['ortools'], campaign=base['campaign'], state_dir_created=base['state_dir_created']),
                   '851f0d1': dict(ortools=cand['ortools'], campaign=cand['campaign'], state_dir_created=cand['state_dir_created'])},
            table=table, problems=problems, notes=notes,
            verdict='EQUIVALENT' if not problems else 'NOT_EQUIVALENT')
(res / 'gate.json').write_text(compact(gate))

(res / 'demo_baseline.json').write_text(compact(load('demo_baseline.json')))
overall = 'PASS' if suite['verdict'] == 'PASS' and oracle['verdict'] == 'JUSTIFIED' and gate['verdict'] == 'EQUIVALENT' else 'FAIL'
print(json.dumps(dict(SUITE=suite['verdict'], ORACLE=oracle['verdict'], GATE=gate['verdict'], GLOBAL=overall), indent=1))
PY

if [ "$WRITE" = "--write-results" ]; then
  mkdir -p "$REPO/results/p11_t12"
  for f in environment suite oracle gate demo_baseline; do cp "$D/res/$f.json" "$REPO/results/p11_t12/$f.json"; done
  echo "results written to $REPO/results/p11_t12/"
fi
