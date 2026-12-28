"""P17-NF1: the independent checker compares pose yaw modulo 2*pi (same physical orientation)."""
from math import nan, pi
from types import SimpleNamespace

import pytest

from fms.validation.perturbations import check_observed_poses, yaw_differs

CONFIG = {'seed': 0, 'observation': {'distribution': 'uniform', 'minimum': 0, 'maximum': 0}}
UNWRAPPED = pi / 2 - 8 * pi  # the yaw the plan trajectory carries in two_alviks_high_load at t=885


def _instance():
    return SimpleNamespace(vehicles=[SimpleNamespace(id='Alvik1', initial_position=[0.0, 0.0], initial_yaw=0.0)])


def _segments():
    # 881-885 ends at [2,8] with yaw pi/2; 885-886 starts with the same orientation unwrapped
    # (pi/2 - 8*pi) and stays there; 886-890 moves to [2,12] keeping the unwrapped yaw.
    return [
        dict(vehicle_id='Alvik1', start=881, end=885, start_position=[2.0, 4.0], end_position=[2.0, 8.0],
             start_yaw=pi / 2, end_yaw=pi / 2),
        dict(vehicle_id='Alvik1', start=885, end=886, start_position=[2.0, 8.0], end_position=[2.0, 8.0],
             start_yaw=UNWRAPPED, end_yaw=UNWRAPPED),
        dict(vehicle_id='Alvik1', start=886, end=890, start_position=[2.0, 8.0], end_position=[2.0, 12.0],
             start_yaw=UNWRAPPED, end_yaw=UNWRAPPED),
    ]


def _observe(t, position, yaw):
    o = dict(observation_id='obs/%d' % t, captured_at=t, received_at=t,
             state=dict(poses={'Alvik1': dict(position=list(position), yaw=yaw)}))
    check_observed_poses(_instance(), [dict(observation=o)], [], _segments(), CONFIG)


def test_yaw_differs_wraps():
    assert yaw_differs(UNWRAPPED, pi / 2) is False
    assert yaw_differs(pi / 2, pi / 2 + 0.1) is True
    assert yaw_differs(0.0, 2 * pi - 1e-12) is False
    assert yaw_differs(0.0, 1e-6) is True
    assert yaw_differs(pi, -pi) is False
    assert yaw_differs(pi / 2, pi / 2 + 2 * pi + 0.1) is True
    assert yaw_differs(0.0, nan) is True
    assert yaw_differs(nan, 0.0) is True


def test_observed_pose_wrapped_yaw_accepted():
    _observe(885, [2.0, 8.0], pi / 2)        # segment boundary: unwrapped segment start
    _observe(888, [2.0, 10.0], pi / 2)       # mid-move with unwrapped yaw
    _observe(888, [2.0, 10.0], UNWRAPPED)    # raw unwrapped value is still the same orientation


def test_observed_pose_different_yaw_rejected():
    for position, yaw in [([2.0, 8.0], pi / 2 + 0.1),
                          ([2.0, 8.0], pi / 2 + 2 * pi + 0.1),
                          ([2.0, 8.0 + 1e-6], pi / 2)]:
        with pytest.raises(ValueError, match='observation pose differs'):
            _observe(885, position, yaw)
