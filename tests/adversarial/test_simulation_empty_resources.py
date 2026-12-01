"""B6-P4-EMPTY-RESOURCE: direct intents must preserve trace resource identity."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from fms.domain.schemas import load_instance
from fms.simulation.engine import Engine
from fms.visualization.metrics import metrics
from fms.visualization.gantt import gantt

ROOT=Path(__file__).resolve().parents[2]

def case():
    instance=load_instance(ROOT/'instances/tiny/p3_single.yaml')
    plan=json.loads((ROOT/'instances/regression/p4_fleet_plan.json').read_text())
    actions=deepcopy(plan['actions'])+[dict(e,id='timeline/'+e['id'],resources=[dict(kind='vehicle',id=e['vehicle_id'])]) for e in plan['vehicle_timeline'] if e['type']=='EMPTY_MOVE']
    return instance,actions

@pytest.mark.parametrize('instantaneous',[False,True])
@pytest.mark.parametrize('mutation',['empty','duplicate','extra','phantom','missing','null'])
def test_invalid_empty_move_resources_rejected_atomically(instantaneous,mutation):
    instance,actions=case()
    action=next(a for a in actions if a['type']=='EMPTY_MOVE' and (a['start']==a['end'])==instantaneous)
    vehicle=dict(kind='vehicle',id=action['vehicle_id'])
    if mutation=='empty':action['resources']=[]
    elif mutation=='duplicate':action['resources']=[vehicle,vehicle]
    elif mutation=='extra':action['resources']=[vehicle,dict(kind='arm',id='r1')]
    elif mutation=='phantom':action['resources']=[dict(kind='vehicle',id='nonexistent')]
    elif mutation=='missing':del action['resources']
    else:action['resources']=None
    engine=Engine(instance);trace=engine.run(actions)
    assert trace.status=='INVALID_PLAN'
    diagnostic=trace.diagnostics[0]
    assert diagnostic['code']=='RESOURCES'
    assert diagnostic['action_id']==action['id']
    assert diagnostic['resource_id']==action['vehicle_id']
    assert diagnostic['timestamp']==action['start']
    assert not any(e['action']['id']==action['id'] for e in trace.events)
    assert action['id'] not in engine.state.active
    assert 'vehicle:nonexistent' not in metrics(trace)['active_resource_ticks']
    assert 'nonexistent' not in gantt(trace)

def test_valid_empty_resource_is_counted_once_in_metrics_and_gantt():
    instance,actions=case();trace=Engine(instance).run(actions)
    assert trace.status=='COMPLETED'
    assert metrics(trace)['active_resource_ticks']['vehicle:v1']==12
    assert metrics(trace)['empty_movement']==3
    assert 'vehicle:v1' in gantt(trace)
