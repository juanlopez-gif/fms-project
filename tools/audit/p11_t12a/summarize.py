"""P11-T12a audit tool (not maintained): assemble results/p11_t12a/*.json from the raw outputs of run_trials.sh.

Usage: python3 -I summarize.py <raw_dir> <results/p11_t12/oracle.json>
Writes environment, merge_g1, suite_g1, gate_g1, oracle_g1, g3_trials and summary .json into <raw_dir>.
Rules (frozen by the contract):
  gate  EQUIVALENT iff every manipulation REJECTED by c56bc8b (per mode) is REJECTED by the tree, and the
        control is ACCEPTED by the tree in receipt mode; otherwise NOT_EQUIVALENT.
  group INTEGRABLE iff its suite (fresh venv) has failed == 0 and errors == 0 and its gate is EQUIVALENT.
"""
import json
import re
import sys
from pathlib import Path

RAW = Path(sys.argv[1])
REF_ORACLE = json.loads(Path(sys.argv[2]).read_text())
G3 = ['43161b6', 'd79a7c9', '5d83202', 'b24ed8c', '7eec271', 'c790fa9', '7143daa', '851f0d1']
GATE_COMMITS = ['932e9fd', '8e6b454', '50682ab', '4677a25', '28e5d85', '1740471']
CASES = ['control'] + [f'M{i}' for i in range(1, 14)]
MODES = ('contract', 'receipt')


def load(name):
    p = RAW / name
    return json.loads(p.read_text()) if p.exists() else None


def text(name):
    p = RAW / name
    return p.read_text() if p.exists() else ''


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


def write(name, obj):
    (RAW / f'{name}.json').write_text(compact(obj))


def suite(label, env):
    log = text(f'suite_{label}.log')
    if not log:
        return None
    lines = log.splitlines()
    summ = [l for l in lines if re.search(r'\d+ (passed|failed|error)', l)]
    summary = summ[-1] if summ else ''
    count = lambda word: int(m.group(1)) if (m := re.search(r'(\d+) ' + word, summary)) else 0
    failures = [l for l in lines if l.startswith(('FAILED ', 'ERROR '))]
    return dict(label=label, interpreter=env.get('executable'), ortools=env.get('ortools'), pytest=env.get('pytest'),
                fms_file=env.get('fms_file'), passed=count('passed'), failed=count('failed'),
                errors=count(r'errors?'), skipped=count('skipped'),
                exit_code=int(re.search(r'exit_code=(\d+)', log).group(1)),
                wall_s=int(re.search(r'wall_s=(\d+)', log).group(1)),
                state_created='state_created=1' in log, summary_line=summary,
                failures=failures, skips=[l for l in lines if l.startswith('SKIPPED')],
                tree_dirty_after=text(f'suite_{label}_dirty.txt').split('\n')[:-1] if text(f'suite_{label}_dirty.txt') else [])


def gate_compare(base, other, label):
    table, problems = [], []
    for m in CASES:
        b, o = base['results'][m], other['results'][m]
        row = dict(case=m, description=b['description'])
        for mode in MODES:
            row[f'c56bc8b_{mode}'] = b[mode]['result']
            row[f'{label}_{mode}'] = o[mode]['result']
            row[f'{label}_{mode}_message'] = o[mode].get('message') or o.get('reason')
        table.append(row)
        if m == 'control':
            if row[f'{label}_receipt'] != 'ACCEPTED':
                problems.append(f'control (receipt mode): {label} {row[label + "_receipt"]}')
            continue
        for mode in MODES:
            if row[f'c56bc8b_{mode}'] == 'REJECTED' and row[f'{label}_{mode}'] != 'REJECTED':
                problems.append(f'{m} ({mode} mode): c56bc8b REJECTED, {label} {row[label + "_" + mode]}')
    return table, problems, ('EQUIVALENT' if not problems else 'NOT_EQUIVALENT')


env_v, env_l = load('env_g1_venv.json'), load('env_g1_legacy.json')
lock_g1 = text('lock_g1.sha256').strip()
pip_log = text('pip_require_hashes.log').splitlines()
environment = dict(
    fresh_venv=dict(env_v, requirements_lock_sha256=lock_g1, install='pip install --require-hashes -r <g1>/requirements.lock; '
                    'pip install --no-deps -e <g1>', fms_file_in_clone='/g1/src/fms/' in env_v['fms_file']),
    legacy_venv=dict(env_l, note='~/fms_venv read only, PYTHONPATH=<g1>/src', fms_file_in_clone='/g1/src/fms/' in env_l['fms_file']),
    c56bc8b_requirements_lock_sha256=text('lock_base.sha256').strip(),
    pip_require_hashes_result=[l for l in pip_log if l.startswith(('Successfully installed', 'ERROR'))],
    pip_freeze=text('pip_freeze_g1.txt').split(),
)
write('environment', environment)

merge = load('merge_g1_raw.json')
merge['resolution'] = {
    'README.md': dict(conflict='content', resolution="main's version kept unchanged (git checkout --ours)",
                      reason='P11-T11c/T11d rewrote README (LEGACY-FROZEN notes, "Qué no es" table); the G1 text '
                             'reintroduces governance through `fms status`, links to docs/backlog.yaml (deleted), to '
                             'artifacts/ (ignored, not versioned) and fms_agent_blueprint/ (not in the repo); no G1 block '
                             'was added (see D-03 for the block-by-block decision)'),
    'docs/backlog.yaml': dict(conflict='modify/delete', resolution='kept deleted (git rm)',
                              reason='P11-T11c removed it as false; the canonical backlog is docs/BACKLOG.md'),
}
mt = merge['merge_tree_output']
merge['merge_tree_conflicts'] = mt[1:mt.index('')] if '' in mt else mt[1:]
merge['merge_tree_conflicts_match'] = sorted(merge['conflicts']) == sorted(merge['merge_tree_conflicts'])
write('merge_g1', merge)

suite_v = suite('g1_venv', env_v)
suite_l = suite('g1_legacy', env_l)
write('suite_g1', dict(tree='G1 (main + merge --no-ff 0335d82)', tree_hash=merge['tree'],
                       fresh_venv=suite_v, legacy_venv_pythonpath=suite_l,
                       fresh_venv_ok=bool(suite_v) and suite_v['failed'] == 0 and suite_v['errors'] == 0 and suite_v['exit_code'] == 0
                       and not suite_v['state_created'],
                       legacy_caveat='P11-T11e-NF1: subprocess tests (sys.executable, PYTHONPATH removed) import the fms '
                                     'INSTALLED in ~/fms_venv, not <g1>/src; this run is informative only',
                       legacy_ok=bool(suite_l) and suite_l['failed'] == 0 and suite_l['errors'] == 0 and suite_l['exit_code'] == 0))

base_gate = load('gate_raw_c56bc8b.json')
g1_gate = load('gate_raw_G1.json')
table, problems, verdict = gate_compare(base_gate, g1_gate, 'G1')
bisect = []
for c in GATE_COMMITS:
    g = load(f'gate_bisect_{c}.json')
    if not g or 'results' not in g:
        bisect.append(dict(commit=c, error=(g or {}).get('error', 'missing')))
        continue
    row = dict(commit=c, ortools=g['ortools'])
    row.update({f'{m}_{mode}': g['results'][m][mode]['result'] for m in CASES for mode in MODES})
    bisect.append(row)
culprits = {}
for p in problems:
    m = re.match(r'(M\d+|control) \((\w+) mode\)', p)
    if not m:
        continue
    key = f'{m.group(1)}_{m.group(2)}'
    prev = 'c56bc8b'
    for row in bisect:
        if row.get(key) and row[key] != 'REJECTED':
            culprits[key] = dict(first_listed_commit_not_rejecting=row['commit'], last_listed_rejecting=prev)
            break
        if row.get(key) == 'REJECTED':
            prev = row['commit']
    else:
        culprits[key] = dict(first_listed_commit_not_rejecting=None, last_listed_rejecting=prev,
                             note='all listed commits reject: change lies after 1740471 or in the merge with main')
gate = dict(trees={'c56bc8b': dict(ortools=base_gate['ortools'], campaign=base_gate['campaign'],
                                   state_dir_created=base_gate['state_dir_created']),
                   'G1': dict(ortools=g1_gate['ortools'], campaign=g1_gate['campaign'],
                              state_dir_created=g1_gate['state_dir_created'], code_snapshot_source=g1_gate['code_snapshot_source'])},
            table=table, problems=problems, verdict=verdict,
            bisection=bisect, culprits=culprits,
            bisection_rule='linear search over the G1 commits touching src/fms/experiments/report.py or '
                           'src/fms/orchestration/acceptance.py, candidate history (no main), interpreter = fresh venv '
                           'when the commit lock equals the merged lock, else ~/fms_venv')
write('gate_g1', gate)


def oracle_rows(raw):
    return [dict(r) for r in raw['rows']] if raw else []


ref = {(r['required_yaw'], r['method']): r for r in REF_ORACLE['entries'] if r['tree'] == '851f0d1'}


def oracle_cmp(raw):
    rows, mismatches = oracle_rows(raw), []
    for r in rows:
        x = ref[(r['required_yaw'], r['method'])]
        r['ref_851f0d1'] = [x['objective'], x['movement_objective'], x['executable']]
        same = (r['objective'], r['movement_objective'], r['executable']) == (x['objective'], x['movement_objective'], x['executable'])
        r['matches_851f0d1'] = same
        if not same:
            mismatches.append(f"yaw={r['required_yaw']} {r['method']}: tree ({r['objective']},{r['movement_objective']},"
                              f"executable={r['executable']}) vs 851f0d1 ({x['objective']},{x['movement_objective']},"
                              f"executable={x['executable']})")
    return rows, mismatches


o_rows, o_mis = oracle_cmp(load('oracle_raw_G1.json'))
oracle = dict(tree='G1', ortools=load('oracle_raw_G1.json')['ortools'], entries=o_rows, mismatches=o_mis,
              expected={'5e-11': [13, 5], '5e-10': [14, 6]},
              verdict='MATCHES_851f0d1' if not o_mis else 'DIFFERS_FROM_851f0d1')
write('oracle_g1', oracle)

# G3
g2_files = set(text('g2_files.txt').split())
picks, skipped_files, skipped = [], set(g2_files), ['3ca5854']
for line in text('g3_picks.tsv').splitlines():
    short, full, result, conflicts, new, files = (line.split('\t') + [''] * 6)[:6]
    files = files.split()
    overlap = sorted(set(files) & skipped_files)
    picks.append(dict(commit=short, sha=full, result=result, conflict_files=conflicts.split(),
                      picked_as=new or None, files=files,
                      shares_files_with_skipped=overlap, skipped_before=list(skipped),
                      possibly_dependent=bool(overlap)))
    if result != 'CLEAN':
        skipped.append(short)
        skipped_files |= set(files)
head, tree = (text('g3_head.txt').split() + ['', ''])[:2]
suite_g3 = suite('g3_venv', env_v)
g3_gate_raw = load('gate_raw_G3.json')
g3 = dict(base='G1 trial commit', excluded=['3ca5854'], commits=picks,
          clean_series=[p['commit'] for p in picks if p['result'] == 'CLEAN'],
          series_head=head, series_tree=tree, suite=suite_g3)
if g3_gate_raw:
    t3, p3, v3 = gate_compare(base_gate, g3_gate_raw, 'G3')
    g3['gate'] = dict(table=t3, problems=p3, verdict=v3)
    r3, m3 = oracle_cmp(load('oracle_raw_G3.json'))
    g3['oracle'] = dict(entries=r3, mismatches=m3, verdict='MATCHES_851f0d1' if not m3 else 'DIFFERS_FROM_851f0d1')
write('g3_trials', g3)


def ok_suite(s):
    return bool(s) and s['failed'] == 0 and s['errors'] == 0 and s['exit_code'] == 0 and not s['state_created']


g1_ok = ok_suite(suite_v) and verdict == 'EQUIVALENT'
g3_ok = ok_suite(suite_g3) and g3.get('gate', {}).get('verdict') == 'EQUIVALENT' and all(p['result'] == 'CLEAN' for p in picks)
groups = {
    'G1': dict(range='c56bc8b..0335d82', commits=merge['g1_commit_count'], integrable=g1_ok,
               reason=('suite 0 failed/0 errors (fresh venv) and gate EQUIVALENT' if g1_ok else
                       'suite (fresh venv) failed/errors or gate NOT_EQUIVALENT: ' + '; '.join(problems)),
               conflicts=merge['conflicts'], suite_fresh=[suite_v['passed'], suite_v['failed'], suite_v['errors'], suite_v['skipped']],
               suite_legacy=[suite_l['passed'], suite_l['failed'], suite_l['errors'], suite_l['skipped']],
               gate=verdict, oracle=oracle['verdict'],
               environment=('rebuild ~/fms_venv from the merged lock (OR-Tools 9.15.6755)' if not ok_suite(suite_l)
                            else 'suite also passes with ~/fms_venv (OR-Tools 9.14.6206) + PYTHONPATH, but its subprocess tests ran the '
                                 'fms installed in ~/fms_venv (P11-T11e-NF1) and the merged lock/pyproject pin 9.15.6755: '
                                 'rebuild ~/fms_venv from the merged lock')),
    'G2': dict(range='3ca5854', commits=1, integrable=False,
               reason='P11-T12 (results/p11_t12/gate.json): 851f0d1 accepts M10 that c56bc8b rejects (P11-T12-NF1); not re-measured here',
               gate='NOT_EQUIVALENT (P11-T12)'),
    'G3': dict(range=' '.join(G3), commits=8, integrable=g3_ok,
               reason=('all 8 apply clean without 3ca5854, suite 0/0 and gate EQUIVALENT' if g3_ok else
                       'see g3_trials.json: ' + ', '.join(f"{p['commit']} {p['result']}" for p in picks)
                       + ('; no clean series: suite and gate not run' if not suite_g3 else
                          f"; suite={'ok' if ok_suite(suite_g3) else 'FAIL'}; gate={g3.get('gate', {}).get('verdict')}")),
               conflicts={p['commit']: p['conflict_files'] for p in picks if p['result'] != 'CLEAN'},
               suite_fresh=[suite_g3['passed'], suite_g3['failed'], suite_g3['errors'], suite_g3['skipped']] if suite_g3 else None,
               gate=g3.get('gate', {}).get('verdict'), oracle=g3.get('oracle', {}).get('verdict')),
}
write('summary', dict(groups=groups, wall=text('wall.txt').strip(),
                      scientific_result='POSITIVE' if g1_ok else 'NEGATIVE'))
print(json.dumps({k: dict(integrable=v['integrable'], gate=v.get('gate')) for k, v in groups.items()}, indent=1))
