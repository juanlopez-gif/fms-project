"""Controls for state recovery, cost conservation and local invocation preparation."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

import pytest

from fms.orchestration import lease_index
from fms.orchestration import solver_budget as ledger
from fms.orchestration.backend import BackendUnavailable, CommandBackend, ReplayBackend
from fms.orchestration.codex_backend import CodexBackend
from fms.orchestration.provider_io import shareable_receipt
from fms.orchestration.runtime_cycle import run_cycle
from fms.orchestration.schemas import Budget, Decision, TaskSpec
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, last_complete_event
from fms.orchestration.supervisor import GateError, Supervisor


def submit(s, *, decided=True):
    s.submit_task(TaskSpec(task_id="t", phase_id="P0", requirement_ids=["R"], dependencies=[],
                           scope="local proof", acceptance_checks=["check"], snapshot_base=snapshot(s.root),
                           planner_session_id="p", idempotency_key="t"))
    if decided:
        s.decide(Decision(task_id="t", decision_id="d", decider_session_id="d", alternatives=["a"],
                          selected_alternative="a", rationale="fixture", assumptions=[]))


def test_runtime_preparation_fails_then_valid_task_in_same_root(tmp_path):
    s = Supervisor(tmp_path)
    s.initialize()
    out = tmp_path/"artifacts/cycle"
    with pytest.raises(GateError, match="unknown invocation task"):
        run_cycle(s, "t", out)
    assert not out.exists()
    assert s.status()["resources"]["agent_calls"] == 0
    last = last_complete_event(s.state_dir/"events.jsonl")
    assert last["kind"] == "agent_preparation_failed" and not last["detail"]["charged"]
    submit(s)
    fixture = tmp_path/"artifacts/work"
    fixture.mkdir(parents=True)
    context = dict(invocation_key="valid", workspace=str(fixture), prompt="synthetic")
    with pytest.raises(ValueError, match="fixture files"):
        s.invoke(CodexBackend(sys.executable), "executor", "t", context)
    with pytest.raises(BackendUnavailable, match="unavailable"):
        s.invoke(CommandBackend([str(tmp_path/"absent")]), "executor", "t", context)
    assert s.status()["resources"]["agent_calls"] == 0
    assert s.invoke(ReplayBackend([{"ok": True}]), "executor", "t", context)["ok"]
    assert s.status()["resources"]["agent_calls"] == 1


def test_budget_and_undecided_task_fail_before_charge(tmp_path):
    s = Supervisor(tmp_path, Budget(max_agent_calls=0))
    s.initialize()
    submit(s, decided=False)
    with pytest.raises(GateError, match="decision"):
        s.prepare_runtime_task("t")
    with pytest.raises(GateError, match="budget"):
        s.invoke(ReplayBackend([]), "executor", "t", {})
    assert s.status()["resources"]["agent_calls"] == 0


def test_orphan_invocations_preserve_charge_and_identity(tmp_path):
    s = Supervisor(tmp_path)
    s.initialize()
    submit(s)

    class Interrupted:
        kind = "test"
        def run(self, *args):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        s.invoke(Interrupted(), "executor", "t", {"invocation_key":"old"})
    with pytest.raises(GateError, match="still running"):
        s.reconcile_invocation("old", "owner alive")
    state = s._read()
    old = state["invocations"]["old"]
    del old["owner_pid"], old["owner_start"]  # v1 interrupted owner
    s._save(state, "legacy_copy", {})
    raw = tmp_path/old["result_path"]
    atomic_json(raw, {"invocation_id":"another", "request_hash":old["request_hash"]})
    with pytest.raises(GateError, match="identity"):
        s.reconcile_invocation("old", "inspected")
    raw.unlink()
    assert s.reconcile_invocation("old", "reviewed fixture effects")["status"] == "abandoned"
    assert s.reconcile_invocation("old", "repeat")["status"] == "abandoned"
    with pytest.raises(GateError, match="no automatic retry"):
        s.invoke(Interrupted(), "executor", "t", {"invocation_key":"old"})
    assert s.status()["resources"]["agent_calls"] == 1
    s.invoke(ReplayBackend([{}]), "executor", "t", {"invocation_key":"new"})
    assert s.status()["resources"]["agent_calls"] == 2


def test_journal_recovers_once_after_append_before_replace(tmp_path, monkeypatch):
    from fms.orchestration import supervisor as module
    s = Supervisor(tmp_path)
    original = s.initialize()
    path = s.state_dir/"project_state.json"
    write = module.atomic_json
    def interrupt(destination, value):
        if destination == path:
            raise OSError("interrupted between append and replace")
        write(destination, value)
    with monkeypatch.context() as patch:
        patch.setattr(module, "atomic_json", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            submit(s, decided=False)
    assert json.loads(path.read_bytes()) == original
    recovered = Supervisor(tmp_path).initialize()
    assert recovered["tasks"]["t"]["attempts"] == 0
    assert recovered == json.loads(path.read_bytes())
    path.write_bytes(b"{\xff")
    assert s.initialize() == recovered
    first = s.resume()
    assert s.resume() == first
    assert s.resume() == first
    assert s.status()["resources"]["agent_calls"] == 0


def test_torn_tail_new_anchor_and_legacy_restore(tmp_path):
    s = Supervisor(tmp_path)
    initial = s.initialize()
    journal = s.state_dir/"events.jsonl"
    # Legacy full record without a trailing newline.
    journal.write_text(json.dumps({"sequence":1,"checkpoint":initial,"kind":"old"}))
    submit(s, decided=False)
    lines = journal.read_bytes().splitlines(keepends=True)
    assert len(lines) == 2
    journal.write_bytes(lines[0] + lines[1][:22])
    before = s._read()
    s.resume()
    current = s._read()
    assert current["event_seq"] == before["event_seq"] + 1
    assert last_complete_event(journal)["checkpoint"] == current
    (s.state_dir/"project_state.json").unlink()
    assert s.initialize() == current


def test_index_preserves_open_leases_metadata_history_denials_and_restores(tmp_path):
    path = tmp_path/"ledger.json"
    state = {"budget": {"max_solver_seconds":100}, "commands":{}}
    path = ledger.initialize_ledger(tmp_path, state)
    first = ledger.reserve([path], 25)
    ledger.settle(first, 7)
    opened = ledger.reserve([path], 73)
    source = ledger._read(path)
    source["custom_history"] = [{"source":"archived"}]
    atomic_json(path, source)
    old_bytes = path.read_bytes()
    old_summary = ledger.summary(path)
    header = ledger.migrate_ledger(path)
    assert ledger.migrate_ledger(path) == header
    assert ledger.summary(path) == old_summary and ledger._read(path) == source
    assert header["legacy_sha256"] == hashlib.sha256(old_bytes).hexdigest()
    assert (path.parent/header["legacy_archive"]).read_bytes() == old_bytes
    restored = tmp_path/"restore"/path.name
    restored.parent.mkdir()
    for name in [path.name, header["database"], header["legacy_archive"]]:
        shutil.copy2(path.parent/name, restored.parent/name)
    assert ledger._read(restored) == source
    partial = ledger.reserve([restored], 120)
    assert partial.seconds == 20 and ledger.reserve([restored], 2) is None
    ledger.settle(ledger.Lease([str(restored)], opened.lease_id, opened.seconds), 3)
    ledger.settle(partial, 5)
    assert ledger.summary(restored)["charged_seconds"] == 15
    assert ledger.summary(restored)["denied_calls"] == 1
    assert ledger.summary(path) == old_summary
    (restored.parent/header["database"]).unlink()
    with pytest.raises(Exception, match="unable to open database"):
        ledger.reserve([restored], 1)
    assert not (restored.parent/header["database"]).exists()


def test_partial_settlement_is_retryable_without_double_charge(tmp_path, monkeypatch):
    state = {"budget":{"max_solver_seconds":10}, "commands":{}}
    paths = [ledger.initialize_ledger(tmp_path/name, state) for name in ["one", "two"]]
    for path in paths:
        ledger.migrate_ledger(path)
    lease = ledger.reserve(paths, 3.3)
    settle = lease_index.settle
    def simulate_cut(path, *args):
        if Path(path) == paths[1]:
            raise OSError("simulated interrupted receipt")
        settle(path, *args)
    with monkeypatch.context() as patch:
        patch.setattr(lease_index, "settle", simulate_cut)
        with pytest.raises(OSError):
            ledger.settle(lease, 0.2)
    assert [ledger.summary(p)["reserved_seconds"] for p in paths] == [0,3.3]
    with pytest.raises(ValueError, match="another measurement"):
        ledger.settle(lease, 0.3)
    ledger.settle(lease, 0.2)
    assert [ledger.summary(p)["charged_seconds"] for p in paths] == [0.2,0.2]
    with pytest.raises(ValueError, match="already settled"):
        ledger.settle(lease, 0.2)


def test_private_and_shareable_provider_receipts(tmp_path, monkeypatch):
    # All test values are inert. Neither transport calls a provider.
    marker = "fictional-private-value-31"
    for key in ["CUSTOM_SECRET","OPENAI_API_KEY","AWS_SECRET_ACCESS_KEY","GITHUB_TOKEN"]:
        monkeypatch.setenv(key, marker)
    monkeypatch.setenv("HOME", str(tmp_path/"fictional-home"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path/"fictional-session"))
    s = Supervisor(tmp_path)
    s.initialize()
    submit(s)
    dump = "import os,json;print(json.dumps(dict(names=sorted(os.environ))))"
    result = s.invoke(CommandBackend([sys.executable, "-c", dump]), "executor", "t",
                      {"invocation_key":"command"})
    assert {"HOME","CODEX_HOME","CUSTOM_SECRET","OPENAI_API_KEY","AWS_SECRET_ACCESS_KEY","GITHUB_TOKEN"}.isdisjoint(result["names"])
    assert "PATH" in result["names"]
    work = tmp_path/"artifacts/fixture"
    work.mkdir(parents=True)
    for name in ("SPEC.txt", "check.py", "helper.py"):
        (work/name).write_text("test")
    fake = tmp_path/"artifacts/fake"
    fake.write_text("#!"+sys.executable+"\n"+'''import json, os, pathlib, sys
assert "CODEX_HOME" in os.environ and "HOME" in os.environ
assert not {"OPENAI_API_KEY","CUSTOM_SECRET","AWS_SECRET_ACCESS_KEY","GITHUB_TOKEN"}.intersection(os.environ)
prompt = sys.stdin.read()
print("fictional-private-value-31", file=sys.stderr)
if "fail-case" in prompt:
    sys.exit(7)
final = pathlib.Path(sys.argv[sys.argv.index("--output-last-message")+1])
final.write_text(json.dumps({"verdict":"executed","summary":"fictional-private-value-31","findings":[],"changed_files":[]}))
for event in [{"type":"thread.started","thread_id":"fake"},
              {"type":"item.completed","item":{"type":"command_execution","id":"a","command":"python3 -B check.py","exit_code":0,"aggregated_output":"fictional-private-value-31"}},
              {"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}]:
    print(json.dumps(event))
''')
    fake.chmod(0o700)
    launched = []
    for key in ("ok", "fail-case"):
        context = {"invocation_key":key,"workspace":str(work),"prompt":marker+" "+key}
        if key == "ok":
            result = s.invoke(CodexBackend(str(fake), on_launch=lambda key,role:launched.append((key,role))), "executor", "t", context)
        else:
            with pytest.raises(BackendUnavailable, match="exited 7"):
                s.invoke(CodexBackend(str(fake), on_launch=lambda key,role:launched.append((key,role))), "executor", "t", context)
        out = tmp_path/"artifacts/runtime/invocations"/key
        assert out.stat().st_mode & 0o777 == 0o700
        assert all(item.stat().st_mode & 0o077 == 0 for item in out.rglob("*"))
        assert marker in (out/"request.txt").read_text() and marker in (out/"stderr.txt").read_text()
        public = json.loads((out/"shareable_receipt.json").read_text())
        status, name = ("finished","result.json") if key == "ok" else ("failed","failure.json")
        assert public == shareable_receipt(json.loads((out/name).read_text()), status=status)
        assert set(public) == {"schema_version","status","result_digest","check_count","passed_checks"}
        assert marker not in json.dumps(public) and str(tmp_path) not in json.dumps(public)
        assert public["passed_checks"] == (key == "ok")
        item = s._read()["invocations"][key]
        assert item["shareable_sha256"] == hashlib.sha256((out/"shareable_receipt.json").read_bytes()).hexdigest()
        assert public["result_digest"] == item["result_sha256" if key == "ok" else "failure_sha256"]
    assert launched == [("ok","executor"),("fail-case","executor")]
    assert marker not in (s.state_dir/"project_state.json").read_text()
    assert marker not in (s.state_dir/"events.jsonl").read_text()


def test_global_status_tracks_accepted_missing_expired_and_changed(tmp_path, monkeypatch):
    """Drive all eleven gates. Isolate only the industrial engineering corpus."""
    from fms.orchestration import acceptance
    from fms.orchestration.schemas import ExecutionReport, ReviewReport
    s = Supervisor(tmp_path, Budget(max_agent_calls=100))
    s.initialize()
    current = snapshot(tmp_path)
    for index in range(11):
        ident = f"task{index}"
        s.submit_task(TaskSpec(task_id=ident, phase_id=f"P{index}", requirement_ids=["R"], dependencies=[],
                               scope="synthetic control", acceptance_checks=["local"], snapshot_base=current,
                               planner_session_id=f"p{index}", idempotency_key=ident))
        s.decide(Decision(task_id=ident, decision_id=ident, decider_session_id=f"d{index}", alternatives=["a"],
                          selected_alternative="a", rationale="local fixture", assumptions=[]))
        s.begin(ident)
        executor = f"e{index}"
        receipt = s.run_check([sys.executable, "-c", "print('local control')"], executor)
        s.record_execution(ExecutionReport(task_id=ident, executor_session_id=executor, snapshot=current,
                                          changed_files=[], commands=[receipt["id"]], exit_codes=[0],
                                          artifacts=[receipt["artifact"]], unresolved_items=[]))
        for number in [1, 2]:
            for role in ["math_verifier","simulation_verifier"]:
                owner = f"{ident}-{role}-{number}"
                check = s.run_check([sys.executable, "-c", "print('local review')"], owner)
                s.submit_review(ReviewReport(task_id=ident, reviewer_session_id=owner, role=role,
                                             snapshot=current, verdict="pass", checks_executed=[check["id"]],
                                             findings=[], evidence_paths=[check["artifact"]], backend_kind="host"), number)
        if index < 10:
            s.accept(ident)
    # This synthetic control checks the supervisor and production verdict gates.
    # The full engineering corpus has its own verification and is not claimed here.
    proof = tmp_path/"artifacts/unit-engineering.json"
    proof.write_text(json.dumps({"synthetic":True}))
    monkeypatch.setattr(acceptance, "evaluate_engineering", lambda s,state,manifest,current:
                        [] if manifest == {"synthetic":True} else ["invalid test corpus"])
    s.register_final_evidence(proof)
    audit = s.run_check([sys.executable, "-c", "print('local audit')"], "C")
    s.submit_final_audit(ReviewReport(task_id="task10", reviewer_session_id="C", role="final_auditor",
                                     snapshot=current, verdict="pass", checks_executed=[audit["id"]],
                                     findings=[], evidence_paths=[audit["artifact"]], backend_kind="host"))
    s.accept("task10")
    valid = s.status()
    assert valid["status"] == "completed" and s.acceptance()["completed"]
    historical = valid["last_accepted"]
    assert historical["snapshot"] == current and historical["recorded_at"] > 0 and historical["completed"]
    content = proof.read_bytes()
    proof.unlink()
    missing = s.status()
    assert missing["status"] == "running" and not s.acceptance()["completed"]
    assert "final evidence" in " ".join(missing["current_acceptance"]["unmet"])
    proof.write_bytes(content)
    assert s.status()["status"] == "completed"
    with monkeypatch.context() as patch:
        patch.setattr(acceptance.time, "time", lambda:valid["started_at"] + valid["budget"]["max_wall_time"])
        assert "wall budget exceeded" in s.acceptance()["unmet"]
        assert s.status()["status"] == "running"
    (tmp_path/"changed.py").write_text("x = 1")
    changed = s.status()
    assert set(changed["phases"].values()) == {"changes_requested"}
    assert changed["status"] == "running" and changed["last_accepted"] == historical
    verdict = s.acceptance()
    assert not verdict["completed"] and verdict["checked_at"] > 0
    assert verdict["snapshot"] != historical["snapshot"] and verdict["last_accepted"] == historical


def test_periodic_anchor_can_restore_without_earlier_segment(tmp_path):
    s = Supervisor(tmp_path)
    state = s.initialize()
    for i in range(35):
        state["next_action"] = str(i)
        s._save(state, "local", {})
    journal = s.state_dir/"events.jsonl"
    rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
    assert [row["sequence"] for row in rows if "checkpoint" in row] == [1,32]
    # Disposable restoration copy, with the checkpoint and first segment absent.
    restored = Supervisor(tmp_path/"restored")
    restored.state_dir.mkdir(parents=True)
    shutil.copy2(s.state_dir/"solver_budget.json", restored.state_dir/"solver_budget.json")
    (restored.state_dir/"events.jsonl").write_text("".join(json.dumps(row)+"\n" for row in rows if row["sequence"]>=32))
    assert restored.initialize() == state


def test_index_transaction_rolls_back_lease_and_balance_together(tmp_path):
    import sqlite3
    path = ledger.initialize_ledger(tmp_path, {"budget":{"max_solver_seconds":1},"commands":{}})
    header = ledger.migrate_ledger(path)
    with sqlite3.connect(path.parent/header["database"]) as db:
        db.execute("CREATE TRIGGER interrupted BEFORE UPDATE ON balance BEGIN SELECT RAISE(ABORT,'fault'); END")
    with pytest.raises(sqlite3.IntegrityError, match="fault"):
        ledger.reserve([path], 0.5)
    assert ledger._read(path)["leases"] == {}
    assert ledger.summary(path)["charged_seconds"] == 0


def test_settling_dominant_lease_preserves_remaining_small_reservation(tmp_path):
    path = ledger.initialize_ledger(tmp_path, {"budget":{"max_solver_seconds":1e18}})
    ledger.migrate_ledger(path)
    dominant = ledger.reserve([path], 1e16)
    ledger.reserve([path], 1)
    ledger.settle(dominant, 0)
    assert ledger.summary(path)["reserved_seconds"] == 1
    assert ledger.summary(path) == ledger._summary(ledger._read(path))


def test_historical_date_uses_recorded_acceptance_transition(tmp_path):
    from datetime import datetime
    from fms.orchestration.state import append_event
    s = Supervisor(tmp_path)
    initial = s.initialize()
    state = dict(initial,status="completed",final_evidence={"snapshot":"a"*64},
                 final_audit={"registered_at":200.0,"event_seq":2,"report":{"snapshot":"a"*64}})
    legacy = {"sequence":3,"checkpoint":dict(state,event_seq=3),"kind":"global_acceptance",
              "detail":{"completed":True,"snapshot":"a"*64},"timestamp":"2026-01-01T01:02:03+00:00"}
    append_event(s.state_dir/"events.jsonl",legacy)
    result = s.status()["last_accepted"]
    assert result["date_source"] == "journal_global_acceptance"
    assert result["recorded_at"] == datetime.fromisoformat(legacy["timestamp"]).timestamp()


def test_real_invocation_enforces_dependencies_phase_and_role_before_charge(tmp_path):
    from fms.orchestration.schemas import ExecutionReport
    s=Supervisor(tmp_path);s.initialize();submit(s)
    b=CommandBackend([sys.executable,"-c","print('{}')"])
    for task,deps,phase in [("dependent",["t"],"P0"),("later",[],"P1")]:
        s.submit_task(TaskSpec(task_id=task,phase_id=phase,requirement_ids=["r"],dependencies=deps,scope="gate",
                               acceptance_checks=["local"],snapshot_base=snapshot(tmp_path),planner_session_id="p",idempotency_key=task))
        s.decide(Decision(task_id=task,decision_id=task,decider_session_id="d",alternatives=["a"],
                          selected_alternative="a",rationale="controlled",assumptions=[]))
        with pytest.raises(GateError,match="accepted"):
            s.invoke(b,"executor",task,{"invocation_key":task})
    for role in ("math_verifier","simulation_verifier","final_auditor","other"):
        with pytest.raises(GateError):
            s.invoke(b,role,"t",{})
    assert s.status()["resources"]["agent_calls"]==0
    s.begin("t")
    actual=s.invoke(b,"executor","t",{"invocation_key":"once"})
    receipt=s.run_check([sys.executable,"-c","print(1)"],"exec")
    s.record_execution(ExecutionReport(task_id="t",executor_session_id="exec",snapshot=snapshot(tmp_path),
                                      changed_files=[],commands=[receipt["id"]],exit_codes=[0],artifacts=[receipt["artifact"]],unresolved_items=[]))
    with pytest.raises(GateError,match="not eligible"):
        s.invoke(b,"executor","t",{"invocation_key":"incorrect"})
    assert s.invoke(b,"executor","t",{"invocation_key":"once"})==actual  # same durable result after transition
    s.invoke(b,"math_verifier","t",{"invocation_key":"math"})
    (tmp_path/receipt["artifact"]).write_text("different")
    with pytest.raises(GateError,match="changed"):
        s.invoke(b,"simulation_verifier","t",{})
    assert s.status()["resources"]["provider_agent_calls"]==2


def test_isolated_fixture_reviewer_requires_its_durable_executor(tmp_path):
    s = Supervisor(tmp_path)
    s.initialize();submit(s)
    fake=tmp_path/"artifacts/fake-cli";fake.parent.mkdir(parents=True)
    fake.write_text("#!"+sys.executable+"\n"+'''import json, pathlib, sys
prompt=sys.stdin.read()
report={"verdict":"blocked" if "fresh independent math_verifier" in prompt else "executed",
        "summary":"synthetic fixture transport","findings":[],"changed_files":[]}
pathlib.Path(sys.argv[sys.argv.index("--output-last-message")+1]).write_text(json.dumps(report))
for event in [{"type":"thread.started","thread_id":pathlib.Path.cwd().name},
              {"type":"item.completed","item":{"type":"command_execution","id":"a","command":"python3 -B check.py","exit_code":0}},
              {"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}]:
    print(json.dumps(event))
''')
    fake.chmod(0o700)
    launched=[]
    factory=lambda:CodexBackend(str(fake),on_launch=lambda key,role:launched.append(role))
    with pytest.raises(GateError,match="under review"):
        s.invoke(factory(),"math_verifier","t",{"workspace":str(tmp_path/"artifacts/absent")})
    assert not launched
    target=tmp_path/"artifacts/cycle"
    cycle=run_cycle(s,"t",target,timeout=5,backend_factory=factory)
    assert cycle["status"]=="BLOCKED_PROVIDER" and launched==["executor","math_verifier"]
    assert s.status()["resources"]["provider_agent_calls"]==2


@pytest.mark.parametrize("delta", [0, 100, -1])
def test_untrusted_live_sequence_restores_exact_journal_state(tmp_path, delta):
    from fms.orchestration.state import read_state
    s=Supervisor(tmp_path);s.initialize();submit(s)
    expected=s._read();path=s.state_dir/"project_state.json"
    atomic_json(path,{**expected,"tasks":{},"event_seq":expected["event_seq"]+delta})
    restored=read_state(s.state_dir,repair=True)
    assert restored==json.loads(path.read_bytes())==expected
    assert s.initialize()==expected


def test_corrupt_tail_cannot_apply_partial_changes_or_break_future_appends(tmp_path):
    from fms.orchestration.state import read_state
    s=Supervisor(tmp_path);s.initialize();submit(s,decided=False)
    base=s._read();changed=s._read();changed["next_action"]="must not leak"
    s._save(changed,"local",{})
    journal=s.state_dir/"events.jsonl"
    rows=journal.read_bytes().splitlines(keepends=True);last=json.loads(rows[-1])
    last["changes"].append(["set", ["tasks","missing","status"],"accepted"])
    journal.write_bytes(b"".join(rows[:-1]) + json.dumps(last).encode()+b"\n")
    (s.state_dir/"project_state.json").write_bytes(b"{truncated")
    restored=read_state(s.state_dir,repair=True)
    assert restored==base
    new=s.resume()
    assert new["event_seq"]==base["event_seq"]+1 and new["next_action"]==base["next_action"]
    (s.state_dir/"project_state.json").unlink()
    assert s.initialize()==new


def test_torn_v2_append_preserves_a_genuinely_witnessed_live_charge(tmp_path):
    s=Supervisor(tmp_path);s.initialize();submit(s)
    class Stopped:
        kind="test"
        def run(self,*args):
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        s.invoke(Stopped(),"executor","t",{"invocation_key":"charged"})
    expected=s._read()
    journal=s.state_dir/"events.jsonl"
    rows=journal.read_bytes().splitlines(keepends=True)
    journal.write_bytes(b"".join(rows[:-1])+rows[-1][:12])
    assert s.initialize()==expected
    assert s._read()["resources"]["agent_calls"]==1
    with pytest.raises(GateError,match="no automatic retry"):
        s.invoke(Stopped(),"executor","t",{"invocation_key":"charged"})


def test_restored_segment_rejects_mismatched_base_and_reads_from_last_full_anchor(tmp_path):
    from fms.orchestration.state import read_state
    s=Supervisor(tmp_path);state=s.initialize()
    for i in range(34):
        state["next_action"]=str(i)
        s._save(state,"local",{})
    journal=s.state_dir/"events.jsonl"
    rows=[json.loads(r) for r in journal.read_bytes().splitlines()]
    anchor=next(row for row in rows if row["sequence"]==32)
    remainder=[row for row in rows if row["sequence"]>32]
    remainder[0]["base_sha256"]="0"*64
    # A very old invalid record should never be reached in recovery.
    journal.write_bytes(b"null\n"+json.dumps(anchor).encode()+b"\n"+b"".join(json.dumps(row).encode()+b"\n" for row in remainder))
    (s.state_dir/"project_state.json").write_text("{")
    assert read_state(s.state_dir,repair=True)==anchor["checkpoint"]
    # A byte copy with only the original legacy JSON remains a legal import.
    old=tmp_path/"legacy"/"state";old.mkdir(parents=True)
    atomic_json(old/"project_state.json",state)
    assert read_state(old)==state


def test_remnant_witness_cannot_initialize_new_empty_state(tmp_path,monkeypatch):
    s=Supervisor(tmp_path)
    s.initialize()
    (s.state_dir/"project_state.json").unlink();(s.state_dir/"events.jsonl").unlink()
    with pytest.raises(ValueError,match="no recoverable"):
        s.initialize()
    monkeypatch.delenv(ledger.ENV,raising=False)
    monkeypatch.setenv('FMS_SOLVER_LEDGER_AUTODETECT','1')
    with pytest.raises(ValueError,match="no recoverable"):
        ledger.managed_paths(tmp_path)

@pytest.mark.parametrize('token',['1e999','NaN','-Infinity'])
def test_nonfinite_live_checkpoint_recovers_the_last_durable_state(tmp_path,token):
    s=Supervisor(tmp_path);s.initialize();submit(s)
    expected=s._read();path=s.state_dir/'project_state.json'
    altered=json.loads(path.read_bytes());altered['budget']['max_wall_time']='overrange'
    path.write_text(json.dumps(altered).replace('"overrange"',token))
    assert s.initialize()==expected
    assert s.initialize()==expected


@pytest.mark.parametrize('form',['checkpoint','delta'])
def test_nonfinite_journal_tail_is_ignored_before_next_append(tmp_path,form):
    s=Supervisor(tmp_path);s.initialize();submit(s)
    expected=s._read();journal=s.state_dir/'events.jsonl'
    invalid=dict(journal_version=2,sequence=expected['event_seq']+1,detail={'invalid':'overrange'})
    if form=='delta':invalid['changes']=[]
    else:invalid['checkpoint']=dict(expected,event_seq=expected['event_seq']+1)
    with journal.open('ab') as stream:
        stream.write(json.dumps(invalid).replace('"overrange"','1e999').encode()+b'\n')
    (s.state_dir/'project_state.json').unlink()
    assert s.initialize()==expected
    assert last_complete_event(journal)['sequence']==expected['event_seq']
    assert s.resume()['event_seq']==expected['event_seq']+1
