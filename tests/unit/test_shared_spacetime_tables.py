"""Shared collision table of the joint reference model (P15-T05a).

(a) the stored code runs decode to exactly the brute-force conflict pairs;
(b) the reference optimum still equals the exhaustive enumeration when collisions decide;
(c) the collision constraints no longer grow with the forbidden-pair count at every tick.
"""
import copy
import itertools
import random
from pathlib import Path

import pytest
from ortools.sat.python import cp_model

from fms.domain.schemas import Instance, load_instance
from fms.routing import spacetime_model
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import conflict, expand_graph, solve
from fms.routing.spacetime_tables import CollisionTable, collision_table
from fms.simulation.spacetime_replay import verify_bundle
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).parents[2]
TINY = ROOT / 'instances/tiny'


def with_blocker(position):
    raw = load_instance(TINY / 'p6_joint_d05.json').model_dump()
    if position is not None:
        blocker = copy.deepcopy(raw['vehicles'][0])
        blocker.update(id='blocker', initial_position=position, initial_location_ref=None,
                       compatible_load_classes=['unused'])
        raw['vehicles'].append(blocker)
    return Instance.model_validate(raw)


def automata(instance):
    return {v.id: expand_graph(instance, v, build_graph(instance, v)) for v in instance.vehicles}


def brute(ta, tb, radius, tol):
    return {(i, j) for i, a in enumerate(ta) for j, b in enumerate(tb) if conflict(a, b, radius, tol)}


def decoded(table):
    pairs = list(table.forbidden_pairs())
    assert len(pairs) == len(set(pairs)), 'duplicate pairs'
    return set(pairs)


PAIR_CASES = [
    ('blocker', lambda: with_blocker([2., 1.])),
    ('parallel', lambda: load_instance(TINY / 'parallel_two_jobs_d05.json')),
    ('handoff', lambda: load_instance(TINY / 'mission_handoff_d05.json')),
    ('static_blocker', lambda: load_instance(TINY / 'parallel_static_blocker_d05.json')),
]


@pytest.mark.parametrize('name,make', PAIR_CASES, ids=[c[0] for c in PAIR_CASES])
def test_forbidden_pairs_equal_brute_force_conflict(name, make):
    instance = make()
    auto = automata(instance)
    tol = max(1e-8, instance.spatial_config.tolerance)
    rng = random.Random(20261223)
    nonempty = 0
    for v, w in itertools.permutations(instance.vehicles, 2):
        radius = v.profile.radius + v.profile.margin + w.profile.radius + w.profile.margin
        ta, tb = auto[v.id]['transitions'], auto[w.id]['transitions']
        variants = [(ta, tb)]
        for _ in range(3):
            sa = rng.sample(ta, max(1, len(ta) // 2))
            sb = rng.sample(tb, max(1, len(tb) // 3))
            variants.append((sa, sb))
        for sa, sb in variants:
            want = brute(sa, sb, radius, tol)
            nonempty += bool(want)
            assert decoded(collision_table(sa, sb, radius, tol)) == want
    assert nonempty > 0


def test_runs_are_maximal_and_order_of_pair_matters():
    instance = with_blocker([2., 1.])
    auto = automata(instance)
    v, w = instance.vehicles
    radius = 2 * (v.profile.radius + v.profile.margin)
    tol = max(1e-8, instance.spatial_config.tolerance)
    ta = auto[v.id]['transitions']
    tb = auto[w.id]['transitions'][: max(1, len(auto[w.id]['transitions']) // 2)]
    assert len(ta) != len(tb)
    forward = collision_table(ta, tb, radius, tol)
    backward = collision_table(tb, ta, radius, tol)
    assert decoded(backward) == {(j, i) for i, j in decoded(forward)}
    lengths = [end - start for start, end in forward.runs]
    assert min(lengths) == 1 and max(lengths) > 1
    for (s0, e0), (s1, e1) in zip(forward.runs, forward.runs[1:]):
        assert s0 < e0 < s1 < e1


def test_empty_table_adds_nothing():
    far = [dict(start_position=[0., 0.], end_position=[0., 0.])]
    other = [dict(start_position=[50., 0.], end_position=[50., 0.]),
              dict(start_position=[0., 50.], end_position=[0., 50.])]
    table = collision_table(far, other, 1.0, 1e-8)
    assert not table and list(table.forbidden_pairs()) == []
    model = cp_model.CpModel()
    a = [model.new_int_var(0, 0, 'a')]
    b = [model.new_int_var(0, 1, 'b')]
    before = len(model.proto.constraints)
    table.add_to_model(model, a, b, 'c')
    assert len(model.proto.constraints) == before and len(model.proto.variables) == 2


def test_cumulative_encoding_admits_exactly_the_allowed_assignments():
    # 3 x 4 codes: an isolated pair, a run crossing a row boundary and a final code.
    table = CollisionTable(3, 4, [(1, 2), (3, 6), (11, 12)])
    forbidden = set(table.forbidden_pairs())
    assert forbidden == {(0, 1), (0, 3), (1, 0), (1, 1), (2, 3)}
    for horizon in (1, 2, 3):
        model = cp_model.CpModel()
        a = [model.new_int_var(0, 2, f'a{t}') for t in range(horizon)]
        b = [model.new_int_var(0, 3, f'b{t}') for t in range(horizon)]
        table.add_to_model(model, a, b, 'c')
        found = set()

        class Collect(cp_model.CpSolverSolutionCallback):
            def on_solution_callback(self):
                found.add(tuple((self.value(x), self.value(y)) for x, y in zip(a, b)))

        solver = cp_model.CpSolver()
        solver.parameters.enumerate_all_solutions = True
        solver.parameters.num_search_workers = 1
        solver.solve(model, Collect())
        allowed = [p for p in itertools.product(range(3), range(4)) if p not in forbidden]
        assert found == set(itertools.product(allowed, repeat=horizon))


@pytest.mark.parametrize('position,expected', [
    (None, ('OPTIMAL', 12, 4)),
    ([2., 1.], ('OPTIMAL', 14, 6)),
    ([4., 1.], ('OPTIMAL', 14, 6)),
    ([3., 1.], ('INFEASIBLE', None, None)),
    ([2., 2.], ('OPTIMAL', 12, 4)),
])
def test_reference_optimum_matches_exhaustive_enumeration(position, expected):
    instance = with_blocker(position)
    graphs = {v.id: build_graph(instance, v) for v in instance.vehicles}
    oracle = enumerate_joint(instance, graphs, max_seconds=30)
    assert oracle['exhaustive'], oracle
    want = (oracle['status'], oracle['objective'],
            oracle['secondary_objective'] if oracle['status'] == 'OPTIMAL' else None)
    assert want == expected
    plan = solve(instance, graphs=graphs, root=ROOT)
    got = (plan.status, plan.objective, plan.movement_objective if plan.status == 'OPTIMAL' else None)
    assert got == want, plan.diagnostics
    if plan.status == 'OPTIMAL':
        report = verify_bundle(instance, plan)['report']
        assert report['executable'], report['diagnostics']


def _exported(model, tmp_path):
    target = tmp_path / 'model.pb'
    assert model.export_to_file(str(target))
    return target.read_bytes()


def _model_bytes(instance, graphs, tmp_path):
    return _exported(spacetime_model.build_model(instance, graphs, max_build_seconds=600).model, tmp_path)


def test_collision_constraints_do_not_repeat_the_table_per_tick(monkeypatch, tmp_path):
    base = load_instance(TINY / 'parallel_two_jobs_d05.json').model_dump()
    sizes = {}
    for horizon in (100, 400):
        raw = dict(base, horizon=horizon)
        instance = Instance.model_validate(raw)
        graphs = {v.id: build_graph(instance, v) for v in instance.vehicles}
        full = _model_bytes(instance, graphs, tmp_path)
        assert full == _model_bytes(instance, graphs, tmp_path)
        with monkeypatch.context() as patch:
            patch.setattr(spacetime_model, 'collision_table',
                          lambda ta, tb, *args, **kwargs: CollisionTable(len(ta), len(tb), []))
            sizes[horizon] = len(full) - len(_model_bytes(instance, graphs, tmp_path))
    instance = Instance.model_validate(dict(base, horizon=400))
    auto = automata(instance)
    v, w = instance.vehicles
    radius = v.profile.radius + v.profile.margin + w.profile.radius + w.profile.margin
    pairs = sorted(brute(auto[v.id]['transitions'], auto[w.id]['transitions'], radius,
                         max(1e-8, instance.spatial_config.tolerance)))
    one_tick = cp_model.CpModel()
    x = one_tick.new_int_var(0, len(auto[v.id]['transitions']), 'x')
    y = one_tick.new_int_var(0, len(auto[w.id]['transitions']), 'y')
    one_tick.add_forbidden_assignments([x, y], pairs)
    per_tick_table = len(_exported(one_tick, tmp_path))
    growth_per_tick = (sizes[400] - sizes[100]) / 300
    assert sizes[100] > 0
    print(f'collision bytes H=100 {sizes[100]} H=400 {sizes[400]} per tick {growth_per_tick:.1f}; '
          f'per-tick table {per_tick_table}')
    assert growth_per_tick < 200 < per_tick_table / 4
