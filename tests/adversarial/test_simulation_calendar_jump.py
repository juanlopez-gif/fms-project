"""A2-P4-POLICY-CALENDAR-SKIP: advances cannot erase occupied intervals."""
from pathlib import Path
import pytest
from fms.domain.schemas import Instance,load_instance
from fms.simulation.engine import Engine,Violation
from fms.simulation.policies import dispatch
ROOT=Path(__file__).resolve().parents[2]

def instance(calendar):
    raw=load_instance(ROOT/'instances/tiny/p3_single.yaml').model_dump()
    raw['machines'][0]['calendar']=calendar
    return Instance.model_validate(raw)

def test_policy_calendar_replays_identically():
    i=instance([dict(start=12,end=14)]);trace=dispatch(i)
    assert trace.status=='COMPLETED',trace.diagnostics
    actions=[e['action'] for e in trace.events if e['type']=='START']
    l=next(a for a in actions if a['type']=='L')
    assert l['start']>=14
    replay=Engine(i).run(actions)
    assert replay.status=='COMPLETED',replay.diagnostics
    assert [e['action'] for e in replay.events if e['type']=='START']==actions

def test_direct_jump_checks_occupied_wait_and_rolls_back():
    i=instance([dict(start=12,end=14)]);e=Engine(i)
    e.state.timestamp=10;e.state.machines['m1']='j1'
    before=e.state.export()
    with pytest.raises(Violation) as caught:e.advance(14,[])
    assert caught.value.diagnostic==dict(code='CALENDAR',detail='occupied machine crosses unavailable time',action_id='machine/m1',resource_id='m1',timestamp=12)
    assert e.state.export()==before and not e.trace.events

def test_clock_cannot_rewrite_history_or_cross_horizon():
    e=Engine(instance([]));e.advance(5,[]);before=e.state.export()
    for t in [-1,4,81]:
        with pytest.raises(Violation,match='monotone'):e.advance(t,[])
        assert e.state.export()==before

def test_calendar_boundary_release_is_valid():
    # The ordinary fixture releases m1 at U.end=14: window [14,16) is legal.
    i=instance([dict(start=14,end=16)]);trace=dispatch(i)
    assert trace.status=='COMPLETED',trace.diagnostics
    acts=[e['action'] for e in trace.events if e['type']=='START']
    assert next(a for a in acts if a['type']=='U')['end']==14
    assert Engine(i).run(acts).status=='COMPLETED'

def test_impossible_calendar_policy_is_reported_not_forced():
    i=instance([dict(start=9,end=80)]);trace=dispatch(i)
    assert trace.status=='STALLED_ENGINE'
    assert not any(e['action']['type']=='L' for e in trace.events)
