"""Regression of COORD-P4-INITIAL-CAPACITY, including legitimate departure t=0."""
import json
from pathlib import Path
import pytest
from fms.domain.schemas import Instance,Vehicle
from fms.simulation.engine import Engine
from fms.simulation.policies import dispatch
from fms.validation.fleet import verify
ROOT=Path(__file__).resolve().parents[2]

def bypass_instance_validation():
    raw=json.loads((ROOT/'instances/regression/p4_initial_capacity_invalid.json').read_text())
    idle=raw['vehicles'].pop()
    raw['fleet_transport']['travel_times']=[r for r in raw['fleet_transport']['travel_times'] if r['vehicle_id']!=idle['id']]
    valid=Instance.model_validate(raw)
    # Bypass is deliberate: independent checker/engine must not rely solely on
    # schema validation as their physical oracle.
    invalid=valid.model_copy(update={'vehicles':valid.vehicles+[Vehicle.model_validate(idle)]})
    return valid,invalid

def test_domain_rejects_initial_overcapacity():
    raw=json.loads((ROOT/'instances/regression/p4_initial_capacity_invalid.json').read_text())
    with pytest.raises(ValueError,match='INITIAL_CAPACITY.*park1'):Instance.model_validate(raw)

def test_engine_and_policy_check_initial_instant_before_departures():
    valid,invalid=bypass_instance_validation()
    move=dict(id='depart-at-zero',type='EMPTY_MOVE',vehicle_id='v1',start=0,end=3,origin=dict(kind='parking',id='park1'),destination=dict(kind='dock',id='source_dock'),resources=[dict(kind='vehicle',id='v1')])
    rejected=Engine(invalid).run([move])
    assert rejected.status=='INVALID_PLAN'
    assert rejected.diagnostics[0]['resource_id']=='park1' and rejected.diagnostics[0]['timestamp']==0
    assert not rejected.events
    assert dispatch(invalid).status=='INVALID_PLAN'
    accepted=Engine(valid).run([move])
    assert accepted.status=='STALLED_ENGINE' # missing piece workflow, not invalid departure
    assert any(e['action']['id']=='depart-at-zero' for e in accepted.events)

def test_checker_independently_rejects_initial_overcapacity():
    valid,invalid=bypass_instance_validation()
    # A structurally valid unrelated plan is enough to demonstrate that the
    # checker independently reports the initial capacity, alongside other links.
    plan=json.loads((ROOT/'instances/regression/p4_fleet_plan.json').read_text())
    report=verify(invalid,plan)
    bad=[v for v in report['violations'] if v['code']=='INITIAL_CAPACITY']
    assert len(bad)==1 and bad[0]['resource_id']=='park1' and bad[0]['timestamp']==0
