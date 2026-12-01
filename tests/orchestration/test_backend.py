import sys
import pytest
from fms.orchestration.backend import BackendUnavailable, CommandBackend, HostBackend
from fms.orchestration.schemas import Budget, TaskSpec


def task():
    return TaskSpec(task_id="x", phase_id="P0", requirement_ids=["x"], dependencies=[], scope="x", acceptance_checks=["x"],
                    snapshot_base="0"*64, planner_session_id="p", idempotency_key="x")


def test_command_backend_json_protocol():
    backend = CommandBackend([sys.executable, "-c", "import json,sys; r=json.load(sys.stdin); print(json.dumps({'role':r['role']}))"])
    assert backend.run("math_verifier", task(), {}, Budget()) == {"role": "math_verifier"}


def test_backend_timeout():
    backend = CommandBackend([sys.executable, "-c", "import time; time.sleep(10)"])
    with pytest.raises(BackendUnavailable, match="timeout"):
        backend.run("math_verifier", task(), {}, Budget(max_wall_time=0.05))


def test_backend_invalid_json():
    backend = CommandBackend([sys.executable, "-c", "print('not JSON')"])
    with pytest.raises(ValueError):
        backend.run("math_verifier", task(), {}, Budget())


def test_host_is_not_autonomous_provider():
    with pytest.raises(BackendUnavailable):
        HostBackend().run("x", task(), {}, Budget())
