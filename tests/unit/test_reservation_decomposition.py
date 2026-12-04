"""Regression evidence for continuous reservations and serial refinement."""
import json
from pathlib import Path
import random

from fms.domain.schemas import Instance, load_instance
from fms.routing.reservations import swept_distance, stationary, ReservationTable, route

ROOT = Path(__file__).resolve().parents[2]


def test_closed_boundary_and_interior_crossing():
    a=dict(start=0,end=2,start_position=[0,0],end_position=[2,0])
    b=dict(start=0,end=2,start_position=[1,-1],end_position=[1,1])
    assert swept_distance(a,b)==0
    b.update(start=2,end=3,start_position=[2,0],end_position=[3,0])
    assert swept_distance(a,b)==0
    b['start']=2.1
    assert swept_distance(a,b)==float('inf')


def test_budget_status_is_not_infeasibility():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    result=route(instance,instance.vehicles[0],'parking:P0','dock:source',max_seconds=0)
    assert result['status']=='BUDGET_EXHAUSTED'


def test_production_seed_records_observed_cp_complexity_without_spatial_claim():
    from fms.routing.decomposed import production_seed
    instance=load_instance(ROOT/'instances/tiny/p6_joint.json')
    result=production_seed(instance,root=Path.cwd(),max_seconds=2)
    metadata=result['metadata']
    assert metadata['status'] in {'FEASIBLE','OPTIMAL'}
    assert metadata['model_statistics']['variables']>0
    assert metadata['model_statistics']['constraints']>0
    assert metadata['build_runtime']>=0 and metadata['runtime']>=0
    assert metadata['solver_version']
    assert 0<=metadata['best_bound']<=metadata['objective']
    assert metadata['purpose']=='production relaxation seed only; no spatial bound'


def test_reservation_blocks_stationary_wait_and_turn():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    a,b=instance.vehicles[:2]
    parked=stationary(b.id,[3,3],0,0,instance.horizon)
    table=ReservationTable(instance,[parked])
    for kind in ['WAIT','TURN']:
        assert not table.clear([stationary(a.id,[3,3],0,1,2,kind=kind)])


def test_reservation_index_matches_linear_sweep_in_order_after_append():
    instance = load_instance(ROOT/'instances/demo/cell.yaml')
    active, other, extra = instance.vehicles[:3]
    rng = random.Random(713)
    # A long dwell interleaved with short moving segments exercises the
    # prefix with a larger end than its successors.
    reservations = [
        stationary(other.id, [1., 1.], 0., 0., 120., action_id='parked'),
        stationary(extra.id, [1., 1.], 0., 20., 24., action_id='closed_endpoint'),
    ]
    for i in range(70):
        start = rng.randrange(1, 120) / 2
        xy = [rng.uniform(0., 3.), rng.uniform(0., 3.)]
        end_xy = [rng.uniform(0., 3.), rng.uniform(0., 3.)]
        record = stationary(
            rng.choice([active.id, other.id, extra.id]), xy, 0.,
            start, start + rng.randrange(0, 10) / 2, action_id=str(i),
        )
        record.update(type='EMPTY_MOVE', end_position=end_xy)
        reservations.append(record)
    table = ReservationTable(instance, reservations[:33])
    assert table.conflicts(stationary(active.id, [1., 1.], 0., 24., 24.))[:2] == reservations[:2]
    assert 'closed_endpoint' not in [
        s['action_id'] for s in table.conflicts(stationary(active.id, [1., 1.], 0., 24.001, 24.5))
    ]
    table.reserve(iter(reservations[33:]))
    for i in range(151):
        t = i / 2
        query = stationary(active.id, [0.8, 1.], 0., t, t + 1.25)
        query.update(type='EMPTY_MOVE', end_position=[1.2, 1.])
        expected = [
            s for s in reservations if s['vehicle_id'] != active.id
            and swept_distance(query, s) <=
            table.radii[active.id] + table.radii[s['vehicle_id']] + table.tolerance
        ]
        assert table.conflicts(query) == expected

    # The index owns timing records across additions and lookups.
    query = stationary(active.id, [1., 1.], 0., 60., 60.)
    reservations[0]['end'] = 5.
    reservations[0]['start_position'][0] = 50.
    table.segments[0]['end'] = 4.
    table.conflicts(query)[0]['end'] = 3.
    assert table.conflicts(query)[0]['action_id'] == 'parked'
    assert table.conflicts(query)[0]['end'] == 120.


def test_space_time_search_waits_for_moving_obstruction():
    instance=load_instance(ROOT/'instances/demo/cell.yaml')
    a,b=instance.vehicles[:2]
    a.profile.speed=1
    a.profile.motion='holonomic'
    graph=dict(status='OK',cache_key='test',endpoints={'start':'a','goal':'b'},
               nodes={'a':dict(position=[1,1],can_wait=True),'b':dict(position=[5,1],can_wait=True)},
               edges={'a':['b'],'b':['a']})
    blocker=stationary(b.id,[3,1],0,0,3)
    result=route(instance,a,'start','goal',graph=graph,reservations=ReservationTable(instance,[blocker]),
                 latest_arrival=20,max_seconds=1)
    assert result['status']=='FOUND'
    assert any(s['type']=='WAIT' for s in result['segments'])
    assert ReservationTable(instance,[blocker]).clear(result['segments'])
    impossible=route(instance,a,'start','goal',graph=graph,reservations=ReservationTable(instance,[blocker]),
                     latest_arrival=4,max_seconds=1)
    assert impossible['status']=='ROUTING_NOT_FOUND'
