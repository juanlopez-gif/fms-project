"""Independent tiny-layout certificates; no outer-search implementation used."""
import json
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.routing.graph import build_graph
from fms.routing.spacetime_model import solve
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).parents[2]
SCENARIOS = ('design', 'heldout_longer', 'heldout_fractional')
CANDIDATES = ('left', 'center', 'right')
# Six handling ticks, conservative processing/release ticks, and two
# loaded journeys: ceil(2 +/- .5) + ceil(2 -/+ .5). No fitted outputs.
EXPECTED = {'design': (13, 12, 13), 'heldout_longer': (15, 14, 15),
            'heldout_fractional': (14, 13, 14)}


def fixture(scenario, candidate):
    return load_instance(ROOT / 'instances/tiny' /
                         f'layout_{scenario}_{candidate}_d05.json')


@pytest.mark.parametrize('scenario', SCENARIOS)
@pytest.mark.parametrize('candidate', CANDIDATES)
def test_every_layout_candidate_matches_independent_joint_certificate(scenario, candidate):
    instance = fixture(scenario, candidate)
    graphs = {v.id: build_graph(instance, v) for v in instance.vehicles}
    reference = enumerate_joint(instance, graphs)
    assert reference['status'] == 'OPTIMAL' and reference['exhaustive']
    expected = EXPECTED[scenario][CANDIDATES.index(candidate)]
    assert reference['objective'] == expected
    plan = solve(instance, graphs=graphs, root=ROOT)
    assert plan.status == 'OPTIMAL' and plan.lexicographic_optimal
    assert plan.objective == reference['objective']
    assert plan.movement_objective == reference['secondary_objective']


def test_layout_fixture_resources_and_scenario_roles_are_preserved():
    manifest = json.loads((ROOT/'instances/tiny/layout_manifest_d05.json').read_text())
    assert set(manifest['design_ids']).isdisjoint(manifest['evaluation_ids'])
    base = fixture('design', 'center').model_dump()
    families = ('machines', 'arms', 'vehicles', 'buffers', 'docks', 'parking_slots')
    for scenario in SCENARIOS:
        for candidate in CANDIDATES:
            data = fixture(scenario, candidate).model_dump()
            for family in families:
                assert {r['id']: r.get('capacity') for r in data[family]} == {
                    r['id']: r.get('capacity') for r in base[family]}
            assert data['vehicles'] == base['vehicles']
            assert data['policies'] == base['policies']
            assert data['horizon'] == base['horizon']
            assert data['solver_config'] == base['solver_config']


def test_applied_candidates_match_independently_authored_geometric_fixtures():
    from fms.layout.candidates import LayoutCandidate, apply_candidate
    manifest = json.loads((ROOT/'instances/tiny/layout_manifest_d05.json').read_text())
    for scenario in SCENARIOS:
        base = fixture(scenario, 'center')
        for raw in manifest['candidates']:
            candidate = LayoutCandidate.model_validate({
                k: v for k, v in raw.items() if k != 'attached_translation'})
            actual = apply_candidate(base, candidate).model_dump()
            expected = fixture(scenario, candidate.id).model_dump()
            # Candidate application retains the source instance identity.
            expected['instance_id'] = base.instance_id
            assert actual == expected


def test_optimizer_selects_enumerated_best_then_only_evaluates_frozen_choice(tmp_path):
    from fms.layout.config import load_config
    from fms.layout.search import optimize
    config = load_config(ROOT/'experiments/layout_d05.yaml')
    report = optimize(config, tmp_path/'layout', ROOT)
    assert report['selected_candidate_id'] == 'center'
    assert report['certificate']['kind'] == 'FINITE_SET_OPTIMAL'
    rows = report['design_results']
    assert {(r['candidate_id'], r['scenario_id']) for r in rows} == {
        (candidate, 'design') for candidate in CANDIDATES}
    for row in rows:
        assert row['status'] == 'FEASIBLE' and row['operational_optimal']
        assert row['objective'] == EXPECTED['design'][CANDIDATES.index(row['candidate_id'])]
    heldout = report['oos_results']
    assert {(r['candidate_id'], r['scenario_id']) for r in heldout} == {
        ('center', 'heldout_longer'), ('center', 'heldout_fractional')}
    for row in heldout:
        assert row['status'] == 'FEASIBLE'
        assert row['objective'] == EXPECTED[row['scenario_id']][1]
