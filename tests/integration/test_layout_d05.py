"""P14-T00i5: familia de layout conforme con D-05 (instancias layout_*_d05).

Fija, para las 9 instancias layout_<escenario>_<candidato>_d05.json:
(a) cumplen la separación de brazos (D-05) y su original es pre-regla;
(b) la enumeración exhaustiva (segundo método) da OPTIMAL con el objetivo medido;
(c) optimize-layout con experiments/layout_d05.yaml selecciona center con los valores medidos.
"""
import json
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.routing.graph import build_graph
from fms.validation.arm_separation import check_arm_separation, is_pre_rule
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).resolve().parents[2]
TINY = ROOT / 'instances' / 'tiny'
SCENARIOS = ('design', 'heldout_longer', 'heldout_fractional')
CANDIDATES = ('left', 'center', 'right')
# Objetivo exhaustivo medido por candidato (left, center, right).
EXPECTED_OBJECTIVE = {
    'design': (13, 12, 13),
    'heldout_longer': (15, 14, 15),
    'heldout_fractional': (14, 13, 14),
}


@pytest.mark.parametrize('scenario', SCENARIOS)
@pytest.mark.parametrize('candidate', CANDIDATES)
def test_layout_d05_instance_complies_and_original_is_pre_rule(scenario, candidate):
    new = load_instance(TINY / f'layout_{scenario}_{candidate}_d05.json')
    old = load_instance(TINY / f'layout_{scenario}_{candidate}.json')
    assert new.instance_id == old.instance_id + '_d05'
    assert check_arm_separation(new) == []
    assert not is_pre_rule(new)
    assert check_arm_separation(old) != []
    assert is_pre_rule(old)


@pytest.mark.parametrize('scenario', SCENARIOS)
@pytest.mark.parametrize('candidate', CANDIDATES)
def test_layout_d05_exhaustive_enumeration(scenario, candidate):
    instance = load_instance(TINY / f'layout_{scenario}_{candidate}_d05.json')
    graphs = {vehicle.id: build_graph(instance, vehicle) for vehicle in instance.vehicles}
    result = enumerate_joint(instance, graphs)
    assert result['status'] == 'OPTIMAL'
    assert result['exhaustive'] is True
    assert result['objective'] == EXPECTED_OBJECTIVE[scenario][CANDIDATES.index(candidate)]


def test_optimize_layout_d05_selects_center(tmp_path, capsys):
    out = tmp_path / 'layout_d05'
    config = ROOT / 'experiments' / 'layout_d05.yaml'
    rc = main(['--root', str(ROOT), 'optimize-layout', '--config', str(config), '--out', str(out)])
    assert rc == 0
    result = json.loads(capsys.readouterr().out)
    assert result['selected_candidate_id'] == 'center'
    assert result['selection_status'] == 'SELECTED'
    design = {
        row['candidate_id']: (row['status'], row['objective'], row['movement'])
        for row in json.loads((out / 'design_results.json').read_text())
    }
    assert design == {
        'left': ('FEASIBLE', 13, 5.0),
        'center': ('FEASIBLE', 12, 4.0),
        'right': ('FEASIBLE', 13, 5.0),
    }
    oos = {
        row['scenario_id']: (row['candidate_id'], row['status'], row['objective'], row['movement'])
        for row in json.loads((out / 'oos_results.json').read_text())
    }
    assert oos == {
        'heldout_longer': ('center', 'FEASIBLE', 14, 4.0),
        'heldout_fractional': ('center', 'FEASIBLE', 13, 4.0),
    }
