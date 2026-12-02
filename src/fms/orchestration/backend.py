"""Bounded structured backend protocol and explicit host handoff.

Host reports are real external session outputs ingested by the supervisor, not an
invocable autonomous provider. Replay is deliberately not approval-eligible.
"""
import json
import os
import signal
import shutil
import subprocess
import threading
from typing import Protocol
from fms.orchestration.schemas import Budget, TaskSpec
from fms.orchestration.provider_io import provider_environment


class BackendUnavailable(RuntimeError):
    pass


class AgentBackend(Protocol):
    kind: str
    def run(self, role: str, task: TaskSpec, context: dict, budget: Budget) -> dict: ...
    def cancel(self) -> None: ...


class HostBackend:
    kind = "host"
    def preflight(self, role, task, context, budget):
        raise BackendUnavailable("host sessions must be invoked by the host; autonomous runtime unverified")
    run = preflight

    def cancel(self):
        return None


class CommandBackend:
    """Operator-configured executable; agent-produced commands are never executed."""
    kind = "command"
    requires_decision = True
    def __init__(self, argv: list[str]):
        if not argv or any(not isinstance(a, str) or not a for a in argv):
            raise ValueError("backend requires explicit argv")
        self.argv = tuple(argv)
        self._process = None
        self._lock = threading.Lock()

    def preflight(self, role, task, context, budget):
        if not shutil.which(self.argv[0]):
            raise BackendUnavailable("agent executable unavailable")

    def run(self, role, task, context, budget):
        self.preflight(role, task, context, budget)
        request = json.dumps({"role": role, "task": task.model_dump(), "context": context,
                              "budget": budget.model_dump()})
        with self._lock:
            if self._process is not None:
                raise RuntimeError("backend already running")
            process = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, start_new_session=True,
                                       env=provider_environment(solver_paths=context.get("solver_budget_paths")), umask=0o077)
            self._process = process
        try:
            try:
                stdout, stderr = process.communicate(request, timeout=budget.max_wall_time)
            except subprocess.TimeoutExpired as exc:
                self.cancel()
                process.communicate()
                raise BackendUnavailable("agent timeout") from exc
            if process.returncode:
                raise BackendUnavailable(f"agent exited with {process.returncode}")
            result = json.loads(stdout)
            if not isinstance(result, dict):
                raise ValueError("agent output must be a JSON object")
            return result
        finally:
            with self._lock:
                self._process = None

    def cancel(self):
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                os.killpg(self._process.pid, signal.SIGKILL)


class ReplayBackend:
    kind = "replay"
    def __init__(self, reports):
        self.reports = iter(reports)
    def run(self, role, task, context, budget):
        return next(self.reports)
    def cancel(self):
        return None
