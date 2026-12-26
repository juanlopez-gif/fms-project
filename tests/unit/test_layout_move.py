"""move_machine: ADR 0011 semantics of a single machine move."""
import copy
from fractions import Fraction
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.layout.candidates import LayoutCandidate, apply_candidate
from fms.layout.move import move_machine

ROOT = Path(__file__).resolve().parents[2]
HIGH = ROOT / 'instances/stress/two_alviks_high_load.yaml'
TRAVEL = ROOT / 'instances/tiny/p5_spatial.yaml'


@pytest.fixture
def inst():
    return load_instance(HIGH)


def codes(result):
    return {r['code'] for r in result['reasons']}


def test_accepted_equals_apply_candidate(inst):
    result = move_machine(inst, 'M3', [17.5, 14.0])
    assert result['status'] == 'ACCEPTED' and result['reasons'] == []
    expected = apply_candidate(inst, LayoutCandidate(id='x', machine_positions={'M3': [17.5, 14.0]}))
    assert result['instance'].model_dump() == expected.model_dump()


def test_exact_translation_of_buffers_and_dock(inst):
    before = inst.model_dump()
    new = move_machine(inst, 'M3', [17.5, 14.0])['instance'].model_dump()
    m = next(r for r in before['machines'] if r['id'] == 'M3')
    delta = [Fraction(str(n)) - Fraction(str(o)) for n, o in zip([17.5, 14.0], m['position'])]
    refs = {m['in_buffer']: 'buffers', m['out_buffer']: 'buffers', m['dock']: 'docks'}
    for group in ('buffers', 'docks'):
        for old, now in zip(before[group], new[group]):
            if refs.get(old['id']) == group:
                assert [Fraction(str(v)) for v in now['position']] == [Fraction(str(o)) + d for o, d in zip(old['position'], delta)]
            else:
                assert now['position'] == old['position']
    for group in ('arms', 'parking_slots'):
        assert [r['position'] for r in new[group]] == [r['position'] for r in before[group]]


def test_original_not_modified(inst):
    before = copy.deepcopy(inst.model_dump())
    move_machine(inst, 'M3', [17.5, 14.0])
    move_machine(inst, 'M3', [19.5, 13.0])
    assert inst.model_dump() == before


def test_unknown_machine(inst):
    r = move_machine(inst, 'NOPE', [1, 1])
    assert r['status'] == 'REJECTED' and r['instance'] is None and codes(r) == {'UNKNOWN_MACHINE'}


def test_travel_tables():
    r = move_machine(load_instance(TRAVEL), load_instance(TRAVEL).machines[0].id, [1, 1])
    assert r['status'] == 'REJECTED' and codes(r) == {'TRAVEL_TABLES'}


@pytest.mark.parametrize('pos', [[float('nan'), 1], [1, float('inf')], [-1, 5], [10**6, 5], [5, 10**6]])
def test_invalid_position(inst, pos):
    r = move_machine(inst, 'M3', pos)
    assert r['status'] == 'REJECTED' and codes(r) == {'INVALID_POSITION'}


def test_geometry_overlap(inst):
    m = {x.id: x for x in inst.machines}
    r = move_machine(inst, 'M1', list(m['M2'].position))
    assert r['status'] == 'REJECTED' and 'GEOMETRY' in codes(r)
    assert any('overlapping' in x['detail'] for x in r['reasons'])
    r = move_machine(inst, 'M3', [17, 12.5])
    assert r['status'] == 'REJECTED' and 'GEOMETRY' in codes(r)


def test_arm_reach(inst):
    r = move_machine(inst, 'M3', [19.5, 13])
    assert r['status'] == 'REJECTED' and 'ARM_REACH' in codes(r)


def test_endpoint_blocked(inst):
    r = move_machine(inst, 'M3', [17, 14.5])
    assert r['status'] == 'REJECTED' and 'ENDPOINT_BLOCKED' in codes(r)


def test_same_position_matches_generator(inst):
    pos = list(next(m for m in inst.machines if m.id == 'M3').position)
    r = move_machine(inst, 'M3', pos)
    assert r['status'] == 'ACCEPTED'
    assert r['instance'].model_dump() == inst.model_dump()
