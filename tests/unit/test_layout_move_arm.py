"""move_arm and the ARM_SEPARATION (D-05) rule in move_arm / move_machine."""
import math
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.move import move_arm, move_machine
from fms.validation import arm_separation

ROOT = Path(__file__).resolve().parents[2]
HIGH = ROOT / 'instances/stress/two_alviks_high_load.yaml'
TRAVEL = ROOT / 'instances/tiny/p5_spatial.yaml'


@pytest.fixture
def inst():
    return load_instance(HIGH)


def codes(result):
    return {r['code'] for r in result['reasons']}


def test_accepted_equals_apply_candidate(inst):
    result = move_arm(inst, 'R_M2', [9.7, 12.2])
    assert result['status'] == 'ACCEPTED' and result['reasons'] == []
    expected = apply_candidate(inst, LayoutCandidate(id='x', arm_positions={'R_M2': [9.7, 12.2]}))
    assert result['instance'].model_dump() == expected.model_dump()
    others = {a.id: a.model_dump() for a in inst.arms if a.id != 'R_M2'}
    assert {a.id: a.model_dump() for a in result['instance'].arms if a.id != 'R_M2'} == others
    assert [m.model_dump() for m in result['instance'].machines] == [m.model_dump() for m in inst.machines]


def test_exact_boundary_rejected_with_validator_message(inst):
    result = move_arm(inst, 'R_M2', [9.6, 12.2])
    assert result['status'] == 'REJECTED' and result['instance'] is None
    assert codes(result) == {'ARM_SEPARATION'}
    moved = apply_candidate(inst, LayoutCandidate(id='x', arm_positions={'R_M2': [9.6, 12.2]}))
    messages = [v['message'] for v in arm_separation.check_arm_separation(moved)]
    assert [r['detail'] for r in result['reasons']] == messages
    assert 'R_M1' in messages[0] and 'R_M2' in messages[0]


def test_unknown_arm_and_invalid_positions(inst):
    assert move_arm(inst, 'NOPE', [1, 1])['reasons'][0]['code'] == 'UNKNOWN_ARM'
    for pos in ([math.nan, 1], [-1, 1], [1e9, 1], ['a', 'b'], [1]):
        result = move_arm(inst, 'R_M2', pos)
        assert result['status'] == 'REJECTED' and codes(result) == {'INVALID_POSITION'}


def test_travel_tables_rejected():
    inst = load_instance(TRAVEL)
    arm = inst.arms[0]
    result = move_arm(inst, arm.id, [arm.position[0], arm.position[1]])
    assert result['status'] == 'REJECTED' and codes(result) == {'TRAVEL_TABLES'}


def test_original_not_modified(inst):
    before = inst.model_dump()
    move_arm(inst, 'R_M2', [9.6, 12.2])
    move_arm(inst, 'R_M2', [9.7, 12.2])
    move_machine(inst, 'M3', [17.5, 14.0])
    assert inst.model_dump() == before


def test_move_machine_rejects_instance_already_violating(inst):
    bad = apply_candidate(inst, LayoutCandidate(id='x', arm_positions={'R_M2': [9.6, 12.2]}))
    result = move_machine(bad, 'M3', [17.5, 14.0])
    assert result['status'] == 'REJECTED' and 'ARM_SEPARATION' in codes(result)
    good = move_machine(inst, 'M3', [17.5, 14.0])
    assert good['status'] == 'ACCEPTED'


def test_stubbed_validator_is_used(inst, monkeypatch):
    stub = lambda instance: [dict(code='ARM_SEPARATION', message='STUB-MSG')]
    monkeypatch.setattr(arm_separation, 'check_arm_separation', stub)
    for result in (move_arm(inst, 'R_M2', [9.7, 12.2]), move_machine(inst, 'M3', [17.5, 14.0])):
        assert result['status'] == 'REJECTED'
        assert {'code': 'ARM_SEPARATION', 'detail': 'STUB-MSG'} in result['reasons']
