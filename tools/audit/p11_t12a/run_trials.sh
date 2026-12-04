#!/usr/bin/env bash
# P11-T12a audit tool (not maintained). Integration trials of the candidate 851f0d1 by groups:
#   G1 = c56bc8b..0335d82 merged (--no-ff) into main, README.md of main kept, docs/backlog.yaml stays deleted
#   G2 = 3ca5854 (excluded, P11-T12-NF1)
#   G3 = 43161b6 d79a7c9 5d83202 b24ed8c 7eec271 c790fa9 7143daa 851f0d1 cherry-picked (-x) on G1 without G2
# Everything happens in its own mktemp directory, removed at exit (trap). Nothing is written to <repo>
# except, with --write-results, the JSON files of results/p11_t12a/.
# Usage: run_trials.sh <repo> [--write-results]
# Never runs in a directory that contains state/ (cwd, repo or any clone).
set -euo pipefail

REPO=$(cd "${1:?usage: run_trials.sh <repo> [--write-results]}" && pwd)
WRITE=${2:-}
TOOLS=$(cd "$(dirname "$0")" && pwd)
LEGACY_PY=${LEGACY_PY:-$HOME/fms_venv/bin/python}
BASE=c56bc8b; G1_END=0335d82; G2=3ca5854
G3="43161b6 d79a7c9 5d83202 b24ed8c 7eec271 c790fa9 7143daa 851f0d1"
# Commits of G1 touching src/fms/experiments/report.py or src/fms/orchestration/acceptance.py (bisection set).
GATE_COMMITS="932e9fd 8e6b454 50682ab 4677a25 28e5d85 1740471"

refuse_state() { if [ -e "$1/state" ]; then echo "refusing to run: state/ present in $1" >&2; exit 3; fi; }
refuse_state "$PWD"; refuse_state "$REPO"

# Fixed identity and dates: merge and cherry-pick commits (and their hashes) are reproducible.
export GIT_AUTHOR_NAME='P11-T12a trial' GIT_AUTHOR_EMAIL='trial@invalid' GIT_AUTHOR_DATE='2026-12-03T00:00:00Z'
export GIT_COMMITTER_NAME='P11-T12a trial' GIT_COMMITTER_EMAIL='trial@invalid' GIT_COMMITTER_DATE='2026-12-03T00:00:00Z'
unset PYTHONPATH || true

D=$(mktemp -d /tmp/p11t12a.XXXX)
# KEEP_RAW=<dir> (optional, outside /tmp/p11t12a.*): copy the raw logs/JSON there before removing the temporary.
trap 'if [ -n "${KEEP_RAW:-}" ]; then mkdir -p "$KEEP_RAW" && cp -r "$D/res/." "$KEEP_RAW/"; fi; rm -rf "$D"' EXIT
echo "work dir: $D"
R="$D/res"; mkdir -p "$R"
T0=$(date +%s)

clone() {  # clone <name> <rev>
  git clone -q --no-local "$REPO" "$D/$1"
  git -C "$D/$1" checkout -q --detach "$2"
  refuse_state "$D/$1"
}
MAIN_REV=$(git -C "$REPO" rev-parse --verify main^{commit})
clone g1 "$MAIN_REV"
clone base "$BASE"
MAIN_SHA=$(git -C "$D/g1" rev-parse HEAD)

# ---------------------------------------------------------------- G1 trial merge
G="$D/g1"
git -C "$G" switch -q -c trial
set +e
git -C "$G" merge --no-ff --no-commit "$G1_END" > "$R/merge_g1.log" 2>&1
MERGE_EXIT=$?
set -e
git -C "$G" diff --name-only --diff-filter=U > "$R/merge_g1_conflicts.txt"
git -C "$REPO" merge-tree --write-tree --name-only "$MAIN_REV" "$G1_END" > "$R/merge_tree.txt" 2>&1 || true
# Resolution (documented in docs/decisions/D-03-integracion-candidata.md):
#   README.md          -> main's version unchanged (P11-T11c/T11d rewrite; G1's text reintroduces corrected claims)
#   docs/backlog.yaml  -> stays deleted (P11-T11c removed it as false)
git -C "$G" checkout --ours -- README.md
git -C "$G" add README.md
git -C "$G" rm -q docs/backlog.yaml
test -z "$(git -C "$G" diff --name-only --diff-filter=U)"
G1_TREE=$(git -C "$G" write-tree)
git -C "$G" commit -q -m "P11-T12a trial: merge $G1_END (G1) into main"
G1_COMMIT=$(git -C "$G" rev-parse HEAD)
cmp -s <(git -C "$G" show HEAD:README.md) <(git -C "$G" show "$MAIN_SHA:README.md") && README_IS_MAIN=1 || README_IS_MAIN=0
git -C "$G" cat-file -e HEAD:docs/backlog.yaml 2>/dev/null && BACKLOG_BACK=1 || BACKLOG_BACK=0
python3 -I - "$R" "$MERGE_EXIT" "$MAIN_SHA" "$G1_TREE" "$G1_COMMIT" "$README_IS_MAIN" "$BACKLOG_BACK" \
  "$(git -C "$G" rev-parse "$G1_END")" "$(git -C "$G" rev-list --count "$BASE..$G1_END")" <<'PY'
import json, sys
from pathlib import Path
res, code, main, tree, commit, readme_main, backlog_back, end, count = sys.argv[1:]
res = Path(res)
json.dump(dict(merge_exit=int(code), main=main, g1_end=end, g1_commit_count=int(count),
               conflicts=(res / 'merge_g1_conflicts.txt').read_text().split(),
               merge_tree_output=(res / 'merge_tree.txt').read_text().splitlines(),
               merge_output=(res / 'merge_g1.log').read_text().splitlines(),
               tree=tree, trial_commit=commit, readme_equals_main=readme_main == '1',
               backlog_yaml_present=backlog_back == '1'), open(res / 'merge_g1_raw.json', 'w'), indent=1)
PY

# ---------------------------------------------------------------- fresh environment from the merged lock
python3 -m venv "$D/venv"
V="$D/venv/bin/python"
"$D/venv/bin/pip" install --require-hashes -r "$G/requirements.lock" > "$R/pip_require_hashes.log" 2>&1
"$D/venv/bin/pip" install --no-deps -e "$G" > "$R/pip_editable.log" 2>&1
sha256sum "$G/requirements.lock" | cut -c1-64 > "$R/lock_g1.sha256"
sha256sum "$D/base/requirements.lock" | cut -c1-64 > "$R/lock_base.sha256"
(cd "$D" && "$V" -I -c 'import sys,json,ortools,fms,pytest; print(json.dumps(dict(python=sys.version.split()[0], ortools=ortools.__version__, pytest=pytest.__version__, fms_file=fms.__file__, executable=sys.executable)))') > "$R/env_g1_venv.json"
(cd "$D" && PYTHONPATH="$G/src" "$LEGACY_PY" -c 'import sys,json,ortools,fms,pytest; print(json.dumps(dict(python=sys.version.split()[0], ortools=ortools.__version__, pytest=pytest.__version__, fms_file=fms.__file__, executable=sys.executable)))') > "$R/env_g1_legacy.json"
"$D/venv/bin/pip" freeze --all > "$R/pip_freeze_g1.txt"

run_suite() {  # run_suite <clone> <label> <python> [PYTHONPATH]
  local tree=$1 label=$2 py=$3 pp=${4:-} start rc
  start=$(date +%s)
  set +e
  if [ -n "$pp" ]; then
    (cd "$tree" && PYTHONPATH="$pp" "$py" -m pytest -q -p no:cacheprovider -rs > "$R/suite_$label.log" 2>&1)
  else
    (cd "$tree" && "$py" -m pytest -q -p no:cacheprovider -rs > "$R/suite_$label.log" 2>&1)
  fi
  rc=$?
  set -e
  { echo "exit_code=$rc"; echo "wall_s=$(( $(date +%s) - start ))"; } >> "$R/suite_$label.log"
  if [ -e "$tree/state" ]; then echo "state_created=1" >> "$R/suite_$label.log"; rm -rf "$tree/state"; fi
  git -C "$tree" status --porcelain --untracked-files=all > "$R/suite_${label}_dirty.txt" || true
}

# ---------------------------------------------------------------- G1 suite (fresh venv, then ~/fms_venv)
run_suite "$G" g1_venv "$V"
run_suite "$G" g1_legacy "$LEGACY_PY" "$G/src"

# ---------------------------------------------------------------- G1 gate and oracle
(cd "$D/base" && PYTHONPATH="$D/base/src" "$LEGACY_PY" "$TOOLS/gate_check.py" --tree "$D/base" --label "$BASE" --out "$R/gate_raw_$BASE.json" > /dev/null)
(cd "$G" && "$V" "$TOOLS/gate_check.py" --tree "$G" --label G1 --out "$R/gate_raw_G1.json" > /dev/null)
(cd "$G" && "$V" "$TOOLS/oracle_check.py" --tree "$G" --label G1 --out "$R/oracle_raw_G1.json" > /dev/null)

# Linear search over the G1 commits that touch report.py / acceptance.py (candidate history, without main).
# Interpreter: the fresh venv if the commit's lock equals the merged lock, else ~/fms_venv (its own lock).
clone bis "$BASE"
for c in $GATE_COMMITS; do
  git -C "$D/bis" checkout -q --detach "$c"
  if [ "$(sha256sum "$D/bis/requirements.lock" | cut -c1-64)" = "$(cat "$R/lock_g1.sha256")" ]; then py=$V; else py=$LEGACY_PY; fi
  (cd "$D/bis" && PYTHONPATH="$D/bis/src" "$py" "$TOOLS/gate_check.py" --tree "$D/bis" --label "$c" --out "$R/gate_bisect_$c.json" > /dev/null) \
    || echo "{\"tree\": \"$c\", \"error\": \"gate_check failed\"}" > "$R/gate_bisect_$c.json"
done

# ---------------------------------------------------------------- G3 cherry-picks on G1 without G2
git -C "$G" switch -q -c g3 trial
: > "$R/g3_picks.tsv"
for c in $G3; do
  full=$(git -C "$G" rev-parse "$c")
  files=$(git -C "$G" show --name-only --format= "$c" | tr '\n' ' ')
  set +e
  git -C "$G" cherry-pick -x "$c" > "$R/g3_pick_$c.log" 2>&1
  rc=$?
  set -e
  if [ $rc -eq 0 ]; then
    printf '%s\t%s\tCLEAN\t\t%s\t%s\n' "$c" "$full" "$(git -C "$G" rev-parse HEAD)" "$files" >> "$R/g3_picks.tsv"
  else
    conf=$(git -C "$G" diff --name-only --diff-filter=U | tr '\n' ' ')
    git -C "$G" cherry-pick --abort
    printf '%s\t%s\tCONFLICT\t%s\t\t%s\n' "$c" "$full" "$conf" "$files" >> "$R/g3_picks.tsv"
  fi
done
git -C "$G" show --name-only --format= "$G2" | tr '\n' ' ' > "$R/g2_files.txt"
G3_HEAD=$(git -C "$G" rev-parse HEAD)
G3_TREE=$(git -C "$G" rev-parse 'HEAD^{tree}')
echo "$G3_HEAD $G3_TREE" > "$R/g3_head.txt"
if [ "$G3_HEAD" != "$G1_COMMIT" ]; then
  "$V" -c 'import fms,sys; sys.exit(0 if sys.argv[1] in fms.__file__ else 1)' "$G" || { echo "fms not from clone" >&2; exit 4; }
  run_suite "$G" g3_venv "$V"
  (cd "$G" && "$V" "$TOOLS/gate_check.py" --tree "$G" --label G3 --out "$R/gate_raw_G3.json" > /dev/null)
  (cd "$G" && "$V" "$TOOLS/oracle_check.py" --tree "$G" --label G3 --out "$R/oracle_raw_G3.json" > /dev/null)
fi

echo "wall_s_total=$(( $(date +%s) - T0 ))" > "$R/wall.txt"
python3 -I "$TOOLS/summarize.py" "$R" "$REPO/results/p11_t12/oracle.json"

if [ "$WRITE" = "--write-results" ]; then
  mkdir -p "$REPO/results/p11_t12a"
  for f in environment merge_g1 suite_g1 gate_g1 oracle_g1 g3_trials summary; do cp "$R/$f.json" "$REPO/results/p11_t12a/$f.json"; done
  echo "results written to $REPO/results/p11_t12a/"
fi
