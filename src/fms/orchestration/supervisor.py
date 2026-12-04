"""Fail-closed P0 supervisor. External agent sessions supply independently reviewed data."""
from datetime import datetime, timezone
import hashlib
import json
import os
import signal
import re
import math
import copy
import fcntl
from pathlib import Path
import subprocess
import sys
import time
import uuid

from fms.orchestration.backend import BackendUnavailable
from fms.orchestration.provider_io import check_environment, private_directory, private_text, shareable_receipt
from fms.orchestration.schemas import Budget, Decision, ExecutionReport, ReviewReport, TaskSpec
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import append_event, atomic_json, checkpoint_witness, historical_acceptance_time, locked, journal_entry, last_state_event, read_state
from fms.orchestration.solver_budget import initialize_ledger, summary as solver_summary, _header as _ledger_header, _summary as _ledger_plain_summary, inherited_paths, ENV as SOLVER_ENV


# Trusted launch infrastructure, not model-produced code. Only the read end is
# inherited: parent death closes the write end and prevents command execution.
LAUNCH_GUARD = """import json,os,sys
fd=int(sys.argv[1])
try: release=os.read(fd,1)
finally: os.close(fd)
if release!=b'G': raise SystemExit(125)
argv=json.loads(sys.argv[2])
os.execvpe(argv[0],argv,os.environ)
"""


class GateError(ValueError):
    pass


class Supervisor:
    def __init__(self, root: Path, budget: Budget | None = None):
        self.root = root.resolve()
        self.state_dir = self.root / "state"
        self.budget = budget or Budget()

    def _read(self, *, repair=False):
        value = read_state(self.state_dir, repair=repair)
        if value is None:
            raise GateError("supervisor not initialized")
        return value

    @staticmethod
    def _derive_phases(state):
        # Phase status is derived; a cached accepted string is never a gate.
        precedence = ["blocked_external", "failed_infrastructure", "changes_requested",
                      "running", "review", "ready", "pending"]
        for phase in state["phases"]:
            tasks = [t for t in state["tasks"].values() if t["spec"]["phase_id"] == phase]
            statuses = {t["status"] for t in tasks}
            if tasks and statuses == {"accepted"}:
                state["phases"][phase] = "accepted"
            else:
                state["phases"][phase] = next((x for x in precedence if x in statuses), "pending")

    def _sync_solver_budget(self,state):
        ledger=initialize_ledger(self.root,state)
        usage=solver_summary(ledger)
        previous=dict(state['resources'])
        state['resources'].update(solver_seconds=usage['charged_seconds'],
            solver_seconds_measured=usage['measured_seconds'],
            solver_seconds_reserved=usage['reserved_seconds'],
            solver_seconds_legacy_charge=usage['legacy_charge_seconds'])
        return previous!=state['resources']

    def _sync_host_usage(self, state):
        path = self.state_dir / "host_session_usage.json"
        if not path.exists():
            return False
        data = json.loads(path.read_text())
        sessions = data.get("sessions_and_turns", {})
        if not isinstance(sessions, dict) or any(type(v) is not int or v < 0 for v in sessions.values()):
            raise GateError("invalid host usage ledger")
        if type(data.get("agent_turns_total")) is not int or sum(sessions.values()) != data.get("agent_turns_total"):
            raise GateError("host ledger total disagrees with sessions")
        imported = state.setdefault("host_usage_imported", {})
        if any(sessions.get(k, -1) < v for k, v in imported.items()):
            raise GateError("host usage history decreased")
        delta = sum(v - imported.get(k, 0) for k, v in sessions.items())
        state["resources"]["agent_calls"] += delta
        state["host_usage_imported"] = dict(sessions)
        state["resources"]["host_agent_calls"] = sum(sessions.values())
        return bool(delta)

    def _save(self, state, kind, detail):
        self._sync_host_usage(state)
        self._sync_solver_budget(state)
        self._derive_phases(state)
        previous = read_state(self.state_dir) if state["event_seq"] else None
        if state["status"] == "completed" and any(value != "accepted" for value in state["phases"].values()):
            historical = self._historical_acceptance(state)
            if historical:
                state["last_accepted"] = historical
            state["status"] = "running"
        journal = self.state_dir / "events.jsonl"
        latest = last_state_event(journal)
        # A valid live copy can be ahead of a torn journal. Start a fresh full
        # record in that case so the appended history is independently restorable.
        if not latest or latest.get("sequence") != state["event_seq"]:
            previous = None
        state["event_seq"] += 1
        event = journal_entry(previous, state, kind, detail,
                              datetime.now(timezone.utc).isoformat())
        append_event(self.state_dir / "events.jsonl", event)
        atomic_json(self.state_dir / "project_state.json", state)
        atomic_json(self.state_dir / "checkpoint_witness.json", checkpoint_witness(event))

    def initialize(self):
        with locked(self.state_dir):
            if any((self.state_dir / name).exists() for name in ("project_state.json","events.jsonl","checkpoint_witness.json")):
                return self._read(repair=True)
            state = {"schema_version": "1", "status": "running", "phases": {f"P{i}": "pending" for i in range(11)},
                     "tasks": {}, "commands": {}, "resources": {"agent_calls": 0, "solver_seconds": 0.0},
                     "started_at": time.time(), "budget": self.budget.model_dump(), "event_seq": 0,
                     "next_action": "submit P0 task", "global_runtime_verified": False}
            self._save(state, "initialize", {})
            return state

    def _historical_acceptance(self, state):
        historical = state.get("last_accepted")
        if historical is None and state["status"] == "completed":
            # Legacy state stores the historical final C registration time.
            audit = state.get("final_audit", {})
            declared = state.get("final_evidence", {}).get("snapshot")
            if declared and audit.get("report", {}).get("snapshot") == declared:
                accepted = historical_acceptance_time(self.state_dir / "events.jsonl", declared, audit.get("event_seq"))
                historical = dict(snapshot=declared, completed=True,
                                  recorded_at=accepted if accepted is not None else audit.get("registered_at"),
                                  date_source="journal_global_acceptance" if accepted is not None else "final_audit_registration")
        return historical

    def _current_verdict(self, state):
        from fms.orchestration.acceptance import global_acceptance
        current = snapshot(self.root)
        historical = self._historical_acceptance(state)
        host_changed = self._sync_host_usage(state)
        solver_changed = self._sync_solver_budget(state)
        self._reconcile_acceptance(state, current)
        result = global_acceptance(self, state, current)
        desired = "completed" if result["completed"] else "running"
        now = time.time()
        if result["completed"] and (historical or {}).get("snapshot") != current:
            historical = dict(snapshot=current, completed=True, recorded_at=now,
                              date_source="global_acceptance")
        if (state["status"] != desired or historical != state.get("last_accepted")
                or host_changed or solver_changed):
            state["status"] = desired
            if historical is not None:
                state["last_accepted"] = historical
            self._save(state, "global_acceptance", result)
        return {**result, "checked_at":now, "last_accepted":historical}

    def status(self):
        with locked(self.state_dir):
            state = self._read()
            result = self._current_verdict(state)
            return {**state, "current_acceptance":result}

    def inspect(self):
        """Read-only status (P-02): same verdict as status(), nothing is created or written."""
        from fms.orchestration.acceptance import global_acceptance
        lock = self.state_dir / "supervisor.lock"
        stream = lock.open("r") if lock.is_file() else None
        try:
            if stream is not None:
                try:
                    fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise RuntimeError("another supervisor holds the lock") from exc
            state = copy.deepcopy(self._read())
            current = snapshot(self.root)
            historical = self._historical_acceptance(state)
            self._sync_host_usage(state)
            ledger = self.state_dir / "solver_budget.json"
            if ledger.is_file():
                header = _ledger_header(ledger)
                # Index (sqlite) ledgers cannot be opened without side effects; keep stored figures.
                if header.get("schema_version") == "1" and isinstance(header.get("leases"), dict):
                    usage = _ledger_plain_summary(header)
                    state["resources"].update(solver_seconds=usage["charged_seconds"],
                        solver_seconds_measured=usage["measured_seconds"],
                        solver_seconds_reserved=usage["reserved_seconds"],
                        solver_seconds_legacy_charge=usage["legacy_charge_seconds"])
            self._reconcile_acceptance(state, current, persist=False)
            result = global_acceptance(self, state, current)
            now = time.time()
            if result["completed"] and (historical or {}).get("snapshot") != current:
                historical = dict(snapshot=current, completed=True, recorded_at=now,
                                  date_source="global_acceptance")
            state["status"] = "completed" if result["completed"] else "running"
            if historical is not None:
                state["last_accepted"] = historical
            verdict = {**result, "checked_at": now, "last_accepted": historical}
            return {**state, "current_acceptance": verdict, "read_only": True}
        finally:
            if stream is not None:
                stream.close()

    def _budget_check(self, state):
        self._sync_host_usage(state)
        persisted = Budget.model_validate(state["budget"])
        if time.time() - state["started_at"] >= persisted.max_wall_time:
            raise GateError("wall-time budget exhausted; operator must renew budget")
        if state["resources"]["agent_calls"] >= persisted.max_agent_calls:
            raise GateError("agent-call budget exhausted")
        # Solver allowance is enforced at search entry by persistent leases.
        # Exhaustion does not prevent non-solver checks or recovery work.

    def submit_task(self, task: TaskSpec):
        task = TaskSpec.model_validate(task)
        with locked(self.state_dir):
            state = self._read()
            for old in state["tasks"].values():
                if old["spec"]["idempotency_key"] == task.idempotency_key:
                    if old["spec"] == task.model_dump():
                        return old
                    raise GateError("idempotency key reused for different task")
            if task.task_id in state["tasks"]:
                raise GateError("task ID already exists")
            if task.snapshot_base != snapshot(self.root):
                raise GateError("stale task snapshot")
            if task.task_id in task.dependencies or any(d not in state["tasks"] for d in task.dependencies):
                raise GateError("invalid task dependencies")
            record = {"spec": task.model_dump(), "status": "pending", "attempts": 0,
                      "decision": None, "execution": None, "reviews": [], "history": [], "findings": []}
            state["tasks"][task.task_id] = record
            self._reconcile_acceptance(state, snapshot(self.root))
            self._save(state, "task_submitted", {"task_id": task.task_id})
            return record

    def decide(self, decision: Decision):
        decision = Decision.model_validate(decision)
        with locked(self.state_dir):
            state = self._read()
            task = state["tasks"][decision.task_id]
            if task["status"] != "pending":
                raise GateError("decision only permitted on pending task")
            if decision.decider_session_id == task["spec"]["planner_session_id"]:
                raise GateError("planner cannot approve own plan")
            task["decision"] = decision.model_dump()
            task["status"] = "ready"
            self._save(state, "decision", decision.model_dump())

    def _prerequisites(self, state, task):
        self._derive_phases(state)
        phase_number = int(task["spec"]["phase_id"][1:])
        if any(state["phases"][f"P{i}"] != "accepted" for i in range(phase_number)):
            raise GateError("earlier phases have not been accepted")
        if any(state["tasks"][d]["status"] != "accepted" for d in task["spec"]["dependencies"]):
            raise GateError("task dependency not accepted")

    def _reconcile_acceptance(self, state, current, persist=True):
        """Revalidate evidence and implicit/explicit dependencies to a fixed point.

        The same invariant runs at new work registration, begin, accept, status,
        and recovery. Invalidations are durable even when a transition is refused.
        """
        invalidated = {}
        previous_phases = dict(state["phases"])
        changed = True
        while changed:
            changed = False
            self._derive_phases(state)
            for task_id, task in state["tasks"].items():
                if task["status"] != "accepted":
                    continue
                try:
                    self._validate_evidence(state, task, current)
                    self._prerequisites(state, task)
                except (ValueError, KeyError) as exc:
                    task["status"] = "changes_requested"
                    invalidated[task_id] = str(exc)
                    changed = True
        self._derive_phases(state)
        if (invalidated or previous_phases != state["phases"]) and persist:
            if invalidated:
                state["next_action"] = "revalidate changed evidence and dependent acceptances"
            self._save(state, "acceptance_reconciled", {"invalidated": invalidated, "snapshot": current})
        return invalidated

    def begin(self, task_id: str):
        with locked(self.state_dir):
            state = self._read()
            self._reconcile_acceptance(state, snapshot(self.root))
            self._budget_check(state)
            task = state["tasks"][task_id]
            if task["status"] not in {"ready", "changes_requested", "failed_infrastructure"}:
                raise GateError("task is not ready for execution")
            if any(t["status"] == "running" for t in state["tasks"].values()):
                raise GateError("one executor at a time")
            phase = task["spec"]["phase_id"]
            self._prerequisites(state, task)
            if task["execution"]:
                task["history"].append({"execution": task["execution"], "reviews": task["reviews"]})
            task["reviews"], task["execution"] = [], None
            task["status"] = "running"
            task["attempts"] += 1
            state["phases"][phase] = "running"
            state["next_action"] = f"execute {task_id}; reconcile uncertain commands before retry"
            self._save(state, "begin", {"task_id": task_id})

    @staticmethod
    def _process_identity(pid):
        try:
            return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
        except (OSError, IndexError):
            return None

    def run_check(self, argv: list[str], session_id: str, timeout: float = 60.0):
        """Durable exclusive check lease; release lock while trusted command runs.

        Child status/resume/acceptance may take the supervisor lock. Another check
        cannot start until this lease settles or is reconciled as uncertain.
        """
        if not argv or not all(isinstance(s, str) and s for s in argv) or not session_id or not math.isfinite(timeout) or timeout <= 0:
            raise GateError("explicit command argv, session and positive timeout required")
        with locked(self.state_dir):
            state = self._read()
            self._sync_solver_budget(state)
            self._budget_check(state)
            if any(c.get("status") in {"running","uncertain"} and state.get("command_reconciliations",{}).get(i,{}).get("status")!="abandoned" for i,c in state["commands"].items()):
                raise GateError("another command lease is running or uncertain; reconcile before retry")
            timeout = min(timeout, state["budget"]["max_wall_time"] - (time.time()-state["started_at"]))
            if any(i.get("status") in {"running", "uncertain"} for i in state.get("invocations",{}).values()):
                raise GateError("provider invocation is running; concurrency is one")
            command_id = uuid.uuid4().hex
            before = snapshot(self.root)
            artifact = self.root / "artifacts" / "checks" / f"{command_id}.txt"
            private_directory(artifact.parent)
            own_ledger = initialize_ledger(self.root, state)
            paths = list(dict.fromkeys(inherited_paths()+[str(own_ledger)]))
            receipt = {"id": command_id, "argv": argv, "session_id": session_id,
                       "snapshot": before, "status": "running", "exit_code": None,
                       "artifact": str(artifact.relative_to(self.root)), "sha256": None, "timeout": timeout,
                       "owner_pid": os.getpid(), "owner_start": self._process_identity(os.getpid()),
                       "solver_budget_paths": paths, "started_at": time.time()}
            inputs={};skip_next=False
            for arg in argv:
                if skip_next:skip_next=False;continue
                if arg in {"--out","--junitxml","-c","-lc"}:skip_next=True;continue
                if arg.startswith(("--out=","--junitxml=")):continue
                candidate=(self.root/arg).resolve()
                if candidate.is_relative_to(self.root) and candidate.is_file():
                    inputs[str(candidate.relative_to(self.root))]=hashlib.sha256(candidate.read_bytes()).hexdigest()
            receipt["input_artifacts"]=inputs
            state["commands"][command_id] = receipt
            self._save(state, "command_started", {"command_id": command_id})
        environment = check_environment()
        environment[SOLVER_ENV] = json.dumps(paths)
        usage_before = solver_summary(own_ledger)
        start = time.monotonic()
        process=None
        read_fd,write_fd=os.pipe()
        try:
            try:
                process = subprocess.Popen(
                    [sys.executable,"-I","-S","-c",LAUNCH_GUARD,str(read_fd),json.dumps(argv)],
                    cwd=self.root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    text=True,env=environment,start_new_session=True,umask=0o077,pass_fds=(read_fd,))
                os.close(read_fd);read_fd=None
                with locked(self.state_dir):
                    state=self._read()
                    state["commands"][command_id].update(child_pid=process.pid,
                        child_start=self._process_identity(process.pid),launch_barrier="pipe-exec-v1")
                    self._save(state,"command_process_started",{"command_id":command_id,"pid":process.pid})
                # No declared command instruction can run before the durable
                # process identity and released supervisor lock above.
                remaining=timeout-(time.monotonic()-start)
                if remaining<=0:raise subprocess.TimeoutExpired(argv,timeout)
                os.write(write_fd,b"G");os.close(write_fd);write_fd=None
                stdout,stderr=process.communicate(timeout=remaining)
                output,code=stdout+stderr,process.returncode
            except subprocess.TimeoutExpired:
                if process is not None:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    stdout,stderr=process.communicate()
                else:stdout,stderr="",""
                output,code=stdout+stderr+f"\nTIMEOUT after {timeout}s\n",124
            except OSError as exc:
                output,code=f"OSERROR: {type(exc).__name__}: {exc}\n",127
        finally:
            for descriptor in [read_fd,write_fd]:
                if descriptor is not None:os.close(descriptor)
            # Also covers a journal/lock exception: do not leak an unsupervised
            # guard or a running command. The durable lease remains uncertain.
            if process is not None:
                if process.poll() is None:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                process.communicate()
        private_text(artifact, output)
        usage_after = solver_summary(own_ledger)
        output_artifacts={}
        for index,arg in enumerate(argv):
            value=arg.split("=",1)[1] if arg.startswith("--junitxml=") else argv[index+1] if arg in {"--junitxml","--out"} and index+1<len(argv) else None
            if value is None:continue
            output=(self.root/value).resolve()
            if not output.is_relative_to(self.root):continue
            files=[output] if output.is_file() else list(output.rglob("*")) if output.is_dir() else []
            for file in files:
                if file.is_file() and not file.is_symlink():output_artifacts[str(file.relative_to(self.root))]=hashlib.sha256(file.read_bytes()).hexdigest()
        with locked(self.state_dir):
            state = self._read()
            receipt = state["commands"][command_id]
            receipt.update(status="finished", exit_code=code,
                           sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                           runtime=time.monotonic()-start, finished_at=time.time(),output_artifacts=output_artifacts)
            receipt['solver_usage'] = {
                'measured_seconds':usage_after['measured_seconds']-usage_before['measured_seconds'],
                'charged_seconds_delta':usage_after['charged_seconds']-usage_before['charged_seconds'],
                'reserved_seconds':usage_after['reserved_seconds'],
                'denied_calls':usage_after['denied_calls']-usage_before['denied_calls']}
            receipt['solver_budget_exhausted'] = receipt['solver_usage']['denied_calls'] > 0
            if snapshot(self.root) != before:
                receipt["status"] = "source_changed"
            self._save(state, "command_finished", {"command_id": command_id, "exit_code": code})
            return receipt

    def abandon_uncertain_command(self, command_id, reason):
        """Explicit reconciliation after inspection; never manufactures success.

        Kill a known surviving orphan process group, retain the uncertain receipt
        as abandoned, and allow later work only after this explicit disposition.
        """
        if not reason.strip():raise GateError("reconciliation reason required")
        with locked(self.state_dir):
            state=self._read();receipt=state["commands"][command_id]
            if receipt["status"]!="uncertain":raise GateError("only uncertain commands may be abandoned")
            child=receipt.get("child_pid")
            if child and self._process_identity(child)==receipt.get("child_start"):
                try:os.killpg(child,signal.SIGKILL)
                except ProcessLookupError:pass
            resolution={"status":"abandoned","reason":reason,"reconciled_at":time.time(),"command_id":command_id,
                        "original_receipt_sha256":hashlib.sha256(json.dumps(receipt,sort_keys=True).encode()).hexdigest()}
            state.setdefault("command_reconciliations",{})[command_id]=resolution
            self._save(state,"command_abandoned",resolution)
            return resolution

    def _artifact(self, relative: str):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise GateError(f"missing or external evidence: {relative}")
        return path

    def _check_receipts(self, state, ids, expected_snapshot, session_id, require_success=True):
        if len(set(ids)) != len(ids):
            raise GateError("duplicate checks")
        for check in ids:
            receipt = state["commands"].get(check)
            if not receipt or receipt["status"] != "finished" or receipt["exit_code"] is None:
                raise GateError("check not executed to completion")
            if require_success and receipt["exit_code"] != 0:
                raise GateError("check not executed successfully")
            if receipt["snapshot"] != expected_snapshot or receipt["session_id"] != session_id:
                raise GateError("check belongs to other snapshot or session")
            self._verify_manifest(list(receipt.get("input_artifacts",{})),receipt.get("input_artifacts",{}))
            path = self._artifact(receipt["artifact"])
            if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["sha256"]:
                raise GateError("check evidence has changed")

    def _manifest(self, paths):
        return {path: hashlib.sha256(self._artifact(path).read_bytes()).hexdigest() for path in paths}

    def _verify_manifest(self, paths, manifest):
        if manifest is None or set(manifest) != set(paths):
            raise GateError("incomplete evidence manifest")
        for path in paths:
            actual = hashlib.sha256(self._artifact(path).read_bytes()).hexdigest()
            if actual != manifest[path]:
                raise GateError(f"evidence has changed: {path}")

    def _validate_evidence(self, state, task, current):
        """Single acceptance predicate shared by accept and prerequisite gates."""
        if not task["execution"] or not all(self._round_passed(task, r) for r in (1, 2)):
            raise GateError("two clean independent rounds required")
        execution = ExecutionReport.model_validate(task["execution"])
        if execution.snapshot != current or any(f["status"] == "open" for f in task["findings"]):
            raise GateError("stale snapshot or unresolved findings")
        if any(execution.exit_codes) or execution.unresolved_items:
            raise GateError("failed execution cannot be accepted")
        self._check_receipts(state, execution.commands, current, execution.executor_session_id)
        self._verify_manifest(execution.artifacts, task.get("execution_manifest"))
        for changed_file in execution.changed_files:
            self._artifact(changed_file)
        forbidden_sessions = {execution.executor_session_id, task["spec"]["planner_session_id"],
                              task["decision"]["decider_session_id"]}
        sessions = set()
        for entry in task["reviews"]:
            report = ReviewReport.model_validate(entry["report"])
            if report.snapshot != current or report.verdict != "pass" or report.backend_kind == "replay":
                raise GateError("invalid final review")
            if report.reviewer_session_id in forbidden_sessions | sessions:
                raise GateError("review sessions are not independent")
            sessions.add(report.reviewer_session_id)
            self._check_receipts(state, report.checks_executed, current, report.reviewer_session_id)
            self._verify_manifest(report.evidence_paths, entry.get("evidence_manifest"))

    def record_execution(self, report: ExecutionReport):
        report = ExecutionReport.model_validate(report)
        with locked(self.state_dir):
            state = self._read()
            task = state["tasks"][report.task_id]
            if task["status"] != "running" or report.snapshot != snapshot(self.root):
                raise GateError("execution is not current")
            if any(report.exit_codes) or report.unresolved_items:
                raise GateError("failed tests or unresolved items block review")
            self._check_receipts(state, report.commands, report.snapshot, report.executor_session_id)
            for path in report.artifacts + report.changed_files:
                self._artifact(path)
            task["execution"] = report.model_dump()
            task["execution_manifest"] = self._manifest(report.artifacts)
            task["status"] = "review"
            state["phases"][task["spec"]["phase_id"]] = "review"
            state["next_action"] = f"independent A/B review round 1 of {report.task_id}"
            self._save(state, "execution_report", {"task_id": report.task_id})

    def submit_review(self, report: ReviewReport, round_number: int):
        report = ReviewReport.model_validate(report)
        with locked(self.state_dir):
            state = self._read()
            task = state["tasks"][report.task_id]
            if task["status"] not in {"review", "changes_requested"} or not task["execution"]:
                raise GateError("task is not under review")
            if report.snapshot != snapshot(self.root) or report.snapshot != task["execution"]["snapshot"]:
                raise GateError("stale review")
            if report.backend_kind == "replay":
                raise GateError("replay is not real independent review")
            if report.role not in {"math_verifier", "simulation_verifier"} or round_number not in {1, 2}:
                raise GateError("phase requires A/B rounds 1 and 2")
            if report.reviewer_session_id in {task["execution"]["executor_session_id"], task["spec"]["planner_session_id"], task["decision"]["decider_session_id"]}:
                raise GateError("reviewer must be independent from implementation roles")
            if any(r["report"]["reviewer_session_id"] == report.reviewer_session_id for r in task["reviews"]):
                raise GateError("each review requires a new session")
            if any(r["round"] == round_number and r["report"]["role"] == report.role for r in task["reviews"]):
                raise GateError("duplicate role/round")
            if round_number == 2 and not self._round_passed(task, 1):
                raise GateError("round 1 is not clean")
            self._check_receipts(state, report.checks_executed, report.snapshot, report.reviewer_session_id,
                                 require_success=report.verdict == "pass")
            manifest = self._manifest(report.evidence_paths)
            task["reviews"].append({"round": round_number, "report": report.model_dump(),
                                    "evidence_manifest": manifest})
            task["findings"].extend([f.model_dump() for f in report.findings])
            if report.verdict != "pass":
                task["status"] = "changes_requested" if report.verdict == "changes" else "blocked_external"
                state["phases"][task["spec"]["phase_id"]] = task["status"]
            self._save(state, "review", {"task_id": report.task_id, "round": round_number, "verdict": report.verdict})

    @staticmethod
    def _round_passed(task, number):
        reports = [r["report"] for r in task["reviews"] if r["round"] == number]
        return len(reports) == 2 and {r["role"] for r in reports} == {"math_verifier", "simulation_verifier"} and all(r["verdict"] == "pass" for r in reports)

    def resolve_finding(self, task_id, finding_id, correction_evidence):
        """A resolution is provisional until two new independent clean rounds pass."""
        with locked(self.state_dir):
            state = self._read()
            task = state["tasks"][task_id]
            self._artifact(correction_evidence)
            matching = [f for f in task["findings"] if f["finding_id"] == finding_id]
            if not matching or task["status"] not in {"running", "changes_requested"}:
                raise GateError("unknown finding or correction not in progress")
            for finding in matching:
                finding["status"] = "resolved"
            self._save(state, "finding_corrected", {"task_id": task_id, "finding_id": finding_id, "evidence": correction_evidence})

    def accept(self, task_id: str):
        with locked(self.state_dir):
            state = self._read()
            current = snapshot(self.root)
            self._reconcile_acceptance(state, current)
            task = state["tasks"][task_id]
            if task["status"] != "review":
                raise GateError("task must be under review before acceptance")
            self._prerequisites(state, task)
            self._validate_evidence(state, task, current)
            if task["spec"]["phase_id"] == "P10":
                from fms.orchestration.acceptance import validate_final_audit, registered_engineering
                unmet=registered_engineering(self,state,current)+validate_final_audit(self,state,current)
                if unmet:raise GateError("P10 final gate: " + "; ".join(unmet))
            task["status"] = "accepted"
            phase = task["spec"]["phase_id"]
            state["next_action"] = f"plan P{int(phase[1:])+1}" if phase != "P10" else "global audit"
            self._save(state, "task_accepted", {"task_id": task_id, "snapshot": current})

    def resume(self):
        with locked(self.state_dir):
            state = self._read(repair=True)
            current = snapshot(self.root)
            for receipt in state["commands"].values():
                if receipt["status"] == "running":
                    identity = self._process_identity(receipt.get("owner_pid", -1))
                    if identity is None or identity != receipt.get("owner_start"):
                        receipt["status"] = "uncertain"
            for task in state["tasks"].values():
                if task["status"] == "running":
                    task["status"] = "failed_infrastructure"
                    state["next_action"] = "reconcile uncertain side effects before explicitly restarting task"
                elif task["execution"] and task["execution"]["snapshot"] != current:
                    task["status"] = "changes_requested"
                    state["phases"][task["spec"]["phase_id"]] = "changes_requested"
                    state["next_action"] = "changed snapshot: rerun checks and independent reviews"
            self._current_verdict(state)
            journal = self.state_dir / "events.jsonl"
            latest = last_state_event(journal)
            if not latest or latest.get("kind") != "resume_reconcile" or state != self._read():
                self._save(state, "resume_reconcile", {})
            return state

    def _fixture_review(self, state, backend, role, task, context, current):
        """The P10 lab reviews its just-executed fixture inside an outer execution task."""
        from fms.orchestration.codex_backend import CodexBackend
        from fms.orchestration.runtime_cycle import MAX_CALLS, stage_role, transition
        if not isinstance(backend, CodexBackend) or not context.get("workspace"):
            return False
        workspace = Path(context["workspace"]).resolve()
        folder = workspace.parent
        path = folder / "cycle.json"
        if not folder.is_relative_to(self.root / "artifacts") or not path.is_file():
            return False
        cycle = json.loads(path.read_bytes())
        stage = cycle.get("stage")
        if type(stage) is not int or stage not in range(1, MAX_CALLS, 2):
            return False
        expected_workspace = "review_fault" if stage == 1 else f"review_corrected_{stage//2}"
        key = hashlib.sha256(f"{folder}:{stage}".encode()).hexdigest()[:32]
        if (workspace.name != expected_workspace or role != stage_role(stage)
                or context.get("invocation_key") != key or cycle.get("task_id") != task.task_id
                or cycle.get("max_calls") != MAX_CALLS
                or cycle.get("snapshot") != current or cycle.get("status") != "RUNNING"
                or len(cycle.get("invocation_keys", [])) != stage or len(cycle.get("results", [])) != stage):
            return False
        previous_key = cycle["invocation_keys"][-1]
        if previous_key != hashlib.sha256(f"{folder}:{stage-1}".encode()).hexdigest()[:32]:
            return False
        previous = state.get("invocations", {}).get(previous_key, {})
        if (previous.get("kind") != "codex" or previous.get("role") != "executor"
                or previous.get("task_id") != task.task_id or previous.get("status") != "finished"):
            return False
        self._verify_manifest([previous["result_path"]], {previous["result_path"]:previous["result_sha256"]})
        result = json.loads(self._artifact(previous["result_path"]).read_bytes())
        before = result.get("fixture_after")
        after = snapshot(workspace)
        if stage == 1:
            fault = cycle.get("fault_injection", {})
            if not fault.get("declared") or fault.get("source_before") != before or fault.get("source_after") != after:
                return False
        elif after != before:
            return False
        return (result == cycle["results"][-1] and result.get("provider") == "codex-cli-chatgpt"
                and result.get("invocation_id") == previous_key
                and result.get("snapshot") == current and transition(result, stage-1) == "review")

    def _validate_invocation_role(self, state, record, task, role, backend, context):
        current = snapshot(self.root)
        self._reconcile_acceptance(state, current)
        self._prerequisites(state, record)
        if role in {"math_verifier", "simulation_verifier"}:
            if not self._fixture_review(state, backend, role, task, context, current):
                execution = record.get("execution")
                if (record["status"] not in {"review", "changes_requested"} or not execution
                        or execution.get("snapshot") != current):
                    raise GateError("reviewer requires a current execution under review")
                self._check_receipts(state, execution["commands"], current, execution["executor_session_id"])
                self._verify_manifest(execution["artifacts"], record.get("execution_manifest"))
                return
        elif role == "final_auditor":
            if task.phase_id != "P10" or record["status"] != "review":
                raise GateError("final auditor requires a current P10 task under review")
            self._validate_evidence(state, record, current)
            from fms.orchestration.acceptance import registered_engineering
            unmet = registered_engineering(self, state, current)
            if unmet:
                raise GateError("final auditor requires current engineering evidence: " + "; ".join(unmet))
            return
        elif role != "executor":
            raise GateError("unsupported real invocation role")
        if record["status"] not in {"ready", "running", "changes_requested", "failed_infrastructure"}:
            raise GateError("task is not eligible for an executor invocation")
        if any(other is not record and other["status"] == "running" for other in state["tasks"].values()):
            raise GateError("another task has an active executor")

    def _prepared_task(self, state, task_id, *, require_decision=False, role="executor", backend=None, context=None):
        if task_id not in state["tasks"]:
            raise GateError("unknown invocation task: " + str(task_id))
        record = state["tasks"][task_id]
        task = TaskSpec.model_validate(record["spec"])
        if task.task_id != task_id:
            raise GateError("invocation task identity mismatch")
        if require_decision:
            if not record.get("decision"):
                raise GateError("invocation requires a recorded task decision")
            decision = Decision.model_validate(record["decision"])
            if decision.task_id != task_id or decision.decider_session_id == task.planner_session_id:
                raise GateError("invalid invocation task decision")
            self._validate_invocation_role(state, record, task, role, backend, context or {})
        self._budget_check(state)
        return task

    def prepare_runtime_task(self, task_id):
        """Reject invalid fixture starts before creating the resumable cycle."""
        with locked(self.state_dir):
            state = self._read()
            try:
                self._prepared_task(state, task_id, require_decision=True)
            except (ValueError, KeyError) as exc:
                self._save(state, "agent_preparation_failed", {"task_id":task_id,
                           "error_type":type(exc).__name__, "charged":False})
                raise

    def invoke(self, backend, role, task_id, context):
        """Journal before launch; a repeated key reconciles, never repeats uncertainty."""
        context = dict(context)
        key = context.get("invocation_key") or uuid.uuid4().hex
        if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",key):
            raise GateError("invalid invocation key")
        requested_timeout=float(context.get("timeout",300))
        if not math.isfinite(requested_timeout) or requested_timeout<=0:raise GateError("positive finite provider timeout required")
        request_hash = hashlib.sha256(json.dumps({"role":role,"task":task_id,"context":context},
                                                sort_keys=True,allow_nan=False).encode()).hexdigest()
        with locked(self.state_dir):
            state = self._read()
            invocations = state.setdefault("invocations", {})
            old = invocations.get(key)
            if old:
                if old["request_hash"] != request_hash:
                    raise GateError("invocation key reused with different request")
                if old["status"] == "finished":
                    self._verify_manifest([old["result_path"]], {old["result_path"]:old["result_sha256"]})
                    return json.loads(self._artifact(old["result_path"]).read_text())
                result_path = self.root / old["result_path"]
                if old["status"] in {"running", "uncertain"} and result_path.is_file():
                    raw = self._artifact(old["result_path"]).read_bytes()
                    result = json.loads(raw)
                    if result.get("invocation_id") != key or result.get("request_hash") != request_hash:
                        raise GateError("unreconciled invocation result identity")
                    old.update(status="finished",result_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest(),
                               reconciled=True,finished_at=time.time())
                    summary = result_path.parent/"shareable_receipt.json"
                    atomic_json(summary, shareable_receipt(result, raw_bytes=raw))
                    old["shareable_sha256"] = hashlib.sha256(summary.read_bytes()).hexdigest()
                    self._save(state,"agent_invocation_reconciled",{"invocation_id":key})
                    return result
                raise GateError("uncertain or failed invocation: reconcile side effects; no automatic retry")
            try:
                task = self._prepared_task(state, task_id,
                                           require_decision=getattr(backend, "requires_decision", False),
                                           role=role, backend=backend, context=context)
                budget = Budget.model_validate(state["budget"])
                paths = list(dict.fromkeys(inherited_paths() + [str(initialize_ledger(self.root, state))]))
                allowance = min(budget.max_wall_time - (time.time()-state["started_at"]), requested_timeout)
                if allowance <= 0:
                    raise GateError("wall-time budget exhausted")
                budget = budget.model_copy(update={"max_wall_time": allowance})
                preflight = getattr(backend, "preflight", None)
                if preflight:
                    preflight(role, task, {**context, "project_root":str(self.root), "solver_budget_paths":paths}, budget)
                remaining = state["budget"]["max_wall_time"] - (time.time() - state["started_at"])
                if remaining <= 0:
                    raise GateError("wall-time budget exhausted during preparation")
                budget = budget.model_copy(update={"max_wall_time":min(allowance, remaining)})
            except (ValueError, KeyError, OSError, BackendUnavailable) as exc:
                self._save(state, "agent_preparation_failed", {"invocation_id":key,
                           "task_id":task_id, "error_type":type(exc).__name__, "charged":False})
                raise
            if any(c.get("status") in {"running","uncertain"} and state.get("command_reconciliations",{}).get(i,{}).get("status")!="abandoned" for i,c in state["commands"].items()):
                raise GateError("command lease active or uncertain; concurrency is one")
            if any(i["status"] in {"running", "uncertain"} for i in invocations.values()):
                raise GateError("another provider invocation is running")
            result_path = f"artifacts/runtime/invocations/{key}/result.json"
            invocations[key] = {"id":key,"role":role,"task_id":task_id,"kind":backend.kind,
                "status":"running","request_hash":request_hash,"result_path":result_path,
                "snapshot":snapshot(self.root),"started_at":time.time(),
                "owner_pid":os.getpid(),"owner_start":self._process_identity(os.getpid())}
            state["resources"]["agent_calls"] += 1
            state["resources"]["provider_agent_calls"] = state["resources"].get("provider_agent_calls",0)+1
            self._save(state,"agent_invocation",{"invocation_id":key,"role":role,"task_id":task_id,"kind":backend.kind})
        context.update(invocation_id=key, request_hash=request_hash, solver_budget_paths=paths,
                       result_path=str(self.root/result_path), project_root=str(self.root))
        try:
            out = private_directory((self.root/result_path).parent)
            result = backend.run(role,task,context,budget)
            result.update(invocation_id=key,request_hash=request_hash)
            atomic_json(self.root/result_path,result)
            atomic_json(out/"shareable_receipt.json", shareable_receipt(result))
        except Exception as exc:
            with locked(self.state_dir):
                state=self._read()
                failure = {"invocation_id":key, "request_hash":request_hash, "type":type(exc).__name__}
                state["invocations"][key].update(status="failed", error_type=type(exc).__name__)
                out = private_directory((self.root/result_path).parent)
                atomic_json(out/"failure.json", failure)
                summary = out/"shareable_receipt.json"
                atomic_json(summary, shareable_receipt(failure, status="failed"))
                state["invocations"][key].update(failure_sha256=hashlib.sha256((out/"failure.json").read_bytes()).hexdigest(),
                                                shareable_sha256=hashlib.sha256(summary.read_bytes()).hexdigest())
                self._save(state,"agent_invocation_failed",{"invocation_id":key})
            raise
        with locked(self.state_dir):
            state=self._read();state["invocations"][key].update(status="finished",finished_at=time.time(),
                shareable_sha256=hashlib.sha256((out/"shareable_receipt.json").read_bytes()).hexdigest(),
                result_sha256=hashlib.sha256((self.root/result_path).read_bytes()).hexdigest())
            self._save(state,"agent_invocation_finished",{"invocation_id":key})
        return result

    def reconcile_invocation(self, key, reason):
        """Explicit disposition after inspecting an orphan's receipts and effects.

        Old reservations without owner metadata require the operator's inspection.
        A durable matching result is recovered. Abandonment retains every charge.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise GateError("invocation reconciliation requires a reason")
        with locked(self.state_dir):
            state = self._read()
            item = state.get("invocations", {}).get(key)
            if not item:
                raise GateError("unknown invocation")
            if item.get("status") in {"finished", "abandoned"}:
                return item
            if item.get("status") not in {"running", "uncertain"}:
                raise GateError("invocation is not uncertain")
            path = self.root / item["result_path"]
            if path.exists():
                path = self._artifact(item["result_path"])
                raw = path.read_bytes()
                result = json.loads(raw)
                if result.get("invocation_id") != key or result.get("request_hash") != item["request_hash"]:
                    raise GateError("unreconciled invocation result identity")
                item.update(status="finished", result_sha256=hashlib.sha256(raw).hexdigest())
                summary = path.parent/"shareable_receipt.json"
                atomic_json(summary, shareable_receipt(result, raw_bytes=raw))
                item["shareable_sha256"] = hashlib.sha256(summary.read_bytes()).hexdigest()
            else:
                pid, start = item.get("owner_pid"), item.get("owner_start")
                if start is not None and self._process_identity(pid) == start:
                    raise GateError("invocation owner is still running")
                item["status"] = "abandoned"
            item.update(reconciled=True, finished_at=time.time(), reconciliation_reason=reason)
            self._save(state, "agent_invocation_reconciled", {"invocation_id":key, "status":item["status"]})
            return item

    def revise_budget(self, budget: Budget, *, decision_id: str, reason: str):
        """Explicit bounded local-resource decision; never grants extra API spend.

        The authorized coordinator supplies the decision. Reports cannot invoke
        this method. Start time, usage and history remain unchanged.
        """
        budget = Budget.model_validate(budget.model_dump())
        if not decision_id.strip() or not reason.strip():
            raise GateError("budget revision requires a recorded decision and reason")
        with locked(self.state_dir):
            state = self._read()
            self._sync_solver_budget(state)
            previous = Budget.model_validate(state["budget"])
            if budget.monetary_limit > previous.monetary_limit:
                raise GateError("additional monetary spending requires operator authorization outside this API")
            if budget.backend != previous.backend or budget.concurrency != previous.concurrency:
                raise GateError("budget revision cannot change backend or concurrency")
            if (budget.max_wall_time <= time.time() - state["started_at"]
                    or budget.max_agent_calls < state["resources"]["agent_calls"]
                    or budget.max_solver_seconds < state["resources"]["solver_seconds"]):
                raise GateError("revised budget must cover consumed resources and remaining wall time")
            state["budget"] = budget.model_dump()
            self._save(state, "budget_revision", {"decision_id": decision_id, "reason": reason,
                       "previous": previous.model_dump(), "revised": budget.model_dump()})
            return state["budget"]

    def register_final_evidence(self, path):
        from fms.orchestration.acceptance import evaluate_engineering
        with locked(self.state_dir):
            state=self._read();current=snapshot(self.root)
            relative=str(Path(path).resolve().relative_to(self.root)) if Path(path).is_absolute() else str(path)
            manifest=json.loads(self._artifact(relative).read_text())
            unmet=evaluate_engineering(self,state,manifest,current)
            if unmet:
                raise GateError("final engineering evidence incomplete: " + "; ".join(unmet))
            state["final_evidence"]={"path":relative,"sha256":self._manifest([relative])[relative],"snapshot":current}
            self._save(state,"final_evidence_registered",state["final_evidence"])
            return {"engineering_verified":True,"snapshot":current}

    def submit_final_audit(self, report):
        report=ReviewReport.model_validate(report)
        with locked(self.state_dir):
            state=self._read();current=snapshot(self.root)
            if report.role != "final_auditor" or report.verdict != "pass" or report.snapshot != current or report.backend_kind == "replay":
                raise GateError("new clean current final auditor required")
            self._reconcile_acceptance(state,current)
            if any(state["phases"][f"P{i}"] != "accepted" for i in range(10)):
                raise GateError("P0-P9 must be accepted before final C")
            p10=[t for t in state["tasks"].values() if t["spec"]["phase_id"]=="P10"]
            if not p10 or report.task_id not in [t["spec"]["task_id"] for t in p10]:
                raise GateError("final auditor must target P10")
            for task in p10:self._validate_evidence(state,task,current)
            used=set()
            for task in state["tasks"].values():
                used.update([task["spec"]["planner_session_id"],task["decision"]["decider_session_id"]])
                if task.get("execution"):used.add(task["execution"]["executor_session_id"])
                used.update(r["report"]["reviewer_session_id"] for r in task["reviews"])
                for old in task.get("history",[]):
                    if old.get("execution"):used.add(old["execution"]["executor_session_id"])
                    used.update(r["report"]["reviewer_session_id"] for r in old.get("reviews",[]))
            if report.reviewer_session_id in used:
                raise GateError("final auditor session is not new")
            self._check_receipts(state,report.checks_executed,current,report.reviewer_session_id)
            from fms.orchestration.acceptance import registered_engineering
            unmet=registered_engineering(self,state,current)
            if unmet:raise GateError("engineering evidence changed: "+"; ".join(unmet))
            state["final_audit"]={"report":report.model_dump(),"evidence_manifest":self._manifest(report.evidence_paths),
                                  "registered_at":time.time(),"event_seq":state["event_seq"]+1}
            self._save(state,"final_auditor",{"session_id":report.reviewer_session_id,"snapshot":current})

    def acceptance(self):
        with locked(self.state_dir):
            return self._current_verdict(self._read())
