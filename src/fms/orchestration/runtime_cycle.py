"""Bounded genuine isolated CLI sessions and a killed-runner recovery experiment.

This is an explicitly fault-injected fixture proof, not project acceptance.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import signal
import time
from fms.orchestration.codex_backend import CodexBackend,semantic_command,workspace_files,ProviderReport
from fms.orchestration.snapshot import snapshot
from fms.orchestration.provider_io import private_directory
from fms.orchestration.state import atomic_json

SPEC='''Implement helper.py with completion(status, actions). A feasible or optimal
schedule ends at the largest end of FINAL_UNLOAD actions, never their start or
processing completion. UNKNOWN, INFEASIBLE, MODEL_INVALID have no incumbent and
must return None. FEASIBLE/OPTIMAL with no FINAL_UNLOAD raises ValueError.
Statuses outside this declared set raise ValueError. Other action kinds do not
contribute. Inputs are valid action dictionaries with integer start/end.
'''
CHECK='''from helper import completion
assert completion("FEASIBLE", [{"type":"PROCESS","start":0,"end":30},{"type":"FINAL_UNLOAD","start":35,"end":38}]) == 38
assert completion("OPTIMAL", [{"type":"FINAL_UNLOAD","start":10,"end":18},{"type":"FINAL_UNLOAD","start":20,"end":23}]) == 23
for status in ("UNKNOWN","INFEASIBLE","MODEL_INVALID"):
    assert completion(status, []) is None
for status, actions in [("FEASIBLE",[]),("invalid",[]),(None,[]),([],[]),({},[]),(0,[]),(False,[])]:
    try: completion(status,actions)
    except ValueError: pass
    else: raise AssertionError("must reject missing final unload/invalid status")
print("All completion semantic checks passed")
'''
FAULT='''def completion(status, actions):
    if status in ("UNKNOWN","INFEASIBLE","MODEL_INVALID"): return None
    if status not in ("FEASIBLE","OPTIMAL"): raise ValueError("unknown status")
    final = [a for a in actions if a["type"] == "FINAL_UNLOAD"]
    if not final: raise ValueError("no final unload")
    return max(a["start"] for a in final)  # EXPLICIT FAULT INJECTION: wrong completion endpoint
'''


def _hash(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy(source,destination):
    if destination.exists():raise ValueError("fixture copy already exists; reconcile stage")
    shutil.copytree(source,destination,ignore=shutil.ignore_patterns("__pycache__"))


MAX_CALLS=8


def python_check_command(command):
    """Actual standalone Python program, including reviewer stdin/-c probes.

    Fixed regression checks still use the stricter semantic_command predicate.
    Shell wrappers are peeled; echo/prose containing Python is not execution.
    """
    if not isinstance(command,str):return False
    for _ in range(3):
        try:parts=shlex.split(command)
        except ValueError:parts=[]
        if len(parts)==3 and Path(parts[0]).name in {"bash","sh","zsh"} and parts[1] in {"-c","-lc"}:
            command=parts[2];continue
        break
    try:header=shlex.split(command.splitlines()[0])
    except (ValueError,IndexError):return False
    if not header or Path(header[0]).name not in {"python","python3"}:return False
    tail=header[1:]
    while tail and tail[0] in {"-B","-I","-u"}:tail=tail[1:]
    return bool(tail) and tail[0] in {"check.py","-c","-"}


def stage_role(stage):
    return "executor" if stage%2==0 else "math_verifier" if stage==1 else "simulation_verifier"


def transition(result,stage):
    """Validate the actual observed outcome without demanding a canned pass."""
    ProviderReport.model_validate(result["report"])
    if result.get("backend_kind")!="codex" or result.get("role")!=stage_role(stage):
        raise ValueError("runtime provider role/backend differs from assigned stage")
    report=result["report"];verdict=report["verdict"]
    semantic=[c for c in result["checks"] if semantic_command(c.get("command"))]
    python_checks=[c for c in result["checks"] if python_check_command(c.get("command"))]
    if verdict=="blocked":return "blocked"
    if stage%2==0:
        if verdict!="executed" or report["findings"] or not semantic or semantic[-1]["exit_code"]!=0:
            raise ValueError("executor did not complete an actual successful fixed regression")
        return "review"
    if verdict=="changes":
        if not report["findings"] or not any(c["exit_code"]!=0 for c in python_checks):
            raise ValueError("review finding lacks an actual failed Python check")
        return "correct"
    if verdict=="pass" and stage>=3:
        if report["findings"] or not semantic or any(c["exit_code"]!=0 for c in semantic+python_checks):
            raise ValueError("review pass contradicts findings or executed Python checks")
        return "verified"
    raise ValueError("invalid runtime review transition")


def run_cycle(supervisor,task_id,out,*,resume=False,interrupt_after_review=False,timeout=300,
              backend_factory=CodexBackend):
    out=Path(out).resolve();root=supervisor.root
    if not out.is_relative_to(root/"artifacts"):raise ValueError("cycle artifacts must be isolated")
    path=out/"cycle.json"
    if path.exists():
        if not resume:raise ValueError("cycle exists; use resume")
        cycle=json.loads(path.read_text())
        if cycle["snapshot"]!=snapshot(root):raise ValueError("cycle source changed")
        if cycle["task_id"]!=task_id:raise ValueError("cycle task differs")
        if cycle.get("max_calls")!=MAX_CALLS:raise ValueError("cycle finite call bound differs")
    else:
        if resume:raise ValueError("no cycle to resume")
        supervisor.prepare_runtime_task(task_id)
        private_directory(out)
        cycle={"schema_version":"1","task_id":task_id,"snapshot":snapshot(root),"stage":0,"max_calls":MAX_CALLS,
               "invocation_keys":[],"results":[],"scope":"explicit fault-injected isolated fixture; no project approval",
               "created_at":time.time(),"initial_runner_pid":os.getpid(),"status":"RUNNING"}
        workspace=out/"execution";workspace.mkdir()
        (workspace/"SPEC.txt").write_text(SPEC);(workspace/"check.py").write_text(CHECK)
        (workspace/"helper.py").write_text('raise NotImplementedError("executor must implement actual helper")\n')
        atomic_json(path,cycle)
    if cycle.get("interruption") and not cycle.get("recovery"):
        prior=cycle["interruption"]
        if os.getpid()==prior["pid"] or supervisor._process_identity(prior["pid"])==prior["process_start"]:
            raise ValueError("previous runner still alive; cannot establish recovery")
        state=supervisor._read()
        if any(state["invocations"][key]["status"]!="finished" for key in cycle["invocation_keys"]):
            raise ValueError("review invocation not durable before recovery")
        cycle["recovery"]={"resumed_at":time.time(),"runner_pid":os.getpid(),
                           "prior_runner_absent":True,"reconciled_invocations":list(cycle["invocation_keys"]),
                           "provider_calls_before":state["resources"].get("provider_agent_calls",0)}
        atomic_json(path,cycle)
    while True:
        # Re-evaluate the last durable observation, including after process death.
        # Persisting a real changes report never loses it merely because it was
        # unexpected; another fresh correction/review pair is then required.
        if cycle["results"]:
            outcome=transition(cycle["results"][-1],cycle["stage"]-1)
            if outcome=="verified":
                if not cycle.get("recovery"):raise ValueError("real interruption/recovery remains unproved")
                cycle["status"]="REAL_CYCLE_VERIFIED";cycle["finished_at"]=time.time()
                atomic_json(path,cycle)
                validate_cycle(supervisor,supervisor._read(),cycle,snapshot(root))
                return cycle
            if outcome=="blocked":
                cycle["status"]="BLOCKED_PROVIDER";atomic_json(path,cycle);return cycle
        if cycle["stage"]>=MAX_CALLS:
            cycle["status"]="ATTEMPTS_EXHAUSTED";atomic_json(path,cycle);return cycle
        stage=cycle["stage"]
        folder="execution" if stage==0 else "review_fault" if stage==1 else f"correction_{stage//2}" if stage%2==0 else f"review_corrected_{stage//2}"
        workspace=out/folder
        if stage==1 and not workspace.exists():
            _copy(out/"execution",workspace)
            before=snapshot(workspace);(workspace/"helper.py").write_text(FAULT)
            cycle["fault_injection"]={"declared":True,"source_before":before,"source_after":snapshot(workspace),
                "path":str((workspace/"helper.py").relative_to(root)),"sha256":_hash(workspace/"helper.py"),
                "reason":"deliberately replace final-unload end by start for real reviewer detection"}
            atomic_json(path,cycle)
        elif stage>=2 and not workspace.exists():_copy(root/cycle["results"][-1]["workspace"],workspace)
        findings=[{"session_id":r["session_id"],"stage":i,"findings":r["report"]["findings"]}
                  for i,r in enumerate(cycle["results"]) if r["report"]["verdict"]=="changes"]
        instruction=("Read SPEC.txt and check.py. Implement helper.py correctly, run python3 -B check.py as a standalone command, and report executed only after actual success (otherwise blocked)."
            if stage==0 else "Read SPEC.txt and independently inspect helper.py. Run python3 -B check.py as a standalone command and any useful direct adversarial Python commands separately. For expected rejections, catch and assert the specified exception so correct behavior exits zero; unexpected behavior must exit nonzero. Report genuine reproducible findings with requirement_id ACCEPT-104; pass only if correct, changes for a reproduced defect, blocked for an external impediment. Do not alter files."
            if stage%2 else "Correct helper.py according to SPEC.txt and ALL these genuine prior findings. Run python3 -B check.py as a standalone command. Return verdict executed only after actual success (otherwise blocked). Prior findings: "+json.dumps(findings))
        if stage % 2 == 0:
            instruction += (" Previous real reviews of this fixture found three regression cases. "
                            "An invalid status must raise ValueError even if its equality is unreliable. "
                            "For string status/action-kind and integer tick subclasses, use the underlying "
                            "built-in scalar values so overridden comparisons cannot change completion time. "
                            "Keep the original SPEC semantics and independently check all relevant cases.")
        key=hashlib.sha256((str(out)+":"+str(stage)).encode()).hexdigest()[:32]
        context={"workspace":str(workspace),"prompt":instruction,"timeout":timeout,"invocation_key":key}
        result=supervisor.invoke(backend_factory(),stage_role(stage),task_id,context)
        # Durable observation first, even if protocol validation will then reject it.
        cycle["results"].append(result);cycle["invocation_keys"].append(key);cycle["stage"]+=1
        atomic_json(path,cycle)
        if len({r["session_id"] for r in cycle["results"]})!=len(cycle["results"]):raise ValueError("provider reused session")
        if set(workspace_files(workspace))!={"SPEC.txt","check.py","helper.py"}:raise ValueError("provider wrote extra files")
        for file,content in [("SPEC.txt",SPEC),("check.py",CHECK)]:
            if (workspace/file).read_text()!=content:raise ValueError("provider modified fixed specification/check")
        outcome=transition(result,stage)
        if stage==1 and outcome=="correct" and interrupt_after_review and not cycle.get("interruption"):
            cycle["interruption"]={"pid":os.getpid(),"process_start":supervisor._process_identity(os.getpid()),
                "signal":"SIGKILL","stage":cycle["stage"],"at":time.time(),"provider_calls":supervisor._read()["resources"].get("provider_agent_calls",0)}
            atomic_json(path,cycle)
            os.kill(os.getpid(),signal.SIGKILL)


def validate_cycle(supervisor,state,cycle,current):
    results=cycle.get("results",[]);keys=cycle.get("invocation_keys",[]);count=len(results)
    if cycle.get("snapshot")!=current or cycle.get("status")!="REAL_CYCLE_VERIFIED" or cycle.get("stage")!=count or cycle.get("max_calls")!=MAX_CALLS:
        raise ValueError("real runtime cycle missing/stale/incomplete")
    if count<4 or count>MAX_CALLS or count%2 or len(keys)!=count or len(set(keys))!=count or len({r["session_id"] for r in results})!=count:
        raise ValueError("bounded independent actual execution/review pairs required")
    fault=cycle.get("fault_injection",{})
    if not fault.get("declared"):raise ValueError("fault injection not disclosed")
    recovery=cycle.get("recovery",{});interruption=cycle.get("interruption",{})
    if interruption.get("signal")!="SIGKILL" or interruption.get("stage")!=2 or recovery.get("reconciled_invocations")!=keys[:2] or recovery.get("runner_pid")==interruption.get("pid") or recovery.get("prior_runner_absent") is not True:
        raise ValueError("durable killed-runner recovery absent")
    if recovery.get("provider_calls_before")!=interruption.get("provider_calls"):raise ValueError("provider invocation duplicated during recovery")
    for index,(key,result) in enumerate(zip(keys,results)):
        invocation=state.get("invocations",{}).get(key,{})
        if invocation.get("kind")!="codex" or invocation.get("status")!="finished" or invocation.get("task_id")!=cycle["task_id"] or invocation.get("role")!=stage_role(index):raise ValueError("runtime invocation not supervisor-owned or wrong role")
        supervisor._verify_manifest([invocation["result_path"]],{invocation["result_path"]:invocation["result_sha256"]})
        if json.loads(supervisor._artifact(invocation["result_path"]).read_text())!=result:raise ValueError("runtime result differs from durable invocation")
        if result.get("provider")!="codex-cli-chatgpt" or result.get("snapshot")!=current or result.get("exit_code")!=0:raise ValueError("runtime provenance invalid")
        supervisor._verify_manifest(list(result["artifacts"]),result["artifacts"])
        event_path=next(p for p in result["artifacts"] if p.endswith("/events.jsonl"))
        session,usage,checks=CodexBackend.parse_events(supervisor._artifact(event_path).read_text())
        if session!=result["session_id"] or usage!=result["usage"] or checks!=result["checks"]:raise ValueError("runtime event provenance differs")
        workspace=supervisor.root/result["workspace"]
        if snapshot(workspace)!=result["fixture_after"]:raise ValueError("runtime fixture changed after evidence")
        if set(workspace_files(workspace))!={"SPEC.txt","check.py","helper.py"} or (workspace/"SPEC.txt").read_text()!=SPEC or (workspace/"check.py").read_text()!=CHECK:raise ValueError("runtime fixed source differs")
        if index%2 and result["fixture_before"]!=result["fixture_after"]:raise ValueError("reviewer altered source")
        outcome=transition(result,index)
        expected="review" if index%2==0 else "verified" if index==count-1 else "correct"
        if outcome!=expected:raise ValueError("runtime transition order invalid or unresolved finding")
        if index>=2 and result["fixture_before"]!=results[index-1]["fixture_after"]:raise ValueError("runtime correction/review snapshots disconnected")
    if results[1]["fixture_before"]!=fault["source_after"] or fault["source_before"]!=results[0]["fixture_after"]:
        raise ValueError("runtime injected-fault snapshot disconnected")


if __name__=="__main__":
    import argparse
    from fms.orchestration.supervisor import Supervisor
    parser=argparse.ArgumentParser();parser.add_argument("--root",type=Path,default=Path.cwd());parser.add_argument("--task",required=True);parser.add_argument("--out",type=Path,required=True);parser.add_argument("--resume",action="store_true");parser.add_argument("--interrupt-after-review",action="store_true");parser.add_argument("--timeout",type=float,default=300)
    args=parser.parse_args();result=run_cycle(Supervisor(args.root),args.task,args.out,resume=args.resume,interrupt_after_review=args.interrupt_after_review,timeout=args.timeout)
    print(json.dumps({"status":result["status"],"calls":len(result["results"])}))
    raise SystemExit(0 if result["status"]=="REAL_CYCLE_VERIFIED" else 4)
