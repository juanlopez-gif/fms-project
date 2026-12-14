"""P13-T09b: independent checker of order_wait stop certificates and the History adapter of S1.

The certificate is built here on the producer side (the S0 run and its interlock, as P13-T09c will
do); the checker under test must recompute the order itself and accept only a closed wait set.
"""
import copy
import json
from pathlib import Path

import pytest
import yaml
from fms.cli import load_instance, main
from fms.domain.schemas import Instance
from fms.simulation.plan_execution import ShiftExecution
from fms.validation.order_deadlock import verify_custody_deadlock, verify_order_deadlock
from fms.validation.spacetime import plan_digest
from fms.validation.spatial import TOL, _segments_distance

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
                 '--instance', str(ROOT / 'instances/demo/cell_d05.yaml'), '--out', str(out)]) == 0
    return load_instance(ROOT / 'instances/demo/cell_d05.yaml'), json.loads((out / 'plan.json').read_text())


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
    """M2 (edge already left) is rejected. Note (P13-T09b2): with the release rule of the contract,
    'release == occ.release(v, i) and release in pending' already implies 'not left', so dropping the
    explicit 'not left' test is an equivalent mutant; this test documents the rejection, it cannot
    isolate that clause."""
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


# ------------------------------------------------------------------ isolating cases (P13-T09b2)
# Each case below breaks exactly one condition of the rejection list, so removing that single check
# from the checker makes the test fail (verification of P13-T09b2, cycle 1: mutants V2, V5, V8, V9,
# V13, V16, V24, V25, V26 and V27 survived the previous tests).

def _only(instance, cert, cp, p, w):
    c = copy.deepcopy(cert)
    c['witnesses'][p] = [w]
    return verify_order_deadlock(instance, c, copy.deepcopy(cp))


def _release(il, v, i):
    items = il.items[v]
    return items[i + 1]['id'] if items[i + 1]['kind'] == 'action' else items[i]['id']


def test_isolated_future_event_is_rejected(stop):
    """Pending actions re-timed after the stop tick (same order, plan re-digested): only FUTURE_EVENT."""
    instance, _, cert, cp = stop
    pend = set(cert['pending'])
    c = copy.deepcopy(cert)
    plan = c['plan']
    rows = [x for x in plan['actions'] if x['id'] in pend]
    rows += [x for x in plan['vehicle_timeline'] if x.get('type') == 'EMPTY_MOVE' and x['id'] in pend]
    shift = c['tick'] + 1 - min(x['start'] for x in rows)
    assert max(x['end'] for x in rows) + shift <= instance.horizon
    for x in rows:
        x['start'] += shift
        x['end'] += shift
    keys = pend | {'timeline/' + x for x in pend}
    for seg in plan['trajectories']:
        if seg.get('action_id') in keys:
            seg['start'] += shift
            seg['end'] += shift
    c['plan_digest'] = plan_digest(plan)
    r = verify_order_deadlock(instance, c, copy.deepcopy(cp))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_FUTURE_EVENT'}, r


def test_isolated_immediate_predecessor_already_finished_is_rejected(stop):
    instance, run, cert, cp = stop
    done = set(cert['completed'])
    p, q = next((p, q) for p in cert['pending'] for q in sorted(run.after[p]) if q in done)
    r = _only(instance, cert, cp, p, dict(kind='resource', predecessor=q))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_WITNESS_INVALID'}, r


def test_isolated_nonexistent_interlock_edge_with_correct_pending_release_is_rejected(stop):
    instance, run, cert, cp = stop
    il = run.interlock
    pend = set(cert['pending'])
    found = None
    for a in run.pending:
        if not a.get('vehicle_id'):
            continue
        vid = a['vehicle_id']
        _, k = il.index[a['id']]
        for v in sorted(il.items):
            if v == vid:
                continue
            for i in range(len(il.items[v]) - 1):
                if (v, i) in il.preds[(vid, k)] or (v, i) in il.preds[(vid, k + 1)] or il._left(run, v, i, set()):
                    continue
                if _release(il, v, i) in pend:
                    found = (a['id'], v, i, _release(il, v, i))
                    break
            if found:
                break
        if found:
            break
    assert found
    r = _only(instance, cert, cp, found[0], dict(kind='interlock', vehicle=found[1], occupation=found[2], release=found[3]))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_WITNESS_INVALID'}, r


def test_isolated_genuine_interlock_edge_with_wrong_pending_release_is_rejected(stop):
    instance, _, cert, cp = stop
    p, w = next((p, w) for p, ws in sorted(cert['witnesses'].items()) for w in ws if w['kind'] == 'interlock')
    assert _only(instance, cert, cp, p, w)['valid'] is True
    other = next(x for x in cert['pending'] if x != w['release'])
    r = _only(instance, cert, cp, p, dict(w, release=other))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_WITNESS_INVALID'}, r


def test_isolated_hold_invalid_is_rejected(stop, monkeypatch):
    """An authentic checkpoint whose hold to the horizon fails: HOLD_INVALID for both checkers."""
    import fms.validation.perturbations as vp
    instance, _, cert, cp = stop
    real = vp.verify_hold

    def broken_hold(inst, checkpoint):
        report = real(inst, checkpoint)
        assert report['checkpoint_valid'] is True
        return dict(report, valid=False, diagnostics=[dict(reason='hold fails')])

    monkeypatch.setattr(vp, 'verify_hold', broken_hold)
    r = verify_order_deadlock(instance, copy.deepcopy(cert), copy.deepcopy(cp))
    assert r['valid'] is False and _codes(r) == {'HOLD_INVALID'}, r
    r = verify_custody_deadlock(instance, dict(status='DEADLOCK', pending=list(cert['pending']), closed_jobs=[]),
                                copy.deepcopy(cp))
    assert r['valid'] is False and _codes(r) == {'HOLD_INVALID'}, r


def test_isolated_custody_replay_not_deadlock_is_rejected(stop):
    """Custody certificate over a state that is not a custody DEADLOCK, with the closed set it repeats."""
    instance, _, cert, cp = stop
    proof = dict(status='DEADLOCK', pending=list(cert['pending']), closed_jobs=[], cycle=['x', 'x'])
    r = verify_custody_deadlock(instance, proof, copy.deepcopy(cp))
    assert r['valid'] is False and _codes(r) == {'CUSTODY_NOT_DEADLOCK'}, r


def test_isolated_interlock_without_declared_perturbation_is_rejected(cell):
    """(a) applies only under a declared perturbation: the same edge is accepted under delay_low and
    rejected under a nominal (all-zero) configuration at the same tick."""
    instance, plan = cell
    zero = dict(process=UNI(0, 0), handling=UNI(0, 0), transport=UNI(0, 0), seed=0, realization_key='job_sequence')
    il = ShiftExecution(instance, plan, copy.deepcopy(DELAY_LOW)).interlock
    p, w = None, None
    for a in ShiftExecution(instance, plan, copy.deepcopy(DELAY_LOW)).pending:
        if a.get('vehicle_id'):
            _, k = il.index[a['id']]
            edge = next(((v, i) for n in (k, k + 1) for v, i in sorted(il.preds[(a['vehicle_id'], n)])), None)
            if edge:
                p, w = a['id'], dict(kind='interlock', vehicle=edge[0], occupation=edge[1], release=_release(il, *edge))
                break
    assert p

    def verdict(config):
        run = ShiftExecution(instance, plan, copy.deepcopy(config))
        assert (run.interlock is None) == (config is zero)
        cp = run.c.checkpoint()
        assert cp['timestamp'] == 0
        cert = dict(kind='order_wait', schema_version=1, strategy='S0', tick=0, plan=plan,
                    plan_digest=plan_digest(plan), completed=[], active=[],
                    pending=sorted(a['id'] for a in run.pending), witnesses={p: [w]}, scope='test')
        r = verify_order_deadlock(instance, cert, cp)
        assert r['valid'] is False
        return [d for d in r['diagnostics'] if d['code'] == 'ORDER_WAIT_WITNESS_INVALID' and p in d['detail']]

    assert verdict(DELAY_LOW) == []
    assert len(verdict(zero)) == 1


def test_isolated_witness_for_a_non_pending_action_is_rejected(stop):
    instance, _, cert, cp = stop
    c = copy.deepcopy(cert)
    c['witnesses'][cert['completed'][0]] = [dict(kind='resource', predecessor=cert['pending'][0])]
    r = verify_order_deadlock(instance, c, copy.deepcopy(cp))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_WITNESS_INVALID'}, r


def test_isolated_completed_or_active_mismatch_is_rejected(stop):
    instance, _, cert, cp = stop
    for change in (dict(completed=cert['completed'][1:]), dict(active=[cert['pending'][0]])):
        r = verify_order_deadlock(instance, dict(copy.deepcopy(cert), **change), copy.deepcopy(cp))
        assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_STATE_MISMATCH'}, (change, r)


def test_isolated_clearance_just_above_the_threshold_is_rejected(stop):
    """A held AMR less than one unit beyond the sum of radii and margins is not a clearance witness."""
    instance, run, cert, cp = stop
    p, v, dmin, limit = next(x for x in _clearance_pairs(instance, run, cert, cp) if x[3] + 1e-6 < x[2] < x[3] + 1.0)
    r = _only(instance, cert, cp, p, dict(kind='clearance', vehicle=v, release=_next_pending(run, v)))
    assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_WITNESS_INVALID'}, r



class _IdleProbe(ShiftExecution):
    """Records (certificate, checkpoint) of every idle wait: nothing active, no pending planned start
    after the tick, and the policy waits for a future event."""

    def __init__(self, instance, plan, config):
        super().__init__(instance, plan, config)
        self.plan_, self.idle = plan, []

    def _next_event(self, t):
        nxt = super()._next_event(t)
        if not self.active and self.pending and nxt is not None and not any(a['start'] > t for a in self.pending):
            self.c.pending_segments = []
            self.idle.append((_certificate(self, self.plan_), self.c.checkpoint()))
        return nxt


@pytest.mark.parametrize('late', ['window', 'calendar'])
def test_isolated_late_unavailability_end_is_a_future_event(cell, late):
    """Cycle 2 (N9, N10): the end of a late unavailability window [399, 400) of M0 (configuration) or of a
    machine calendar (instance) is the only future event of an idle wait: exactly FUTURE_EVENT there, and
    the genuine certificate of the same run is accepted once past it."""
    instance, plan = cell
    config = copy.deepcopy(DELAY_LOW)
    con = lambda a: {'distribution': 'constant', 'minimum': a, 'maximum': a}
    if late == 'window':
        config['machine_unavailable'] = [dict(resource_id='M0', start=con(399), duration=con(1))]
    else:
        raw = yaml.safe_load((ROOT / 'instances/demo/cell_d05.yaml').read_text())
        raw['machines'][0]['calendar'] = [dict(start=399, end=400)]
        instance = Instance.model_validate(raw)
    run = _IdleProbe(instance, plan, config)
    run.run()
    assert run.idle
    for c, cp in run.idle:
        r = verify_order_deadlock(instance, c, cp)
        assert r['valid'] is False and _codes(r) == {'ORDER_WAIT_FUTURE_EVENT'}, r
    run.c.pending_segments = []
    assert verify_order_deadlock(instance, _certificate(run, plan), run.c.checkpoint())['valid'] is True


def test_isolated_interlock_edge_needs_spatial_clash_and_nominal_order(stop):
    """Cycle 2 (N24, N23): interlock witnesses that are not left and carry their correct pending release,
    but (A) are ordered in nominal time without a spatial clash or (B) clash but overlap in nominal time,
    are not (a) edges: every one is rejected. The geometry is recomputed here."""
    instance, run, cert, cp = stop
    il, pend = run.interlock, set(cert['pending'])
    radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
    tol = max(TOL, getattr(getattr(instance, 'spatial_config', None), 'tolerance', TOL))

    def clash(x, y, lim):
        return (x['place'] is not None and x['place'] == y['place']) or any(
            _segments_distance(p, q, r, s) <= lim + tol for p, q in x['route'] for r, s in y['route'])
    cands = {'A': [], 'B': []}
    for a in (a for a in run.pending if a.get('vehicle_id')):
        vid, (_, k) = a['vehicle_id'], il.index[a['id']]
        for v in sorted(set(il.items) - {vid}):
            for i, x in enumerate(il.items[v][:-1]):
                rel = _release(il, v, i)
                if rel not in pend or il._left(run, v, i, set()) or any((v, i) in il.preds[(vid, n)] for n in (k, k + 1)):
                    continue
                kinds = set()
                for y in (il.items[vid][k], il.items[vid][k + 1]):
                    first = x['end'] <= y['start'] and not y['end'] <= x['start']
                    apart = x['end'] <= y['start'] or y['end'] <= x['start']
                    hit = clash(x, y, radius[v] + radius[vid])
                    kinds |= ({'A'} if first and not hit else set()) | ({'B'} if hit and not apart else set())
                for kind in kinds:
                    cands[kind].append((a['id'], dict(kind='interlock', vehicle=v, occupation=i, release=rel)))
    for kind, rows in cands.items():
        assert rows, kind
        ws = {}
        for p, w in rows:
            ws.setdefault(p, []).append(w)
        r = verify_order_deadlock(instance, dict(copy.deepcopy(cert), witnesses=ws), copy.deepcopy(cp))
        bad = [d for d in r['diagnostics'] if d['code'] == 'ORDER_WAIT_WITNESS_INVALID']
        assert len(bad) == len(rows), (kind, len(rows), len(bad))

# ------------------------------------------------------------------ custody adapter (S1)
PORTABLE = json.loads((ROOT / 'instances/perturbations/portable_cell_d05.json').read_text())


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
