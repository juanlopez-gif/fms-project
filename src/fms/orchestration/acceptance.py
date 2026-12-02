"""Computed engineering and workflow gates; no declarative completed switch."""
import hashlib
import json
from pathlib import Path
import time
import xml.etree.ElementTree as ET
import yaml
from fms.orchestration.requirement_baseline import BASELINE,ADDITIONAL_BLUEPRINTS

WORKFLOW={"phase_history","final_reviews","final_auditor","budget_ledger","final_acceptance"}
INTEGRATION={"row_evidence_manifest","suite","clean_install","demos","visual_replay","experiments","portability","runtime_cycle","scientific_report"}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())


def canonical_requirements(root):
    for path,digest_value in ADDITIONAL_BLUEPRINTS.items():
        if sha(root/path)!=digest_value:raise ValueError("binding blueprint changed: "+path)
    expected=dict(BASELINE["p0_rows"])
    for prefix,entry in BASELINE["blueprints"].items():
        path=root/entry["path"]
        if sha(path)!=entry["sha256"]:raise ValueError("binding blueprint changed: "+entry["path"])
        for number,line in enumerate(path.read_text().splitlines(),1):
            if not line.strip() or line.startswith("#") or line.startswith("```"):continue
            expected[f"{prefix}-{number:03}"]={"source":f'{entry["path"]}:{number}',"requirement":line.strip()}
    matrix=yaml.safe_load((root/"docs/requirements.yaml").read_text())["requirements"]
    rows={r["id"]:r for r in matrix}
    if len(rows)!=len(matrix) or set(rows)!=set(expected):raise ValueError("canonical requirement IDs differ")
    for ident,row in rows.items():
        if row["source"]!=expected[ident]["source"] or row["requirement"].strip()!=expected[ident]["requirement"].strip():
            raise ValueError("canonical requirement text/source changed: "+ident)
        if row.get("status")!="implemented" or not all(row.get(k) for k in ["implementation","tests","equations","required_evidence"]):
            raise ValueError("mandatory requirement not concretely mapped: "+ident)
        if set(row["required_evidence"])-(WORKFLOW|INTEGRATION):raise ValueError("unknown evidence predicate: "+ident)
    return rows


def junit_passed(path):
    root=ET.parse(path).getroot();result=set()
    tests=list(root.iter("testcase"))
    if not tests:raise ValueError("empty JUnit evidence")
    for case in tests:
        if any(case.find(x) is not None for x in ["failure","error","skipped"]):
            raise ValueError("JUnit contains failed/error/skipped mandatory case")
        filename=case.get("file") or case.get("classname","").replace(".","/")+".py"
        if not filename.startswith("tests/"):raise ValueError("JUnit case lacks repository test identity")
        result.add(filename+"::"+case.attrib["name"])
    return result


def matches(selector,node):
    return node==selector or node.startswith(selector+"[") or ("::" not in selector and node.startswith(selector+"::"))


def command_argv(argv):
    if isinstance(argv,list) and len(argv)>3 and Path(argv[0]).name=="env" and argv[1:3]==["-u","PYTHONPATH"]:
        return argv[3:]
    return argv


def module_command(argv,module):
    """Only Python -m, optionally under the explicit ROS PYTHONPATH removal."""
    argv=command_argv(argv)
    return (isinstance(argv,list) and len(argv)>=3 and Path(argv[0]).name.startswith("python")
            and argv[1:3]==["-m",module])


def cli_subcommand(argv):
    tail=command_argv(argv)[3:]
    if len(tail)>=2 and tail[0]=="--root":tail=tail[2:]
    return tail[0] if tail else None


def _validate_install(s,state,clean,current):
    environment=(s.root/clean["environment_path"]).resolve()
    if not environment.is_relative_to(s.root) or not environment.name.startswith(".venv"):raise ValueError("clean environment outside project")
    receipts=[_receipt(s,state,ident,current) for ident in clean["receipt_ids"]]
    creation=[r for r in receipts if module_command(r["argv"],"venv") and Path(r["argv"][-1]).resolve()==environment]
    pip=[r for r in receipts if module_command(r["argv"],"pip") and Path(command_argv(r["argv"])[0]).absolute().parent==environment/"bin"]
    lock=[r for r in pip if "install" in r["argv"] and "-r" in r["argv"] and str(s.root/"requirements.lock") in r["argv"]]
    package=[r for r in pip if "install" in r["argv"] and str(s.root) in r["argv"] and "--no-deps" in r["argv"]]
    check=[r for r in pip if command_argv(r["argv"])[3:]==["check"]]
    if not all([creation,lock,package,check]):raise ValueError("clean venv/pinned install/package/pip check receipts required")
    installed=list(environment.glob("lib/python*/site-packages/fms"))
    if len(installed)!=1:raise ValueError("clean installed package absent")
    source=s.root/"src/fms"
    sourcefiles={str(p.relative_to(source)):sha(p) for p in source.rglob("*.py")}
    installedfiles={str(p.relative_to(installed[0])):sha(p) for p in installed[0].rglob("*.py")}
    if not sourcefiles or sourcefiles!=installedfiles:raise ValueError("clean installed source differs from frozen project")


def clean_python(argv,root,environment):
    argv=command_argv(argv)
    return bool(argv) and (root/argv[0]).absolute().parent==(root/environment).resolve()/"bin"


def _paired_realizations(rows):
    for key in {(r["scenario_id"],r["replicate_seed"]) for r in rows}:
        group=[r for r in rows if (r["scenario_id"],r["replicate_seed"])==key]
        if len({r["resource_signature"] for r in group})!=1 or len({r["realization_hash"] for r in group})!=1:
            raise ValueError("experiment resources/demand not paired within scenario/seed")


def _receipt(s,state,ident,current):
    r=state["commands"].get(ident)
    if not r:raise ValueError("missing command receipt "+ident)
    s._check_receipts(state,[ident],current,r["session_id"])
    return r


def _paths(value):
    if isinstance(value,dict):
        for key,item in value.items():
            if key in {"receipt_ids","receipt_id","nodeids","regression_nodeids","source_hashes","artifacts","snapshot","requirements_sha256","semantic_rationale","required_evidence","environment_path","finding_id","task_id","name","schema_version"}:continue
            yield from _paths(item)
    elif isinstance(value,list):
        for item in value:yield from _paths(item)
    elif isinstance(value,str) and (value.startswith("artifacts/") or value.startswith("instances/")):
        yield value


def evaluate_engineering(s,state,manifest,current):
    """Fail closed on any malformed/stale/missing input. Return actionable reasons."""
    try:
        if manifest.get("schema_version")!="1" or manifest.get("snapshot")!=current:raise ValueError("stale final manifest")
        if manifest.get("requirements_sha256")!=sha(s.root/"docs/requirements.yaml"):raise ValueError("requirements digest mismatch")
        artifacts=manifest["artifacts"]
        if not artifacts:raise ValueError("empty final artifact manifest")
        s._verify_manifest(list(artifacts),artifacts)
        for path in _paths({k:v for k,v in manifest.items() if k not in {"rows","finding_closures"}}):
            if path not in artifacts:raise ValueError("unhashed evidence: "+path)
        canonical=canonical_requirements(s.root)
        suites=manifest["suite"]
        if not isinstance(suites,list) or not suites:raise ValueError("full mandatory suite absent")
        passed={};allnodes=set()
        for suite in suites:
            receipt=_receipt(s,state,suite["receipt_id"],current)
            if not clean_python(receipt["argv"],s.root,manifest["clean_install"]["environment_path"]):raise ValueError("suite did not run installed clean Python")
            if not module_command(receipt["argv"],"pytest"):raise ValueError("JUnit not attached to pytest invocation")
            junit=suite["junit_path"]
            if not any(junit in arg for arg in receipt["argv"]):raise ValueError("JUnit output not bound to command argv")
            if receipt.get("output_artifacts",{}).get(junit)!=sha(s._artifact(junit)):raise ValueError("JUnit was not captured by actual check receipt")
            nodes=junit_passed(s._artifact(junit));passed[suite["receipt_id"]]=nodes;allnodes|=nodes
        rows=manifest["rows"]
        if set(rows)!=set(canonical):raise ValueError("row coverage set differs")
        for ident,mapping in canonical.items():
            row=rows[ident]
            expected_paths=set(mapping["implementation"]+mapping["equations"]+[mapping["source"].rsplit(":",1)[0]])
            if set(row["source_hashes"])!=expected_paths:raise ValueError("row source links differ: "+ident)
            s._verify_manifest(list(row["source_hashes"]),row["source_hashes"])
            if set(row["required_evidence"])!=set(mapping["required_evidence"]) or not row["semantic_rationale"].strip():raise ValueError("row evidence/rationale differs: "+ident)
            nodes=set(row["nodeids"])
            owned=set().union(*(passed.get(r,set()) for r in row["receipt_ids"]))
            if not nodes or not nodes<=owned:raise ValueError("row lacks actual owned passed nodeids: "+ident)
            if any(not any(matches(selector,n) for n in nodes) for selector in mapping["tests"]):raise ValueError("row test selectors not executed: "+ident)
            if any(not any(matches(selector,n) for selector in mapping["tests"]) for n in nodes):raise ValueError("unrelated row test substitution: "+ident)
        # The suite must cover every collected repository test, not merely a subset
        # named by broad requirement mappings. Collection receipt supplies exact IDs.
        collection=manifest.get("test_collection")
        if not collection:raise ValueError("full-suite test collection absent")
        cr=_receipt(s,state,collection["receipt_id"],current)
        if not clean_python(cr["argv"],s.root,manifest["clean_install"]["environment_path"]):raise ValueError("collection did not run clean Python")
        if not module_command(cr["argv"],"pytest") or "--collect-only" not in cr["argv"]:raise ValueError("test collection was not executed")
        expected=set(line.strip() for line in s._artifact(cr["artifact"]).read_text().splitlines() if line.startswith("tests/") and "::" in line)
        if not expected or expected!=allnodes:raise ValueError("full-suite executed nodes differ from actual collection")
        clean=manifest["clean_install"]
        if not clean["receipt_ids"] or not clean["environment_path"].startswith(".venv"):raise ValueError("clean installation absent")
        _validate_install(s,state,clean,current)
        required_commands={"validate-instance","solve","verify","simulate","visualize","optimize-layout","benchmark","orchestrate"}
        if set(manifest["commands"])!=required_commands:raise ValueError("required CLI commands missing")
        for command,ids in manifest["commands"].items():
            if not ids:raise ValueError("CLI receipt absent: "+command)
            for ident in ids:
                receipt=_receipt(s,state,ident,current)
                if not clean_python(receipt["argv"],s.root,clean["environment_path"]):raise ValueError("CLI did not run clean Python")
                if not module_command(receipt["argv"],"fms.cli") or cli_subcommand(receipt["argv"]) != command:raise ValueError("CLI command receipt mismatch: "+command)
        _validate_demos(s,state,manifest,current)
        _validate_experiments(s,state,manifest,current)
        _validate_portability(s,state,manifest,current)
        visual=manifest["visual_replay"]
        if not visual["screenshots"] or not visual["receipt_ids"]:raise ValueError("browser visual replay evidence absent")
        visual_receipts=[_receipt(s,state,ident,current) for ident in visual["receipt_ids"]]
        captured={p:h for r in visual_receipts for p,h in r.get("output_artifacts",{}).items()}
        for p in [visual["report"]]+visual["screenshots"]:
            if captured.get(p)!=sha(s._artifact(p)):raise ValueError("visual artifact not captured by actual browser check")
        browser=read(s._artifact(visual["report"]));inspection=read(s._artifact(visual["inspection"]))
        if browser.get("snapshot")!=current or browser.get("errors") or browser.get("passed") is not True:raise ValueError("visual replay browser check failed/stale")
        if inspection.get("snapshot")!=current or inspection.get("passed") is not True:raise ValueError("visual inspection failed/stale")
        from fms.orchestration.runtime_cycle import validate_cycle
        validate_cycle(s,state,read(s._artifact(manifest["runtime_cycle"])),current)
        scientific=manifest["scientific_report"]
        scientific_receipts=[_receipt(s,state,ident,current) for ident in scientific["receipt_ids"]]
        real_reports=[r for r in scientific_receipts if module_command(r["argv"],"fms.experiments.report") and clean_python(r["argv"],s.root,clean["environment_path"])]
        if not any(all(r.get("output_artifacts",{}).get(scientific[k])==sha(s._artifact(scientific[k])) for k in ["json","markdown"]) for r in real_reports):
            raise ValueError("scientific report not captured by actual clean module execution")
        report=read(s._artifact(scientific["json"]))
        if report.get("code_snapshot",report.get("snapshot"))!=current:raise ValueError("scientific report stale")
        if report.get("report_kind")!="scientific_synthesis_not_acceptance" or "completed" in report:
            raise ValueError("scientific report kind/completion claim invalid")
        for field in ["problem","scope","equations","algorithms","reference_model","demos","experiments","portability","limitations","input_artifacts"]:
            if not report.get(field):raise ValueError("scientific report section missing: "+field)
        s._verify_manifest(list(report["input_artifacts"]),report["input_artifacts"])
        from fms.experiments.report import _markdown
        if s._artifact(scientific["markdown"]).read_text()!=_markdown(report):raise ValueError("scientific Markdown differs from report data")
        _validate_closures(s,state,manifest,current,allnodes,engineering=True)
        return []
    except (ValueError,KeyError,TypeError,AttributeError,OSError,ET.ParseError) as exc:
        return [f"{type(exc).__name__}: {exc}"]


def _validate_demos(s,state,m,current):
    from fms.simulation.spacetime_replay import validate_bundle
    from fms.domain.schemas import load_instance
    demos=m["demos"]
    if len(demos)!=2 or {d["name"] for d in demos}!={"cell","expanded"}:raise ValueError("both exact demos required")
    for demo in demos:
        for ident in demo["receipt_ids"]:_receipt(s,state,ident,current)
        bundle=read(s._artifact(demo["bundle"]));instance=validate_bundle(bundle)
        if instance.content_hash()!=load_instance(s._artifact(demo["instance"])).content_hash():raise ValueError("demo instance differs")
        expected=(4,3,2,6) if demo["name"]=="cell" else (8,6,4,12)
        actual=(len(instance.vehicles),len(instance.machines),sum(not a.serves_source and not a.serves_sink for a in instance.arms),len(instance.jobs))
        if actual!=expected:raise ValueError("demo quantities differ")
        if not any(a.serves_source for a in instance.arms) or not any(a.serves_sink for a in instance.arms):raise ValueError("source/sink arms absent")
        if bundle["plan"]["code_snapshot"]!=current or bundle["report"]["code_snapshot"]!=current or not bundle["report"]["executable"] or bundle["trace"]["status"]!="COMPLETED":raise ValueError("demo not executable current completion")
        if read(s._artifact(demo["trace"]))!=bundle["trace"]:raise ValueError("demo visualization trace differs")
        if len(s._artifact(demo["visualization"]).read_bytes())<1000:raise ValueError("demo visualization empty")


def _validate_experiments(s,state,m,current):
    from fms.experiments.config import BenchmarkConfig
    from fms.validation.spacetime import digest
    campaigns=m["experiments"]
    if not isinstance(campaigns,list) or len(campaigns)<2:raise ValueError("reference and larger campaigns required")
    profiles=set();methods=set()
    for campaign in campaigns:
        for ident in campaign["receipt_ids"]:_receipt(s,state,ident,current)
        path=s._artifact(campaign["manifest"]);data=read(path)
        if data.get("code_snapshot")!=current or data.get("status")!="FINISHED":raise ValueError("experiment unfinished/stale")
        raw_path=s._artifact(campaign["raw_rows"])
        rows=read(raw_path) if raw_path.suffix==".json" else [json.loads(line) for line in raw_path.read_text().splitlines() if line.strip()]
        config=BenchmarkConfig.model_validate(read(path.parent/"resolved_config.json"))
        if data.get("config_hash")!=digest(config):raise ValueError("experiment configuration hash differs")
        expected={(scenario,seed,method) for scenario in config.evaluation_scenario_ids for seed in config.replicate_seeds for method in config.methods}
        actual=[(r["scenario_id"],r["replicate_seed"],r["method"]) for r in rows]
        if len(actual)!=len(set(actual)) or set(actual)!=expected or len(rows)!=data["attempted"]:raise ValueError("experiment attempt coverage mismatch")
        profiles.add(config.evaluator.profile);methods.update(config.methods)
        for row in rows:
            if row.get("code_snapshot")!=current or row.get("evaluation_partition")!="evaluation":raise ValueError("experiment row stale/not held out")
            if not row["executable"] and any(row.get(k) is not None for k in ["objective","movement","metrics"]):raise ValueError("failed experiment has cost")
        _paired_realizations(rows)
        for relative,digest_value in data["artifacts"].items():
            artifact=path.parent/relative
            if not artifact.resolve().is_relative_to(s.root) or sha(artifact)!=digest_value:raise ValueError("experiment artifact changed")
        analysis=read(s._artifact(campaign["analysis"]))
        if analysis.get("code_snapshot")!=current:raise ValueError("experiment analysis stale")
    if not {"spatial-reference","spatial-decomposed"}<=profiles or not {"A","B","C","C_fixed_parking","local_advance","local_coordinated_arms"}<=methods:
        raise ValueError("reference/scale or fixed-resource ablation coverage absent")


def _validate_portability(s,state,m,current):
    from fms.domain.schemas import Instance,load_instance
    from fms.validation.perturbations import verify_execution
    from fms.simulation.portability import apply_profile
    from fms.routing.graph import build_graph
    from fms.routing.geometry import segment_free
    entry=m["portability"]
    for ident in entry["receipt_ids"]:_receipt(s,state,ident,current)
    data=read(s._artifact(entry["report"]))
    if data.get("status")!="SIMULATED_PORTABILITY_COMPLETED" or data.get("simulated") is not True or data.get("hardware_validated") is not False:raise ValueError("simulated portability incomplete")
    rows=data["rows"];profiles={r["profile"] for r in rows};successes=set();negatives=0
    if len(profiles)<2:raise ValueError("two profiles missing")
    config=data["config"]
    expected={(p["name"],scenario,seed) for p in config["profiles"] for scenario in [config["instance"]]+config["incompatible_instances"] for seed in config["seeds"]}
    actual=[(r["profile"],r["scenario"],r["seed"]) for r in rows]
    if len(actual)!=len(set(actual)) or set(actual)!=expected:raise ValueError("portability planned coverage differs")
    for row in rows:
        evidence_path=Path(row["evidence"])
        if evidence_path.is_absolute():evidence_path=evidence_path.resolve().relative_to(s.root)
        evidence=read(s._artifact(str(evidence_path)))
        instance=apply_profile(load_instance(s.root/row["scenario"]),row["profile_data"])
        if row["instance_hash"]!=instance.content_hash():raise ValueError("portability instance identity differs")
        if row["executable"]:
            bundle=evidence["bundle"]
            if not evidence["executable"] or bundle["plan"]["code_snapshot"]!=current or Instance.model_validate(bundle["instance"]).content_hash()!=instance.content_hash():raise ValueError("successful profile stale/different")
            check=verify_execution(instance,bundle)
            if not check.get("valid"):raise ValueError("portability independent replay failed")
            successes.add(row["profile"])
        else:
            if evidence.get("executable") or any(evidence.get(k) is not None for k in ["objective","movement","metrics"]):raise ValueError("negative portability has successful cost")
            if not evidence.get("diagnostics"):raise ValueError("negative portability has no reason")
            # Graph failures are independently reproducible incompatibility evidence;
            # other timeout outcomes remain negative, not infeasibility certificates.
            graphs=[build_graph(instance,v,use_cache=False) for v in instance.vehicles]
            if any(g["status"]!="OK" for g in graphs) or any(not segment_free(instance,v,v.initial_position,v.initial_position) for v in instance.vehicles):negatives+=1
    if successes!=profiles or not negatives:raise ValueError("two successful profiles and genuine incompatible geometry required")


def _validate_closures(s,state,m,current,nodes,engineering=False):
    closures=m.get("finding_closures",[]);known={}
    for task in state["tasks"].values():
        for f in task.get("findings",[]):known[f["finding_id"]]=task["spec"]["task_id"]
    # Include unregistered historical typed reports explicitly preserved by root.
    for closure in closures:
        for path in closure.get("historical_reports",[]):
            historical=read(s._artifact(path))
            if closure["finding_id"] not in {f["finding_id"] for f in historical.get("findings",[])}:raise ValueError("closure original finding absent")
        if not closure.get("regression_nodeids") or not set(closure["regression_nodeids"])<=nodes:raise ValueError("finding closure lacks actual regression")
    from fms.orchestration.historical_findings import HISTORICAL
    indexed={c["finding_id"]:c for c in closures}
    for baseline in HISTORICAL:
        ident=baseline["finding_id"]
        if ident not in indexed:raise ValueError("unregistered historical finding omitted: "+ident)
        closure=indexed[ident]
        if closure["task_id"]!=baseline["task_id"] or set(closure.get("historical_reports",[]))!=set(baseline["historical_reports"]):
            raise ValueError("historical closure provenance differs")
        s._verify_manifest(list(baseline["historical_reports"]),baseline["historical_reports"])
        if any(not any(matches(selector,n) for n in closure["regression_nodeids"]) for selector in baseline["regression_selectors"]):
            raise ValueError("historical regression selectors not executed: "+ident)
    ids=[c["finding_id"] for c in closures]
    if len(ids)!=len(set(ids)) or not set(known)<=set(ids):raise ValueError("historical finding closure missing")


def registered_engineering(s,state,current):
    try:
        entry=state["final_evidence"]
        if entry["snapshot"]!=current:raise ValueError("registered final evidence stale")
        s._verify_manifest([entry["path"]],{entry["path"]:entry["sha256"]})
        return evaluate_engineering(s,state,read(s._artifact(entry["path"])),current)
    except (KeyError,ValueError,OSError) as exc:return ["final evidence: "+str(exc)]


def validate_final_audit(s,state,current):
    try:
        entry=state["final_audit"];report=entry["report"]
        if report["role"]!="final_auditor" or report["snapshot"]!=current or report["verdict"]!="pass" or report["findings"] or report["backend_kind"]=="replay":raise ValueError("final C invalid/stale")
        s._check_receipts(state,report["checks_executed"],current,report["reviewer_session_id"])
        s._verify_manifest(report["evidence_paths"],entry["evidence_manifest"])
        return []
    except (KeyError,ValueError,OSError) as exc:return ["final audit: "+str(exc)]


def global_acceptance(s,state,current):
    unmet=[f"{p} not accepted" for p,status in state["phases"].items() if status!="accepted"]
    unmet+=registered_engineering(s,state,current)+validate_final_audit(s,state,current)
    if time.time()-state["started_at"]>=state["budget"]["max_wall_time"]:unmet.append("wall budget exceeded")
    if state["resources"]["agent_calls"]>state["budget"]["max_agent_calls"]:unmet.append("agent budget exceeded")
    if state["resources"]["solver_seconds"]>state["budget"]["max_solver_seconds"]:unmet.append("solver budget exceeded")
    if state["budget"]["monetary_limit"]!=0:unmet.append("unauthorized monetary policy")
    if any(r.get("status") in {"running","uncertain"} and state.get("command_reconciliations",{}).get(ident,{}).get("status")!="abandoned" and not (
        # The current acceptance CLI's enclosing live check is allowed to finish
        # after computing its own result; no other in-flight work is admissible.
        r.get("status")=="running" and module_command(r.get("argv",[]),"fms.cli") and cli_subcommand(r["argv"])=="acceptance"
        and r.get("owner_start") is not None and s._process_identity(r.get("owner_pid",-1))==r.get("owner_start")
    ) for ident,r in state["commands"].items()):unmet.append("unreconciled command lease")
    if any(r.get("status") in {"running","uncertain"} for r in state.get("invocations",{}).values()):unmet.append("unreconciled provider invocation")
    return {"schema_version":"1","completed":not unmet,"snapshot":current,"unmet":unmet}


def build_evidence(root,config,out):
    """Materialize hashes/row links from real registered receipts and JUnit files."""
    from fms.orchestration.snapshot import snapshot
    from fms.orchestration.state import atomic_json
    from fms.orchestration.supervisor import Supervisor
    root=Path(root).resolve();s=Supervisor(root);state=s._read()
    result=dict(config);result.update(schema_version="1",snapshot=snapshot(root),requirements_sha256=sha(root/"docs/requirements.yaml"))
    rows=canonical_requirements(root);suites={x["receipt_id"]:junit_passed(root/x["junit_path"]) for x in config["suite"]}
    result["rows"]={}
    for ident,mapping in rows.items():
        paths=set(mapping["implementation"]+mapping["equations"]+[mapping["source"].rsplit(":",1)[0]])
        matched={receipt:{n for n in nodes if any(matches(sel,n) for sel in mapping["tests"])} for receipt,nodes in suites.items()}
        result["rows"][ident]={"source_hashes":{p:sha(root/p) for p in sorted(paths)},"nodeids":sorted(set().union(*matched.values())),
            "receipt_ids":[r for r,nodes in matched.items() if nodes],"semantic_rationale":mapping["semantic_rationale"],"required_evidence":mapping["required_evidence"]}
    if "closure_plan" in result:
        plan=read(root/result.pop("closure_plan"));closures=[]
        allnodes=set().union(*suites.values())
        for closure in plan["closures"]:
            closures.append({"finding_id":closure["finding_id"],"task_id":closure["task_id"],
                "historical_reports":closure["historical_reports"],"correction_basis":closure["correction_basis"],
                "regression_nodeids":sorted(n for n in allnodes if any(matches(sel,n) for sel in closure["regression_selectors"]))})
        result["finding_closures"]=closures
    paths=set(_paths({k:v for k,v in result.items() if k not in {"rows","artifacts"}}))
    for closure in result.get("finding_closures",[]):paths.update(closure.get("historical_reports",[]))
    result["artifacts"]={p:sha(s._artifact(p)) for p in sorted(paths)}
    atomic_json(Path(out),result)
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("--root",type=Path,default=Path.cwd());parser.add_argument("--config",type=Path,required=True);parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args();build_evidence(args.root,read(args.config),args.out)
