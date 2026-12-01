"""Typed agent data: reports never constitute executable shell instructions."""
from typing import Annotated, Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier, Nonnegative, Positive

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Phase = Literal["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"]
Status = Literal["pending", "ready", "running", "review", "changes_requested", "accepted", "blocked_external", "failed_infrastructure"]


class TaskSpec(StrictModel):
    schema_version: Literal["1"] = "1"
    task_id: Identifier
    phase_id: Phase
    requirement_ids: Annotated[list[Identifier], Field(min_length=1)]
    dependencies: list[Identifier]
    scope: Identifier
    acceptance_checks: Annotated[list[Identifier], Field(min_length=1)]
    snapshot_base: Hash
    planner_session_id: Identifier
    idempotency_key: Identifier


class Decision(StrictModel):
    schema_version: Literal["1"] = "1"
    task_id: Identifier
    decision_id: Identifier
    decider_session_id: Identifier
    selected_alternative: Identifier
    alternatives: Annotated[list[Identifier], Field(min_length=1)]
    rationale: Identifier
    assumptions: list[str]

    @model_validator(mode="after")
    def selected(self):
        if self.selected_alternative not in self.alternatives:
            raise ValueError("selected alternative must be documented")
        return self


class ExecutionReport(StrictModel):
    schema_version: Literal["1"] = "1"
    task_id: Identifier
    executor_session_id: Identifier
    snapshot: Hash
    changed_files: list[Identifier]
    commands: Annotated[list[Identifier], Field(min_length=1)]  # supervisor command receipt IDs
    exit_codes: list[int]
    artifacts: Annotated[list[Identifier], Field(min_length=1)]
    unresolved_items: list[str]

    @model_validator(mode="after")
    def commands_match(self):
        if len(self.commands) != len(self.exit_codes) or len(self.commands) != len(set(self.commands)):
            raise ValueError("commands and exit codes must match one-to-one")
        return self


class Finding(StrictModel):
    finding_id: Identifier
    severity: Literal["critical", "high", "medium", "low"]
    requirement_id: Identifier
    reproduction: Identifier
    observed: Identifier
    expected: Identifier
    status: Literal["open", "resolved"]


class ReviewReport(StrictModel):
    schema_version: Literal["1"] = "1"
    task_id: Identifier
    reviewer_session_id: Identifier
    role: Literal["math_verifier", "simulation_verifier", "final_auditor"]
    snapshot: Hash
    verdict: Literal["pass", "changes", "blocked"]
    checks_executed: Annotated[list[Identifier], Field(min_length=1)]  # command receipt IDs
    findings: list[Finding]
    evidence_paths: Annotated[list[Identifier], Field(min_length=1)]
    backend_kind: Literal["host", "command", "replay", "codex"]

    @model_validator(mode="after")
    def honest_verdict(self):
        if self.verdict == "pass" and any(f.status == "open" for f in self.findings):
            raise ValueError("pass cannot include unresolved findings")
        return self


class Budget(StrictModel):
    schema_version: Literal["1"] = "1"
    max_wall_time: Positive = 3600.0
    max_agent_calls: Annotated[int, Field(ge=0)] = 40
    max_solver_seconds: Nonnegative = 300.0
    concurrency: Annotated[int, Field(ge=1, le=1)] = 1
    monetary_limit: Nonnegative = 0.0
    backend: Literal["host", "command", "replay"] = "host"
