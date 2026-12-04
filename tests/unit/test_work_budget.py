"""The work clock advances only with counted work and exhausts deterministically."""
from time import sleep
from types import SimpleNamespace

from fms.routing import work_budget
from fms.routing.work_budget import now


def _polls_until(deadline):
    count = 0
    while now() < deadline:
        count += 1
    return count


def test_clock_advances_one_unit_per_query_and_only_with_work():
    with work_budget.session():
        before = work_budget.used()
        sleep(0.02)
        assert work_budget.used() == before
        first = now()
        assert work_budget.used() == before+1
        assert now() - first == 1 / work_budget.UNITS_PER_SECOND
        work_budget.charge(10)
        work_budget.charge_seconds(0.5)
        assert work_budget.used() == before + 2 + 10 + work_budget.UNITS_PER_SECOND//2


def test_wall_telemetry_does_not_move_the_work_clock():
    with work_budget.session():
        before = work_budget.used()
        start = work_budget.wall()
        cpu = work_budget.cpu()
        sleep(0.01)
        assert work_budget.wall() > start and work_budget.cpu() >= cpu
        assert work_budget.used() == before


def test_exhaustion_point_is_deterministic_and_polling_always_terminates():
    counts = []
    for _ in range(2):
        with work_budget.session():
            counts.append(_polls_until(now() + 0.01))
    assert counts[0] == counts[1]
    assert abs(counts[0] - 0.01 * work_budget.UNITS_PER_SECOND) <= 1


def test_zero_deadline_is_already_exhausted():
    with work_budget.session():
        deadline = now() + 0
        assert now() >= deadline
        assert _polls_until(deadline) == 0


def test_outer_session_restarts_clock_and_hooks_but_nested_sessions_share_it():
    resets = []
    work_budget.on_reset(lambda: resets.append(True))
    try:
        now()
        with work_budget.session():
            assert work_budget.used() == 0 and len(resets) == 1
            now()
            with work_budget.session():
                assert work_budget.used() == 1 and len(resets) == 1
                now()
            assert work_budget.used() == 2
    finally:
        work_budget._RESET_HOOKS.pop()


def test_cp_limits_are_deterministic_with_loose_wall_cap():
    with work_budget.session():
        deterministic, cap = work_budget.cp_limits(now() + 2.0, 10.0)
        assert 0 < deterministic < 2.0 and cap > deterministic
        assert work_budget.cp_limit(30.0)[0] == 30.0
        assert work_budget.cp_limit(-1.0)[0] == 1e-6


def _solver(deterministic_time, wall_time, det_limit, wall_cap):
    return SimpleNamespace(
        deterministic_time=deterministic_time, wall_time=wall_time,
        parameters=SimpleNamespace(max_deterministic_time=det_limit, max_time_in_seconds=wall_cap),
    )


def test_cp_settlement_charges_deterministic_time_and_reports_wall_cap():
    with work_budget.session():
        before = work_budget.used()
        work_budget.settle_cp(_solver(0.25, 3.0, 1.0, 50.0), True)
        assert work_budget.used() == before + work_budget.UNITS_PER_SECOND//4
        assert work_budget.cap_hit() is False
        work_budget.settle_cp(_solver(0.25, 3.0, 1.0, 50.0), False)
        assert work_budget.used() == before + work_budget.UNITS_PER_SECOND//4
        work_budget.settle_cp(_solver(0.10, 50.0, 1.0, 50.0), True)
        assert work_budget.cap_hit() is True
        assert work_budget.metadata(1.0)['wall_safety_cap_hit'] is True
    with work_budget.session():
        assert work_budget.cap_hit() is False


def test_metadata_names_budget_type_and_unit():
    with work_budget.session():
        data = work_budget.metadata(2.0)
    assert data['budget_type'] == 'deterministic'
    assert data['budget_unit'] == 'work_units'
    assert data['budget_limit_units'] == 2 * work_budget.UNITS_PER_SECOND
    assert data['wall_safety_cap_hit'] is False
