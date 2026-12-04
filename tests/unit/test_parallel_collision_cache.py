from random import Random
from types import SimpleNamespace

import pytest

from fms.routing.work_budget import now as work_now
from fms.routing.parallel_collision_cache import CollisionCache
from fms.routing.parallel_events import Gap, _Model
from fms.routing.parallel_timing import BuildTimeExceeded, _contact_ticks, _forbidden_differences, shifted


def segment(start, end, a, b, kind='MOVE'):
    return dict(start=start, end=end, start_position=a, end_position=b, type=kind)


def check(cache, left, right, clearance, lower, upper):
    deadline = work_now() + 5
    a, b = SimpleNamespace(segments=left), SimpleNamespace(segments=right)
    legacy = _forbidden_differences(a, b, clearance, lower, upper, deadline)
    actual = cache.forbidden_differences(a, b, clearance, lower, upper, deadline)
    assert actual == legacy
    return actual


def test_reuses_relative_geometry_and_restricts_offsets_with_current_domain():
    cache = CollisionCache()
    a = segment(11, 13, (0, 1), (2, 1))
    b = segment(50, 52, (1, 0), (1, 2))
    assert check(cache, [a], [b], 0.2, -42, -36) == {-39}
    # Shift the starts independently. The physical crossing is unchanged,
    # but the answer moves in the solver's B-offset minus A-offset domain.
    assert check(cache, [shifted(a, 62)], [shifted(b, 3)], 0.2, 19, 21) == {20}
    assert check(cache, [shifted(a, 62)], [shifted(b, 3)], 0.2, 21, 22) == set()
    assert cache.statistics()['segment_pairs'] == dict(hits=2, misses=1, maxsize=8192, currsize=1)
    # Changing clearance cannot reuse the small disks' conflict offsets.
    assert check(cache, [a], [b], 0.8, -42, -36) == {-40, -39, -38}
    assert cache.statistics()['segment_pairs']['misses'] == 2


def test_preserves_closed_boundary_waits_turns_and_rounded_contact():
    cache = CollisionCache()
    reach = segment(0, 1, (0, 0), (1, 0))
    turn = segment(1, 4, (1, 0), (1, 0), 'TURN')
    wait = segment(4, 7, (1, 0), (1, 0), 'WAIT')
    assert check(cache, [reach], [turn, wait], 0.1, 0, 1) == {0}
    assert check(cache, [reach], [turn, wait], 0.1, -6, -3) == {-6, -5, -4, -3}
    for start in (7, 2**49):
        event = segment(start, start + 1, (0, 1), (2, 1))
        point = (1, 1)
        expected = _contact_ticks(event, point, 0.2)
        assert cache.contact_ticks(event, point, 0.2, work_now() + 5) == expected
        assert cache.contact_ticks(event, point, 0.2, work_now() + 5) == expected
    assert cache.statistics()['stationary_contacts']['hits'] == 2
    assert cache.statistics()['stationary_contacts']['misses'] == 2
    with pytest.raises(BuildTimeExceeded):
        cache.contact_ticks(event, point, 0.2, work_now() - 1)
    with pytest.raises(BuildTimeExceeded):
        cache.forbidden_differences(SimpleNamespace(segments=[reach]), SimpleNamespace(segments=[turn]),
                                    0.1, 0, 1, work_now() - 1)


def test_large_signed_epochs_fractional_times_and_long_waits_take_legacy_path():
    cache = CollisionCache()
    for start, length in ((2**51, 1), (0.25, 1), (0, 129)):
        a = segment(start, start + length, (0, 1), (2, 1))
        b = segment(start, start + length, (1, 0), (1, 2))
        assert check(cache, [a], [b], 0.2, -1, 1)
    assert cache.statistics()['legacy_pairs'] == 3
    assert cache.statistics()['segment_pairs']['currsize'] == 0


def test_bounds_cache_storage_and_agrees_on_shifted_multisegment_paths():
    for size in (0, None, 8193):
        with pytest.raises(ValueError, match='cache size'):
            CollisionCache(max_entries=size)
    cache = CollisionCache(max_entries=2)
    rng = Random(105)
    for _ in range(60):
        start = rng.randrange(20)
        first = rng.randrange(1, 6)
        second = rng.randrange(6, 12)
        a = [segment(start, start + first, (0, 0), (first, 0)),
             segment(start + first, start + second, (first, 0), (first, 0), 'WAIT')]
        b = [segment(start - 3, start + first, (first, -1), (first, 0)),
             segment(start + first, start + second, (first, 0), (first, second))]
        check(cache, a, b, rng.choice((0.2, 1, 2)), -5, 4)
        for event in a:
            cache.contact_ticks(event, (first, 0), 0.2, work_now() + 5)
    statistics = cache.statistics()
    for row in (statistics['segment_pairs'], statistics['stationary_contacts']):
        assert row['currsize'] == row['maxsize'] == 2
        assert row['misses'] > row['maxsize']


def test_collision_constraints_identical_with_and_without_cache_before_solving():
    instance = SimpleNamespace(
        vehicles=[SimpleNamespace(id=vid, profile=SimpleNamespace(radius=0.25, margin=0.05))
                  for vid in ('a', 'b')], horizon=20, spatial_config=SimpleNamespace(tolerance=1e-8),
    )

    def build(cache):
        model = _Model(instance, {}, ['job'], 20, work_now() + 5, collision_cache=cache)
        a = model.event({'id': 'a1', 'start': 0, 'end': 4, 'vehicle_id': 'a'}, 'job',
                        segments=[segment(0, 2, (0, 0), (2, 0)),
                                  segment(2, 4, (2, 0), (2, 0), 'TURN')])
        b = model.event({'id': 'b1', 'start': 8, 'end': 11, 'vehicle_id': 'b'}, 'job',
                        segments=[segment(8, 11, (1, -1), (1, 2))])
        model.moves.extend((a, b))
        model.gaps.extend((Gap('a', a, None, {}, (2, 0), 0, None),
                           Gap('b', None, b, {}, (1, -1), 0, None)))
        model.build_collisions()
        assert model.separations > 0
        return str(model.model.proto), model.separations

    legacy = build(None)
    cache = CollisionCache()
    assert build(cache) == legacy
    assert build(cache) == legacy
    assert cache.statistics()['segment_pairs']['hits'] > 0
    assert cache.statistics()['stationary_contacts']['hits'] > 0
