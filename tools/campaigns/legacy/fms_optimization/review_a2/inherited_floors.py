"""Replay the C1 floor chain starting from an independently derived floor."""

import json
from pathlib import Path

from ortools.sat.python import cp_model

from audit import ARCHIVED, OLD_PLANS, OUT, SNAPSHOT, c1, fingerprint, read, reconstruct
from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve


def solve(artifact, built, settings, expected, score=None):
    assert not built.model.validate()
    model = built.model.proto.SerializeToString(deterministic=True)
    assert artifact.read_bytes() == model
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = settings['workers']
    solver.parameters.random_seed = settings['seed']
    solver.parameters.max_time_in_seconds = settings['seconds']
    outcome = budgeted_solve(solver, built.model, root=Path.cwd())
    assert outcome.invoked, outcome.reason
    observed = solver.status_name(outcome.status)
    row = dict(artifact=str(artifact), sha256=fingerprint(model), status=observed,
               cp_seconds=solver.wall_time, **settings)
    print(json.dumps(row), flush=True)
    assert observed == expected
    if score is not None:
        assert solver.value(built.makespan) == solver.best_objective_bound == score
        row['relaxation_optimum'] = score
    return row


def parameters(record):
    return {**{key: record[key] for key in ('workers', 'seed')}, 'seconds': record['requested_seconds']}


def check_cell():
    ladder = ARCHIVED/'ladder_cell'
    checkpoint = read(ladder/'checkpoint.json')
    bundle = read(OLD_PLANS/'cell/bundle.json')
    inst = Instance.model_validate(bundle['instance'])
    floor = c1.ordered_mission_bound(inst, max_seconds=0)['lower_bound_ticks']
    assert checkpoint['initial_bound']['lower_bound_ticks'] == floor
    reports = []
    for step in checkpoint['steps']:
        record = step['solver']
        if record['status'] != 'INFEASIBLE':
            continue
        assert floor == step['prior_floor_ticks']
        ceiling = step['ceiling_ticks']
        built = reconstruct(inst, floor, ceiling, bundle['plan'])
        reports.append(solve(ladder/step['proto_file'], built, parameters(record), 'INFEASIBLE'))
        floor = ceiling+1
        assert floor == step['proved_floor_ticks']
    upper_step = ARCHIVED/'extended_next_cell'
    info = read(upper_step/'result.json')
    assert info['parent_sha256'] == fingerprint((ladder/'checkpoint.json').read_bytes())
    assert info['prior_lower_ticks'] == floor and info['ceiling_ticks']+1 == info['lower_bound_ticks']
    built = reconstruct(inst, floor, info['ceiling_ticks'], bundle['plan'])
    reports.append(solve(upper_step/'model.pb', built, parameters(info), 'INFEASIBLE'))
    floor = info['lower_bound_ticks']
    full = ARCHIVED/'full_objective_cell'
    info = read(full/'result.json')
    assert info['prior_proof_sha256'] == fingerprint((upper_step/'result.json').read_bytes())
    assert floor == info['inherited_lower_ticks']
    built = reconstruct(inst, floor, info['validated_upper_ticks'], bundle['plan'])
    reports.append(solve(full/'model.pb', built, parameters(info), 'OPTIMAL', 92))
    return {'floor': 92, 'replays': reports}


if __name__ == '__main__':
    assert snapshot(Path.cwd()) == SNAPSHOT
    result = {'cell': check_cell()}
    (OUT/'inherited_floors.json').write_text(json.dumps(result, sort_keys=True, indent=2)+'\n')
