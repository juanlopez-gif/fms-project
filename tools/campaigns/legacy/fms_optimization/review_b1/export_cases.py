"""Export reviewed traces using the clean candidate and compute separate UI expectations."""

from hashlib import sha256
import json
from pathlib import Path

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.simulation.portability import export_run
from fms.simulation.spacetime_replay import validate_bundle
from fms.validation.perturbations import verify_checkpoint
from fms.visualization.spatial import export_spatial


REVIEW = Path(__file__).resolve().parent
PHASE = REVIEW.parent
PREVIOUS = PHASE.parent/'mission_certification'
CLOSED = PREVIOUS/'mission_release_worktree/artifacts/qualification/release_core_v1'
FIXTURES = PREVIOUS/'worktree/artifacts/animation_inputs'
EXPECTED_SNAPSHOT = '90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22'


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def expected_from_plan(bundle):
    plan = bundle['plan']
    delivered = max(a['end'] for a in plan['actions'] if a['type'] == 'D_sink')
    # Independently track mandatory activities with plan action durations and
    # active segments. The terminal reservation remains in the geometry.
    mobile = [s['end'] for s in bundle['trajectories']['segments']
              if s['type'] in {'MOVE', 'EMPTY_MOVE', 'SERVICE', 'TURN'}]
    return {
        'makespan': delivered, 'operational_end': max([delivered, *mobile]),
        'visual_end': max([delivered, *mobile]), 'complete': True,
        'status': 'COMPLETED', 'movement': plan['movement_objective'],
    }


def main():
    assert snapshot(Path.cwd()) == EXPECTED_SNAPSHOT
    out = REVIEW/'views'
    out.mkdir(exist_ok=False)
    files = {
        'cell': PHASE/'evidence/operational_v3_cell_cold/bundle.json',
        'expanded': PHASE/'evidence/operational_v4_expanded_warm/bundle.json',
        'interleaving': CLOSED/'interleaving/bundle.json',
        'handoff': CLOSED/'handoff/bundle.json',
        'detour': CLOSED/'interleaving_detour/bundle.json',
        **{name: FIXTURES/f'{name}.json' for name in ('short_lot', 'joint_parking', 'failure', 'no_activity', 'quarter_tick')},
    }
    cases = {}
    for name, path in files.items():
        sha_before = sha(path)
        raw = read(path)
        dest = out/name
        if 'receipt' in raw:
            receipt = raw['receipt']
            instance = Instance.model_validate(raw['instance'])
            assert verify_checkpoint(instance, receipt['checkpoint'])['valid']
            export_run(receipt, dest, instance=instance)
            if receipt['actual_trace']['status'] == 'COMPLETED':
                bundle = receipt['bundle']
                expect = expected_from_plan(bundle)
            else:
                prefix = receipt['actual_trace']
                recorded = [prefix['initial_state'], *prefix['snapshots']]
                last = max(state['timestamp'] for state in recorded)
                assert last == receipt['checkpoint']['timestamp']
                expect = dict(makespan=None, operational_end=None, complete=False,
                              visual_end=last, status=prefix['status'])
        else:
            instance = validate_bundle(raw)
            export_spatial(instance, raw['trajectories'], raw['trace'], raw['report'], dest)
            expect = expected_from_plan(raw)
        assert sha(path) == sha_before
        cases[name] = dict(expected=expect, horizon=instance.horizon, unit=instance.time_unit.seconds_per_tick,
                           input=str(path), input_sha256=sha_before,
                           outputs={f: sha(dest/f) for f in ('animation.html', 'gantt.svg', 'snapshot.png')})
    (out/'manifest.json').write_text(json.dumps(dict(snapshot=EXPECTED_SNAPSHOT, cases=cases), indent=2)+'\n')
    print(json.dumps({name: row['expected'] for name, row in cases.items()}, indent=2))


if __name__ == '__main__':
    main()
