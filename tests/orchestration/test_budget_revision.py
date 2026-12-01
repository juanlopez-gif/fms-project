import json
import pytest
from fms.orchestration.schemas import Budget
from fms.orchestration.supervisor import GateError, Supervisor


def test_explicit_revision_preserves_usage_clock_and_journal(tmp_path):
    s = Supervisor(tmp_path)
    before = s.initialize()
    revised = Budget(max_wall_time=14400.0, max_agent_calls=96, max_solver_seconds=3600.0)
    assert s.revise_budget(revised, decision_id='decision-1', reason='bounded whole-project estimate') == revised.model_dump()
    after = s.status()
    assert after['resources'] == before['resources']
    assert after['started_at'] == before['started_at']
    events = [json.loads(line) for line in (tmp_path/'state/events.jsonl').read_text().splitlines()]
    assert events[-1]['kind'] == 'budget_revision'
    assert events[-1]['detail']['previous'] == before['budget']
    assert not s.acceptance()['completed']


@pytest.mark.parametrize('budget', [Budget(monetary_limit=1.0), Budget(backend='command')])
def test_revision_cannot_grant_money_or_switch_provider(tmp_path, budget):
    s = Supervisor(tmp_path)
    initial = s.initialize()
    with pytest.raises(GateError):
        s.revise_budget(budget, decision_id='d', reason='not authorized')
    assert s.status()['budget'] == initial['budget']


def test_revision_requires_decision(tmp_path):
    s = Supervisor(tmp_path);s.initialize()
    with pytest.raises(GateError):
        s.revise_budget(Budget(), decision_id='', reason='')
