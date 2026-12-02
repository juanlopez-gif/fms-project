"""Existing ChatGPT-authenticated Codex CLI, isolated per invocation.

Only operator context chooses workspace/prompt; returned model JSON is data. Tool
execution evidence is taken from CLI events, not model claims. No API key fallback.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import shlex
import shutil
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
import time
from fms.orchestration.backend import BackendUnavailable
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.orchestration.provider_io import private_directory, private_text, provider_environment

class ProviderFinding(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    finding_id: str=Field(min_length=1)
    severity: Literal["critical","high","medium","low"]
    requirement_id: str=Field(min_length=1)
    reproduction: str=Field(min_length=1)
    observed: str=Field(min_length=1)
    expected: str=Field(min_length=1)


class ProviderReport(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    verdict: Literal["executed","changes","pass","blocked"]
    summary: str=Field(min_length=1)
    findings: list[ProviderFinding]
    changed_files: list[str]


REPORT_SCHEMA=ProviderReport.model_json_schema()


def semantic_command(command):
    """Accept actual standalone Python check invocation, never echo or prose."""
    try:parts=shlex.split(command)
    except (ValueError,TypeError):return False
    if len(parts)==3 and Path(parts[0]).name in {"bash","sh","zsh"} and parts[1] in {"-c","-lc"}:
        return semantic_command(parts[2])
    return len(parts)==3 and Path(parts[0]).name in {"python3","python"} and parts[1:]==["-B","check.py"]


def workspace_files(workspace):
    files={}
    for path in workspace.rglob("*"):
        if path.is_symlink():raise BackendUnavailable("symlink in provider workspace")
        if path.is_file():files[str(path.relative_to(workspace))]=hashlib.sha256(path.read_bytes()).hexdigest()
    return files


class CodexBackend:
    kind = "codex"
    requires_decision = True

    def __init__(self, executable="codex", on_launch=None):
        self.executable=executable
        self.on_launch=on_launch
        self._process=None
        self._lock=threading.Lock()

    @staticmethod
    def parse_events(text):
        events=[json.loads(line) for line in text.splitlines() if line.strip()]
        threads=[e["thread_id"] for e in events if e.get("type")=="thread.started"]
        turns=[e for e in events if e.get("type")=="turn.completed"]
        if len(threads)!=1 or len(turns)!=1 or any(e.get("type")=="turn.failed" for e in events):
            raise BackendUnavailable("missing unique real thread/turn completion")
        checks=[]
        for event in events:
            item=event.get("item",{})
            if event.get("type")=="item.completed" and item.get("type")=="command_execution":
                if type(item.get("exit_code")) is not int:
                    raise BackendUnavailable("command event has no actual exit status")
                checks.append({"id":item["id"],"command":item.get("command"),"exit_code":item["exit_code"],
                               "output":item.get("aggregated_output",""),"session_id":threads[0]})
        usage=turns[0].get("usage")
        if not isinstance(usage,dict) or type(usage.get("input_tokens")) is not int or type(usage.get("output_tokens")) is not int:
            raise BackendUnavailable("actual provider token usage missing")
        if not checks:
            raise BackendUnavailable("no real provider-owned executed checks")
        return threads[0],usage,checks

    def preflight(self, role, task, context, budget):
        workspace = Path(context["workspace"]).resolve()
        root = Path(context["project_root"]).resolve()
        if not workspace.is_dir() or not workspace.is_relative_to(root / "artifacts"):
            raise ValueError("provider workspace must be an isolated artifact directory")
        if role not in {"executor", "math_verifier", "simulation_verifier", "final_auditor"}:
            raise ValueError("unsupported fixture role")
        if not isinstance(context.get("prompt"), str) or not context["prompt"].strip():
            raise ValueError("fixture requires a nonempty prompt")
        if not shutil.which(self.executable):
            raise BackendUnavailable("Codex executable unavailable")
        files = workspace_files(workspace)
        if set(files) != {"SPEC.txt", "check.py", "helper.py"}:
            raise ValueError("unexpected fixture files")
        return workspace, root, files

    def run(self,role,task,context,budget):
        workspace, root, files_before = self.preflight(role, task, context, budget)
        result_path=Path(context["result_path"]).resolve()
        if not result_path.is_relative_to(root/"artifacts"):
            raise ValueError("provider result must remain in artifacts")
        out=private_directory(result_path.parent)
        schema=out/"schema.json";atomic_json(schema,REPORT_SCHEMA)
        final=out/"final.json"
        readonly=role in {"math_verifier","simulation_verifier","final_auditor"}
        source_before=snapshot(workspace);project_before=snapshot(root)
        argv=[self.executable,"exec","--ignore-user-config","--skip-git-repo-check",
              "--ephemeral","--json","--color","never","--sandbox","read-only" if readonly else "workspace-write",
              "-c",'forced_login_method="chatgpt"',"-c",'approval_policy="never"',
              "-c",f'sqlite_home={json.dumps(str(out/"sqlite"))}',
              "-c",f'log_dir={json.dumps(str(out/"logs"))}',
              "--cd",str(workspace),"--output-schema",str(schema),"--output-last-message",str(final),"-"]
        environment=provider_environment(codex=True, solver_paths=context.get("solver_budget_paths"))
        prompt=("You are a fresh independent "+role+" session on an explicitly isolated runtime proof fixture. "
                "Do not access other project artifacts or history. No network, provider calls, subagents or packages. "
                "Only inspect this workspace; executors may edit helper.py only; reviewers must not edit source. "
                "Run the exact standalone command python3 -B check.py using the shell tool; do not combine it with cd, echo, or other commands. Do not claim tests without running them. "
                "Return structured facts and genuine findings, not a predetermined approval.\n"+context["prompt"])
        private_text(out/"request.txt", prompt)
        started=time.time()
        with self._lock:
            if self._process is not None:raise BackendUnavailable("backend already running")
            if self.on_launch is not None:
                self.on_launch(context["invocation_id"], role)
            self._process=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                text=True,env=environment,cwd=workspace,start_new_session=True,umask=0o077)
            process=self._process
        try:
            try:stdout,stderr=process.communicate(prompt,timeout=budget.max_wall_time)
            except subprocess.TimeoutExpired:
                self.cancel();stdout,stderr=process.communicate()
                private_text(out/"events.jsonl", stdout);private_text(out/"stderr.txt", stderr)
                raise BackendUnavailable("Codex timeout; process group cancelled")
            private_text(out/"events.jsonl", stdout);private_text(out/"stderr.txt", stderr)
            if process.returncode:raise BackendUnavailable(f"Codex exited {process.returncode}; see {out/'stderr.txt'}")
            thread,usage,checks=self.parse_events(stdout)
            report=ProviderReport.model_validate_json(final.read_text()).model_dump()
            if report["verdict"]=="pass" and report["findings"]:
                raise BackendUnavailable("pass contains findings")
            after=snapshot(workspace)
            files_after=workspace_files(workspace)
            if set(files_after)!=set(files_before):raise BackendUnavailable("provider wrote outside helper.py")
            allowed=set() if readonly else {"helper.py"}
            if any(files_after[p]!=files_before[p] for p in files_before if p not in allowed):
                raise BackendUnavailable("provider modified protected fixture source")
            if snapshot(root)!=project_before:raise BackendUnavailable("provider changed assessed project source")
            if readonly and after!=source_before:raise BackendUnavailable("reviewer changed assessed fixture source")
            result={"schema_version":"1","backend_kind":"codex","provider":"codex-cli-chatgpt",
                "role":role,"session_id":thread,"usage":usage,"report":report,"checks":checks,
                "workspace":str(workspace.relative_to(root)),"fixture_before":source_before,"fixture_after":after,
                "snapshot":project_before,"started_at":started,"finished_at":time.time(),"exit_code":process.returncode,
                "invocation_id":context["invocation_id"],"request_hash":context["request_hash"],
                "artifacts":{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in [schema,final,out/"request.txt",out/"events.jsonl",out/"stderr.txt"]}}
            # Durable before supervisor ingestion: recovery can reconcile this result.
            atomic_json(result_path,result)
            return result
        finally:
            with self._lock:self._process=None

    def cancel(self):
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                os.killpg(self._process.pid,signal.SIGKILL)
