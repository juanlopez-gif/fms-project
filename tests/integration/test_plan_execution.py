"""P13-T02b: the simulated controller executes a supplied FLEET_SPATIAL plan."""
import json
from pathlib import Path

import pytest
from fms.cli import main, load_instance
from fms.simulation.plan_execution import plan_actions, run_plan
from fms.validation.perturbations import verify_checkpoint, verify_execution, verify_hold
from fms.validation.spacetime import plan_digest

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'instances/demo/cell.yaml'
NOMINAL = dict(seed=5, observation=dict(distribution='uniform', minimum=0, maximum=8), lost_ack=True, duplicate_submit=True)
DELAYED = dict(seed=17, process=dict(distribution='uniform', minimum=1, maximum=3))


@pytest.fixture(scope='module')
def canonical(tmp_path_factory):
    out = tmp_path_factory.mktemp('plan') / 'solve'
    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
                 '--instance', str(CELL), '--out', str(out)]) == 0
    plan_path = out / 'plan.json'
    return load_instance(CELL), json.loads(plan_path.read_text()), plan_path


def _planned(plan):
    return {a['id']: a for a in plan_actions(plan)}


def _starts_on_plan(trace, plan):
    planned = _planned(plan)
    starts = [e for e in trace['events'] if e['type'] == 'START']
    return starts and all(e['action']['id'] in planned and e['timestamp'] == planned[e['action']['id']]['start']
                          == e['action']['start'] for e in starts)


def test_nominal_execution_reproduces_plan_with_simultaneous_actions(canonical):
    instance, plan, _ = canonical
    receipt = run_plan(instance, plan, NOMINAL)
    assert receipt['status'] == 'FEASIBLE' and receipt['executable']
    bundle = receipt['bundle']
    assert verify_execution(instance, bundle)['executable'] is True
    assert plan_digest(bundle['plan']) == plan_digest(plan) and bundle['plan'] == plan
    assert bundle['trace']['status'] == 'COMPLETED'
    assert _starts_on_plan(bundle['trace'], plan)
    started = {e['action']['id'] for e in bundle['trace']['events'] if e['type'] == 'START'}
    assert started == set(_planned(plan))
    # EMPTY_MOVE physical actions carry their timeline row id, without prefix.
    rows = {r['id'] for r in plan['vehicle_timeline'] if r['type'] == 'EMPTY_MOVE'}
    assert rows and rows <= started and not any(i.startswith('timeline/') for i in started)
    # Simultaneous execution, not serialization.
    assert max(len(s['active']) for s in bundle['trace']['snapshots']) >= 2
    # One physical start per order despite lost acknowledgements and duplicate submits.
    acks = receipt['acknowledgements']
    assert all(sum(a['order_id'] == c['order_id'] and a['status'] == 'started' for a in acks) == 1
               for c in receipt['commands'])
    assert {r['reason'] for r in receipt['retries']} == {'duplicate', 'ack_lost'}
    assert receipt['observations'] and verify_checkpoint(instance, receipt['checkpoint'])['valid']
    assert receipt['checkpoint']['stopped'] is False and not receipt['safe_stops']


def test_deviation_holds_without_retiming(canonical):
    instance, plan, _ = canonical
    receipt = run_plan(instance, plan, DELAYED)
    assert receipt['status'] == 'SAFE_STOP' and not receipt['executable'] and 'bundle' not in receipt
    trace = receipt['actual_trace']
    assert trace['status'] != 'COMPLETED' and _starts_on_plan(trace, plan)
    (stop,) = receipt['safe_stops']
    late = stop['reason'].split()[2]
    assert stop['reason'].startswith('PLAN_DEVIATION') and late in {a['id'] for a in plan['actions']}
    assert stop['nonpreemptive'] and not stop['retained_state']['active']
    assert stop['timestamp'] == _planned(plan)[late]['end'] < stop['drained_at']
    # Nothing starts at or after the deviation tick; begun work drains.
    assert all(e['timestamp'] < stop['timestamp'] for e in trace['events'] if e['type'] == 'START')
    assert set(stop['state']['active']) and all(
        any(e['type'] == 'END' and e['action']['id'] == aid for e in trace['events']) for aid in stop['state']['active'])
    assert receipt['safe_stop_report']['valid'] is True
    assert verify_hold(instance, receipt['checkpoint'])['valid'] is True
    assert receipt['checkpoint']['stopped'] is False


def test_execution_is_deterministic(canonical):
    instance, plan, _ = canonical
    for config in (NOMINAL, DELAYED):
        a, b = run_plan(instance, plan, config), run_plan(instance, plan, config)
        for key in ('actual_trace', 'checkpoint', 'safe_stops', 'commands', 'acknowledgements', 'observations'):
            assert json.dumps(a[key], sort_keys=True) == json.dumps(b[key], sort_keys=True)
        if 'bundle' in a:
            assert json.dumps(a['bundle'], sort_keys=True) == json.dumps(b['bundle'], sort_keys=True)
            assert a['metrics'] == b['metrics']


def test_cli_publishes_and_rejects(canonical, tmp_path):
    instance, plan, plan_path = canonical
    nominal = tmp_path / 'nominal.json'; nominal.write_text(json.dumps(NOMINAL))
    delayed = tmp_path / 'delayed.json'; delayed.write_text(json.dumps(DELAYED))
    base = ['simulate', '--instance', str(CELL), '--plan', str(plan_path)]
    assert main(base + ['--perturbations', str(nominal), '--out', str(tmp_path / 'a')]) == 0
    for name in ('perturbation_bundle.json', 'actual_trace.json', 'metrics.json', 'commands.jsonl',
                 'observations.jsonl', 'safe_stops.jsonl', 'checkpoint.json'):
        assert (tmp_path / 'a' / name).exists(), name
    assert main(base + ['--perturbations', str(delayed), '--out', str(tmp_path / 'b')]) == 4
    assert json.loads((tmp_path / 'b/replay_report.json').read_text())['valid'] is True
    assert (tmp_path / 'b/checkpoint.json').exists()
    assert 'PLAN_DEVIATION' in (tmp_path / 'b/safe_stops.jsonl').read_text()

    def rejected(args, out):
        assert main(args + ['--out', str(tmp_path / out)]) == 2
        assert not (tmp_path / out).exists() or not any((tmp_path / out).iterdir())
    rejected(base + ['--perturbations', str(nominal), '--replan'], 'r1')
    rejected(base + ['--checkpoint', str(tmp_path / 'a/checkpoint.json')], 'r2')
    fail = tmp_path / 'fail.json'; fail.write_text(json.dumps(dict(seed=5, fail_action_type='PROCESS')))
    rejected(base + ['--perturbations', str(fail)], 'r3')
    rejected(['simulate', '--instance', str(ROOT / 'instances/tiny/p3_single.yaml'), '--plan',
              str(ROOT / 'instances/regression/p4_fleet_plan.json'), '--perturbations', str(nominal)], 'r4')
    bad = dict(plan, actions=[dict(a) for a in plan['actions']]); bad['actions'][0]['end'] += 1
    bad_path = tmp_path / 'bad.json'; bad_path.write_text(json.dumps(bad))
    rejected(['simulate', '--instance', str(CELL), '--plan', str(bad_path), '--perturbations', str(nominal)], 'r5')
    # Residual mode still requires explicit --replan.
    rejected(['simulate', '--instance', str(CELL), '--perturbations', str(nominal)], 'r6')
