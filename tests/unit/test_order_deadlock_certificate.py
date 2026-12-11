"""P13-T09b: independent checker of order_wait stop certificates and the History adapter of S1.

The certificate is built here on the producer side (the S0 run and its interlock, as P13-T09c will
do); the checker under test must recompute the order itself and accept only a closed wait set.
"""
import copy
import json
from pathlib import Path

import pytest
from fms.cli import load_instance, main
from fms.domain.schemas import Instance
from fms.simulation.plan_execution import ShiftExecution
from fms.validation.order_deadlock import verify_custody_deadlock, verify_order_deadlock
from fms.validation.spacetime import plan_digest
from fms.validation.spatial import _segments_distance

ROOT = Path(__file__).resolve().parents[2]
UNI = lambda a, b: {'distribution': 'uniform', 'minimum': a, 'maximum': b}
DELAY_LOW = dict(process=UNI(0, 2), handling=UNI(0, 1), transport=UNI(0, 1), seed=0, realization_key='job_sequence')
MOVES = {'MOVE', 'EMPTY_MOVE'}


def _witnesses(run):
    """Producer-side witnesses (i)/(ii)/(a) of every pending action at the stop."""
    il = run.interlock
    pend = {a['id'] for a in run.pending}
    out = {}
    for a in run.pending:
        ws = [dict(kind='resource', predecessor=p) for p in sorted(run.after[a['id']]) if p in pend]
        if a.get('vehicle_id'):
            _, k = il.index[a['id']]
            for n in (k, k + 1):
                for v, i in il.preds[(a['vehicle_id'], n)]:
                    if not il._left(run, v, i, set()):
                        items = il.items[v]
                        need = items[i + 1]['id'] if items[i + 1]['kind'] == 'action' else items[i]['id']
                        if need in pend:
                            ws.append(dict(kind='interlock', vehicle=v, occupation=i, release=need))
        out[a['id']] = ws
    return out


def _certificate(run, plan):
    st = run.c.engine.state
    return dict(kind='order_wait', schema_version=1, strategy='S0', tick=st.timestamp, plan=plan,
                plan_digest=plan_digest(plan), completed=sorted(st.completed), active=sorted(st.active),
                pending=sorted(a['id'] for a in run.pending), witnesses=_witnesses(run),
                scope='policy S0: assignment, nominal order and routes fixed, no bets')


@pytest.fixture(scope='module')
def cell(tmp_path_factory):
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(ROOT / 'instances/demo/cell.yaml'), '--out', str(out)]) == 0
    return load_instance(ROOT / 'instances/demo/cell.yaml'), json.loads((out / 'plan.json').read_text())


@pytest.fixture(scope='module')
def stop(cell):
    instance, plan = cell
    run = ShiftExecution(instance, plan, copy.deepcopy(DELAY_LOW))
    run.run()
    assert not run.active and run.pending and run.status in {'DEADLOCK', 'UNKNOWN'}
    run.c.pending_segments = []
    cert = _certificate(run, plan)
    assert all(cert['witnesses'].values())
    return instance, run, cert, run.c.checkpoint()


def _codes(result):
    return {d['code'] for d in result['diagnostics']}


def _rejected(instance, cert, cp, code):
    r = verify_order_deadlock(instance, copy.deepcopy(cert), copy.deepcopy(cp))
    assert r['valid'] is False and code in _codes(r), r
    return r


def test_genuine_order_wait_certificate_is_accepted(stop):
    instance, _, cert, cp = stop
    r = verify_order_deadlock(instance, copy.deepcopy(cert), copy.deepcopy(cp))
    assert r == dict(valid=True, diagnostics=[])


def test_M2_interlock_witness_of_an_edge_already_satisfied_is_rejected(stop):
    instance, run, cert, cp = stop
    il = run.interlock
    pend = set(cert['pending'])
    found = None
    for a in run.pending:
        if a.get('vehicle_id'):
            _, k = il.index[a['id']]
            found = next(((a['id'], v, i) for n in (k, k + 1) for v, i in il.preds[(a['vehicle_id'], n)]
                          if il._left(run, v, i, set())), None)
            if found:
                break
    assert found
    c = copy.deepcopy(cert)
    other = next(p for p in sorted(pend) if p != found[0])
    c['witnesses'][found[0]].append(dict(kind='interlock', vehicle=found[1], occupation=found[2], release=other))
    _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')
    # Same satisfied edge with its true release (already started or finished): still rejected.
    items = il.items[found[1]]
    i = found[2]
    true_release = items[i + 1]['id'] if items[i + 1]['kind'] == 'action' else items[i]['id']
    c = copy.deepcopy(cert)
    c['witnesses'][found[0]].append(dict(kind='interlock', vehicle=found[1], occupation=i, release=true_release))
    _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')


def test_M3_certificate_over_an_action_in_progress_is_rejected(cell):
    instance, plan = cell

    class Stop(Exception):
        pass

    class Partial(ShiftExecution):
        steps = 0

        def _step(self, t, starts):
            super()._step(t, starts)
            self.steps += 1
            if self.steps >= 12 and self.active:
                raise Stop()

    run = Partial(instance, plan, copy.deepcopy(DELAY_LOW))
    with pytest.raises(Stop):
        run.run()
    c = run.c
    c.pending_segments = [s for a in run._moving() for s in run._movement(a)]
    cp = c.checkpoint()
    st = c.engine.state
    assert st.active
    started = set(st.active) | set(st.completed)
    cert = _certificate(run, plan)
    cert['pending'] = sorted(p for p in cert['pending'] if p not in started)
    cert['witnesses'] = {p: [dict(kind='resource', predecessor=sorted(st.active)[0])] for p in cert['pending']}
    _rejected(instance, cert, cp, 'ORDER_WAIT_ACTIVE')


def test_plan_digest_and_altered_plan_are_rejected(stop):
    instance, _, cert, cp = stop
    c = copy.deepcopy(cert)
    c['plan_digest'] = '0' * 64
    _rejected(instance, c, cp, 'ORDER_WAIT_DIGEST')
    c = copy.deepcopy(cert)
    c['plan']['actions'][0]['start'] += 1
    _rejected(instance, c, cp, 'ORDER_WAIT_DIGEST')


def test_pending_set_mismatch_is_rejected(stop):
    instance, _, cert, cp = stop
    p0 = cert['pending'][0]
    c = copy.deepcopy(cert)
    c['pending'].remove(p0)
    del c['witnesses'][p0]
    _rejected(instance, c, cp, 'ORDER_WAIT_PENDING_MISMATCH')
    c = copy.deepcopy(cert)
    c['pending'].append(cert['completed'][0])
    _rejected(instance, c, cp, 'ORDER_WAIT_PENDING_MISMATCH')
    c = copy.deepcopy(cert)
    c['pending'].append(p0)
    _rejected(instance, c, cp, 'ORDER_WAIT_PENDING_MISMATCH')


def test_witness_missing_finished_or_not_a_predecessor_is_rejected(stop):
    instance, run, cert, cp = stop
    p0 = cert['pending'][0]
    for w in (dict(kind='chain', predecessor='no-such-action'),
              dict(kind='resource', predecessor=cert['completed'][0]),
              dict(kind='resource', predecessor=next(p for p in cert['pending'] if p != p0 and p not in run.after[p0])),
              dict(kind='unknown', predecessor=cert['pending'][1]),
              dict(kind='interlock', vehicle='no-such-amr', occupation=0, release=cert['pending'][1])):
        c = copy.deepcopy(cert)
        c['witnesses'][p0] = [w]
        _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')


def test_pending_action_without_witness_is_uncovered(stop):
    instance, _, cert, cp = stop
    p0 = cert['pending'][0]
    c = copy.deepcopy(cert)
    c['witnesses'][p0] = []
    _rejected(instance, c, cp, 'ORDER_WAIT_UNCOVERED')
    c = copy.deepcopy(cert)
    del c['witnesses'][p0]
    _rejected(instance, c, cp, 'ORDER_WAIT_UNCOVERED')


def test_tampered_checkpoint_tick_and_kind_are_rejected(stop):
    instance, _, cert, cp = stop
    bad = copy.deepcopy(cp)
    bad['trace']['events'][-1]['timestamp'] += 1
    _rejected(instance, cert, bad, 'CHECKPOINT_INVALID')
    c = copy.deepcopy(cert)
    c['tick'] -= 1
    _rejected(instance, c, cp, 'CHECKPOINT_INVALID')
    c = copy.deepcopy(cert)
    c['kind'] = 'custody'
    _rejected(instance, c, cp, 'CHECKPOINT_INVALID')


def test_malformed_inputs_are_rejected_without_raising(stop):
    instance, _, cert, cp = stop
    for c, k in ((None, cp), ({}, cp), (cert, {}), (dict(copy.deepcopy(cert), plan=None), cp),
                 (dict(copy.deepcopy(cert), witnesses=None), cp)):
        r = verify_order_deadlock(instance, copy.deepcopy(c), copy.deepcopy(k))
        assert r['valid'] is False and r['diagnostics']


def _clearance_pairs(instance, run, cert, cp):
    """(pending movement, other AMR, minimum distance, threshold) computed here from the geometry."""
    radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
    routes = {}
    for s in cert['plan']['trajectories']:
        if s.get('action_id'):
            routes.setdefault(s['action_id'], []).append(s)
    out = []
    for a in run.pending:
        if a['type'] not in MOVES:
            continue
        segs = routes.get('timeline/' + a['id'] if a['type'] == 'EMPTY_MOVE' else a['id'], [])
        if not segs:
            continue
        for w, pose in sorted(cp['positions'].items()):
            if w == a['vehicle_id']:
                continue
            dmin = min(_segments_distance(pose, pose, s['start_position'], s['end_position']) for s in segs)
            out.append((a['id'], w, dmin, radius[w] + radius[a['vehicle_id']]))
    return out


def _next_pending(run, w):
    own = sorted((a for a in run.pending if a.get('vehicle_id') == w), key=lambda a: (a['start'], a['end'], a['id']))
    return own[0]['id'] if own else None


def test_clearance_witness_accepted_and_rejected(stop):
    instance, run, cert, cp = stop
    pairs = _clearance_pairs(instance, run, cert, cp)
    near = next(x for x in pairs if x[2] < x[3] - 1e-6)
    far = next(x for x in pairs if x[2] > x[3] + 1e-6)
    # Accepted: the AMR held still cuts the route and its next pending action is the release.
    c = copy.deepcopy(cert)
    c['witnesses'][near[0]] = [dict(kind='clearance', vehicle=near[1], release=_next_pending(run, near[1]))]
    r = verify_order_deadlock(instance, c, copy.deepcopy(cp))
    assert r['valid'] is True, r
    # Rejected: the recomputed distance is above the threshold.
    c = copy.deepcopy(cert)
    c['witnesses'][far[0]] = [dict(kind='clearance', vehicle=far[1], release=_next_pending(run, far[1]))]
    _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')
    # Rejected: wrong release (not the next pending action of that AMR).
    c = copy.deepcopy(cert)
    c['witnesses'][near[0]] = [dict(kind='clearance', vehicle=near[1], release=near[0])]
    _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')
    # Rejected: clearance applies to movements only.
    service = next(a['id'] for a in run.pending if a['type'] not in MOVES and a.get('vehicle_id'))
    c = copy.deepcopy(cert)
    c['witnesses'][service] = [dict(kind='clearance', vehicle=near[1], release=_next_pending(run, near[1]))]
    _rejected(instance, c, cp, 'ORDER_WAIT_WITNESS_INVALID')


# ------------------------------------------------------------------ custody adapter (S1)
PORTABLE = json.loads((ROOT / 'instances/perturbations/portable_cell.json').read_text())


def copies(n):
    """n copies of the single job of the portable cell (as tests/integration/test_controller_deadlock.py)."""
    d = copy.deepcopy(PORTABLE)
    j = d['jobs'][0]
    d['jobs'] = [dict(copy.deepcopy(j), id=f'J{k}', operations=[dict(j['operations'][0], id=f'O{k}')]) for k in range(n)]
    d['horizon'] = PORTABLE['horizon'] * max(n, 1)
    return d


@pytest.fixture(scope='module')
def custody():
    from fms.simulation.controller import run
    four = Instance.model_validate(copies(4))
    res = run(four, {}, max_seconds=10, code_snapshot='0' * 64)
    assert res['status'] == 'DEADLOCK'
    proof = next(d for d in reversed(res['diagnostics']) if isinstance(d, dict) and d.get('cycle'))
    return four, proof, res['checkpoint']


def test_custody_certificate_repeated_on_history_is_accepted(custody):
    four, proof, cp = custody
    r = verify_custody_deadlock(four, copy.deepcopy(proof), copy.deepcopy(cp))
    assert r == dict(valid=True, diagnostics=[])


def test_altered_custody_certificate_is_rejected(custody):
    four, proof, cp = custody
    for change in (dict(closed_jobs=proof['closed_jobs'][:-1]), dict(closed_jobs=[]), dict(status='STALLED_ENGINE')):
        r = verify_custody_deadlock(four, dict(copy.deepcopy(proof), **change), copy.deepcopy(cp))
        assert r['valid'] is False and r['diagnostics'], change
    bad = copy.deepcopy(cp)
    bad['trace']['events'] = bad['trace']['events'][:-1]
    r = verify_custody_deadlock(four, copy.deepcopy(proof), bad)
    assert r['valid'] is False and 'CHECKPOINT_INVALID' in _codes(r)
    assert verify_custody_deadlock(four, None, cp)['valid'] is False
