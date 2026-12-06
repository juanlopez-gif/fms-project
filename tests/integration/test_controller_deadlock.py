"""P13-T06 (P-26): wait-for graph and a reachable DEADLOCK in controller execution.

`simulate --replan` (fms.experiments.local.dispatch with a controller) certifies
DEADLOCK only for a closed set of pieces whose every admissible next transition
needs a resource held by the set itself, checked here against the last snapshot
of actual_trace (not against the engine), after every observation is delivered
and with no future event left. Blocks without a cycle stay UNKNOWN.
"""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from fms.domain.schemas import Instance
from fms.simulation.controller import run
from fms.validation.spacetime import plan_digest

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = json.loads((ROOT / 'instances/perturbations/portable_cell.json').read_text())
DELAYS = json.loads((ROOT / 'instances/perturbations/delays.json').read_text())
SNAPSHOT = '0' * 64
FOUR = [f'J{k}' for k in range(4)]


def const(v):
    return {'distribution': 'constant', 'minimum': v, 'maximum': v}


def copies(n):
    """n copies of the single job of the portable cell (1 AMR, IN/OUT buffers of capacity 1)."""
    d = copy.deepcopy(PORTABLE)
    j = d['jobs'][0]
    d['jobs'] = [dict(copy.deepcopy(j), id=f'J{k}', operations=[dict(j['operations'][0], id=f'O{k}')])
                 for k in range(n)]
    d['horizon'] = PORTABLE['horizon'] * max(n, 1)
    return d


_CACHE = {}


def simulate(data, cfg):
    key = json.dumps([data, cfg], sort_keys=True)
    if key not in _CACHE:
        _CACHE[key] = run(Instance.model_validate(data), cfg, max_seconds=10, code_snapshot=SNAPSHOT)
    return _CACHE[key]


def proof_of(result):
    found = [d for d in result['diagnostics'] if isinstance(d, dict) and d.get('cycle')]
    assert found, result['diagnostics']
    return found[-1]


def assert_certificate_matches_snapshot(result, jobs):
    proof = proof_of(result)
    graph, cyc = proof['wait_for'], proof['cycle']
    assert proof['alternatives_exhausted'] is True
    assert sorted(proof['closed_jobs']) == sorted(jobs)
    assert len(cyc) >= 3 and cyc[0] == cyc[-1]
    assert all(b in graph[a] for a, b in zip(cyc, cyc[1:]))
    assert set(proof['alternatives']) >= set(jobs) and isinstance(proof['scope'], str) and proof['scope']
    snap = result['actual_trace']['snapshots'][-1]
    kinds = set()
    for node, succ in graph.items():
        kind, _, rid = node.partition(':')
        kinds.add(kind)
        holders = sorted(x.partition(':')[2] for x in succ)
        if kind == 'piece':
            assert snap['pieces'][rid]['stage'] != 'DONE'
            assert rid in jobs and all(x.split(':')[0] in {'machine', 'buffer', 'vehicle'} for x in succ)
        elif kind == 'machine':
            assert [snap['machines'][rid]] == holders
        elif kind == 'buffer':
            assert sorted(snap['buffers'][rid]['reservations']) == holders
            assert holders  # a buffer is a wait only while full
        elif kind == 'vehicle':
            assert [snap['vehicles'][rid]['cargo']] == holders
        else:
            raise AssertionError(node)
    # The four-job custody cycle runs through every resource class.
    assert kinds == {'piece', 'machine', 'buffer', 'vehicle'}
    return proof


def test_replan_four_jobs_reaches_deadlock(tmp_path):
    result = simulate(copies(4), {})
    assert result['status'] == 'DEADLOCK'
    assert result['actual_trace']['status'] == 'DEADLOCK'
    assert result['executable'] is False and result.get('plan') is None
    proof = proof_of(result)
    assert proof['cycle'][0] == proof['cycle'][-1]
    assert all(b in proof['wait_for'][a] for a, b in zip(proof['cycle'], proof['cycle'][1:]))
    # CLI: same status and exit code 4 (as UNKNOWN today).
    inst = tmp_path / 'n4.json'
    inst.write_text(json.dumps(copies(4)))
    out = tmp_path / 'out'
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
    proc = subprocess.run([sys.executable, '-m', 'fms.cli', 'simulate', '--instance', str(inst), '--replan',
                           '--out', str(out)], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 4, proc.stderr
    receipt = json.loads((out / 'receipt.json').read_text())
    trace = json.loads((out / 'actual_trace.json').read_text())
    assert receipt['status'] == 'DEADLOCK' and trace['status'] == 'DEADLOCK'
    assert json.loads(proc.stdout)['status'] == 'DEADLOCK'


def test_deadlock_certificate_matches_final_snapshot():
    result = simulate(copies(4), {})
    proof = assert_certificate_matches_snapshot(result, FOUR)
    # Every closed piece has all its alternatives held inside the closed set.
    for jid in proof['closed_jobs']:
        alternatives = proof['alternatives'][jid]
        assert alternatives and all(owners and set(owners) <= set(FOUR) for owners in alternatives.values())
    # A NEW_JOB that completes the same custody cycle is certified the same way.
    grown = simulate(copies(3), {'seed': 1, 'new_job': [{'job_id': 'J9', 'template_job_id': 'J0', 'at': const(2)}]})
    assert grown['status'] == 'DEADLOCK'
    assert_certificate_matches_snapshot(grown, ['J0', 'J1', 'J2', 'J9'])


def test_deadlock_waits_for_pending_observations():
    cfg = {'seed': 5, 'observation': const(3)}
    result = simulate(copies(4), cfg)
    assert result['status'] == 'DEADLOCK'
    assert result['pending_observations'] == []
    assert result['observations']
    # The last observation is received at or before the tick of the certificate.
    assert max(o['observation']['received_at'] for o in result['observations']) <= result['actual_trace']['snapshots'][-1]['timestamp']
    assert_certificate_matches_snapshot(result, FOUR)


def test_blocked_without_cycle_is_not_deadlock():
    one = copies(1)
    beyond = one['horizon'] + 10
    blocked = {
        'machine': {'seed': 1, 'machine_unavailable': [
            {'resource_id': 'M0', 'start': const(0), 'duration': const(beyond)}]},
        'amr': {'seed': 1, 'amr_unavailable': [
            {'resource_id': 'AMR0', 'start': const(0), 'duration': const(beyond)}]},
        'path': {'seed': 1, 'path_blocked': [
            {'center': [2.0, 1.0], 'radius': 0.5, 'start': const(0), 'duration': const(2 * beyond)}]},
    }
    for name, cfg in blocked.items():
        result = simulate(one, cfg)
        assert result['status'] == 'UNKNOWN', (name, result['status'])
        assert result['actual_trace']['status'] == 'UNKNOWN'
        assert not any(isinstance(d, dict) and d.get('cycle') for d in result['diagnostics'])
    # Cancelling one of the four pieces removes the cycle: the run completes as today.
    cancelled = simulate(copies(4), {'seed': 1, 'job_cancelled': [{'job_id': 'J3', 'at': const(0)}]})
    assert cancelled['status'] == 'FEASIBLE'


def test_no_deadlock_runs_unchanged():
    # Values measured on base 6d22687 with the same calls (semantics 5).
    expected = {
        'n2': (copies(2), {}, 28, '302ebf59e805abf1cd889452272055a8d7ec70bf137b2df55b03489ddf51b91e'),
        'n3': (copies(3), {}, 44, 'bb7ec04e79775b878ce65c5431777d50fae9dd9799337c6872e9b3c074f21185'),
        'delays': (PORTABLE, DELAYS, 51, 'd15e049735925209c7ffc203163162ad3e0dfa6e5fb9c097e37c7e65c87e13fb'),
        'cancel': (copies(4), {'seed': 1, 'job_cancelled': [{'job_id': 'J3', 'at': const(0)}]}, 44,
                   'a02d19bd33ec50ad0e5eecf52fb5ac50731061b2c3221134ab659c0166756ee9'),
    }
    for name, (data, cfg, makespan, digest) in expected.items():
        result = simulate(data, cfg)
        assert result['status'] == 'FEASIBLE', name
        assert result['objective'] == makespan == result['metrics']['makespan'], name
        assert plan_digest(result['plan']) == digest, name
        assert not any(isinstance(d, dict) and d.get('cycle') for d in result['diagnostics']), name


def test_deadlock_hold_is_valid():
    for cfg in ({}, {'seed': 5, 'observation': const(3)}):
        result = simulate(copies(4), cfg)
        assert result['status'] == 'DEADLOCK'
        assert result['safe_stop_report']['valid'] is True, result['safe_stop_report']
        assert result['safe_stops'] and result['safe_stops'][-1]['reason'] == 'DEADLOCK'
        assert result['checkpoint'] is not None
