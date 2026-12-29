"""Local FMS commands with typed artifact boundaries and explicit result codes."""
import argparse
import json
from pathlib import Path
import sys

import yaml
from fms.domain.schemas import Instance, load_instance
from fms.domain.structured_input import load_mapping_document, read_document
from fms.domain.solution import Solution
from fms.domain.handling_solution import HandlingSolution
from fms.domain.fleet_solution import FleetSolution
from fms.domain.spatial_solution import SpatialSolution
from fms.validation.fleet import verify as verify_fleet
from fms.validation.handling import verify as verify_handling
from fms.validation.jobshop import verify
from fms.orchestration.schemas import Budget, Decision, ExecutionReport, ReviewReport, TaskSpec
from fms.orchestration.snapshot import build_snapshot, data_project_snapshot, snapshot
from fms.orchestration.state import atomic_json
from fms.orchestration.publication import claim_output, publish_spatial
from fms.orchestration.supervisor import Supervisor


def _object(value, label):
    if type(value) is not dict:
        raise ValueError(f'{label} must be a JSON object')
    return value


def _read_object(path, label):
    return _object(read_document(path, label=label, fmt='json'), label)


def _config_file(path, label):
    fmt = 'json' if path.suffix.lower()=='.json' else 'yaml'
    return read_document(path, label=label, fmt=fmt)


def _warn_legacy_profile(profile):
    if profile == 'spatial-decomposed':
        print('WARNING: profile spatial-decomposed is LEGACY (historical serial baseline); '
              'the current method is spatial-portfolio (--profile auto)', file=sys.stderr)


ITERATIVE_SPATIAL_PROFILES = frozenset({'spatial-decomposed', 'spatial-parallel', 'spatial-missions',
                                        'spatial-portfolio'})


def _within_cap(flag, seconds, instance):
    """P-25: a CP budget above the instance cap is rejected, never silently clipped downstream."""
    cap = instance.solver_config.max_time_seconds
    if seconds > cap:
        raise ValueError(f'{flag} {seconds} exceeds the instance solver_config.max_time_seconds {cap}; '
                         f'request at most {cap}')


def _bound_certificate(args):
    """Write the certificate only after the independent checker accepts it."""
    import os
    from fms.routing.certified_bounds import BoundUnavailable, certificate
    from fms.validation import bound_certificate as checker
    instance = load_instance(args.instance)
    try:
        produced = certificate(instance)
    except BoundUnavailable as exc:
        print(json.dumps({"status": exc.status, "detail": exc.reason, "certificate": None}))
        print(f"no certificate written: {exc}", file=sys.stderr)
        return 3
    report = checker.verify_certificate(instance, json.loads(json.dumps(produced)))
    if not report["valid"]:
        print(json.dumps({"status": "VERIFICATION_FAILED", "errors": report["errors"], "certificate": None}))
        print("no certificate written: the independent checker rejected it", file=sys.stderr)
        return 5
    text = json.dumps(produced, indent=2, sort_keys=True) + "\n"
    temporary = args.out.with_name(args.out.name + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, args.out)
    print(json.dumps({"status": "BOUND", "valid": True, "lower_bound_ticks": produced["lower_bound_ticks"],
                      "bound_name": produced["bound_name"], "certificate": str(args.out)}))
    return 0


def _verify_bound(args):
    from fms.validation.bound_certificate import gap, verify_certificate
    if args.makespan is not None and args.makespan <= 0:
        raise ValueError("--makespan must be a positive integer number of ticks")
    instance = load_instance(args.instance)
    try:
        supplied = read_document(args.certificate, label="certificate", fmt="json")
    except ValueError as exc:
        supplied, report = None, {"valid": False, "errors": [f"unreadable certificate: {exc}"]}
    else:
        report = verify_certificate(instance, supplied)
    result = dict(valid=report["valid"], errors=report["errors"],
                  lower_bound_ticks=supplied.get("lower_bound_ticks") if report["valid"] else None,
                  bound_name=supplied.get("bound_name") if report["valid"] else None)
    if report["valid"] and args.makespan is not None:
        result["gap"] = gap(args.makespan, result["lower_bound_ticks"], result["bound_name"])
    print(json.dumps(result))
    return 0 if report["valid"] else 1


def _budget_request(args):
    """Validate --budget-seconds/--decision; None when the budget interface is not used."""
    from math import isfinite
    if args.budget_seconds is None:
        if args.decision is not None:
            raise ValueError('--decision requires --budget-seconds')
        if args.bound_seconds is None:
            args.bound_seconds = 0.0
        return None
    if not isfinite(args.budget_seconds) or args.budget_seconds <= 0:
        raise ValueError('--budget-seconds must be a finite number of seconds greater than zero')
    if args.profile != 'auto':
        raise ValueError('--budget-seconds selects the stages itself; use it only with --profile auto')
    explicit = [flag for flag, value in (('--routing-seconds', args.routing_seconds),
                                         ('--max-iterations', args.max_iterations),
                                         ('--bound-seconds', args.bound_seconds),
                                         ('--portfolio-strategy', args.portfolio_strategy)) if value is not None]
    if explicit:
        raise ValueError(f'--budget-seconds is incompatible with {", ".join(explicit)}')
    args.decision = args.decision or 'both'
    args.bound_seconds = 0.0
    return args.budget_seconds


def _budget_publish(selection, instance, out):
    from fms.routing import budget_selection
    budget_selection.run_certified(selection, instance, out)
    budget_selection.finish(selection)
    atomic_json(out / 'budget_selection.json', selection)
    return str(out / 'budget_selection.json')


def _budget_bound_only(selection, instance, out):
    """Decision bound: no plan; the certified bound (and the uncertified analytic one, listed only)."""
    from fms.routing import budget_selection
    from fms.routing.parallel_bounds import analytic_bound
    claim_output(out)
    budget_selection.record_analytic(selection, analytic_bound(instance))
    path = _budget_publish(selection, instance, out)
    winner = selection['winner']['bound']
    won = budget_selection.stage(selection, winner) if winner else {}
    print(json.dumps(dict(status='BOUND' if winner else 'NO_CERTIFIED_BOUND', lower_bound_ticks=won.get('lower_bound_ticks'),
                          bound_name=won.get('bound_name'), certificate=won.get('certificate'),
                          budget_selection=path), indent=2))
    return 0 if winner else 3


def main(argv=None):
    from fms.orchestration.solver_budget import denial_tracker
    with denial_tracker() as denied:
        code = _main(argv)
        if denied():
            print("SOLVER_BUDGET_EXHAUSTED: a CP-SAT call was denied by an exhausted solver ledger; results are not search outcomes", file=sys.stderr)
            return 6
    return code


def _main(argv=None):
    parser = argparse.ArgumentParser(prog="fms", epilog="exit codes: 0 ok; 2 error; 3/4/5 command-specific; 6 solver budget exhausted (SOLVER_BUDGET_EXHAUSTED)")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-instance")
    validate.add_argument("--instance", type=Path, required=True)
    solve_parser = commands.add_parser("solve")
    solve_parser.add_argument("--profile", choices=["auto", "processing", "handling", "fleet", "spatial-reference", "spatial-decomposed", "spatial-parallel", "spatial-missions", "spatial-portfolio"], default="auto",
        help="LEGACY: spatial-decomposed (historical serial baseline). Current method: "
             "auto (spatial-portfolio).")
    solve_parser.add_argument("--instance", type=Path, required=True)
    solve_parser.add_argument("--out", type=Path, required=True)
    solve_parser.add_argument("--graphs", type=Path, help="JSON mapping vehicle ID to explicit P5 finite graph")
    solve_parser.add_argument("--routing-seconds", type=float, default=None)
    solve_parser.add_argument(
        "--max-iterations", type=int, default=None,
        help="iteration limit; by default the planner's own default is used; only for iterative spatial profiles")
    solve_parser.add_argument("--retiming-only", action="store_true", help="omit route and assignment neighborhoods in spatial-parallel")
    solve_parser.add_argument(
        "--bound-seconds", type=float, default=None, help="optional additional CP time for a makespan relaxation with "
        "a budgeted spatial planner; at most solver_config.max_time_seconds (larger values are rejected)")
    solve_parser.add_argument("--warm-start", type=Path, help="validated spatial plan to retain and improve in spatial-missions or spatial-portfolio")
    solve_parser.add_argument("--portfolio-strategy", choices=("portfolio", "arm_repair", "missions_first", "lns"),
                              help="choose the spatial-portfolio search strategy (lns: large neighbourhood search)")
    solve_parser.add_argument("--stage-profile", action="store_true",
                              help="add per-stage wall time, peak memory and model sizes to metrics.json "
                                   "(stage_profile; telemetry outside plan_hash); spatial profiles only")
    solve_parser.add_argument("--budget-seconds", type=float, default=None,
                              help="wall seconds you can wait (finite, > 0); the engine picks the stages with a "
                                   "versioned table and writes budget_selection.json; only with --profile auto")
    solve_parser.add_argument("--decision", choices=("plan", "bound", "both"), default=None,
                              help="with --budget-seconds: a validated plan, a certified lower bound or both "
                                   "(default both)")
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--instance", type=Path, required=True)
    verify_parser.add_argument("--plan", type=Path, required=True)
    certificate = commands.add_parser("certify-missions", help="bound a validated plan in the exact-translation domain")
    certificate.add_argument("--instance", type=Path, required=True)
    certificate.add_argument("--plan", type=Path, required=True)
    certificate.add_argument(
        "--solver-seconds", type=float, default=0.0,
        help="CP time for the mission bound; at most solver_config.max_time_seconds (larger values are rejected)")
    certificate.add_argument("--bound-profile", choices=["ordered", "closed-docks"], default="ordered",
                             help="closed-docks requires exact service poses and continuous disk separation")
    certificate.add_argument("--out", type=Path, required=True)
    bound_certificate = commands.add_parser(
        "bound-certificate", help="integer lower-bound certificate of the validated spatial makespan (P15-T07)")
    bound_certificate.add_argument("--instance", type=Path, required=True)
    bound_certificate.add_argument("--out", type=Path, required=True)
    verify_bound = commands.add_parser(
        "verify-bound", help="recompute a lower-bound certificate from the instance with exact integer arithmetic")
    verify_bound.add_argument("--instance", type=Path, required=True)
    verify_bound.add_argument("--certificate", type=Path, required=True)
    verify_bound.add_argument("--makespan", type=int, default=None,
                              help="validated makespan in ticks (> 0); adds the gap naming the bound")
    simulation = commands.add_parser("simulate")
    simulation.add_argument("--instance", type=Path, required=True)
    simulation.add_argument("--plan", type=Path)
    simulation.add_argument("--mode", choices=["replay", "policy"], default="replay")
    simulation.add_argument("--max-events", type=int, default=100000)
    simulation.add_argument("--out", type=Path, required=True)
    simulation.add_argument('--perturbations',type=Path,help='seeded controller configuration JSON/YAML')
    simulation.add_argument('--replan',action='store_true',help='execute serial spatial residual control from authenticated state')
    simulation.add_argument('--repair',action='store_true',help='explicit simulated repair before checkpoint resumption')
    simulation.add_argument('--checkpoint',type=Path,help='resume a replay-authenticated controller checkpoint')
    simulation.add_argument('--routing-seconds',type=float,default=10.)
    simulation.add_argument('--strategy',choices=('S0','S1','S2','S3'),help='D-04 strategy over --plan')
    portability=commands.add_parser('portability')
    portability.add_argument('--config',type=Path,required=True)
    portability.add_argument('--out',type=Path,required=True)
    perturbation_check=commands.add_parser('verify-perturbation')
    perturbation_check.add_argument('--bundle',type=Path,required=True)
    spatial = commands.add_parser("spatial-replay")
    spatial.add_argument("--instance", type=Path, required=True)
    spatial.add_argument("--plan", type=Path, required=True)
    spatial.add_argument("--out", type=Path, required=True)
    spatial.add_argument("--max-events", type=int, default=100000)
    visualize = commands.add_parser("visualize")
    visualize.add_argument("--trace", type=Path, required=True)
    visualize.add_argument("--out", type=Path, required=True)
    route_parser = commands.add_parser("route")
    route_parser.add_argument("--instance", type=Path, required=True)
    route_parser.add_argument("--vehicle", required=True)
    route_parser.add_argument("--origin", required=True, help="kind:id, e.g. initial:v1")
    route_parser.add_argument("--destination", required=True, help="kind:id, e.g. dock:d1")
    route_parser.add_argument("--out", type=Path, required=True)
    move = commands.add_parser("move-machine", help="move one machine with ADR 0011 semantics (P16-T02)")
    move.add_argument("--instance", type=Path, required=True)
    move.add_argument("--machine", required=True)
    move.add_argument("--x", type=float, required=True)
    move.add_argument("--y", type=float, required=True)
    move.add_argument("--out", type=Path, required=True)
    move_arm_parser = commands.add_parser("move-arm", help="move one arm base with D-05 separation check (P16-T02b)")
    move_arm_parser.add_argument("--instance", type=Path, required=True)
    move_arm_parser.add_argument("--arm", required=True)
    move_arm_parser.add_argument("--x", type=float, required=True)
    move_arm_parser.add_argument("--y", type=float, required=True)
    move_arm_parser.add_argument("--out", type=Path, required=True)
    compare_parser = commands.add_parser("compare", help="compare two layouts (or one and a machine move) under one preset (P16-T03)")
    compare_parser.add_argument("--a", type=Path, required=True, help="layout A (instance file)")
    compare_parser.add_argument("--b", type=Path, help="layout B (instance file); excludes --move-machine")
    compare_parser.add_argument("--move-machine", help="B = A with this machine moved to (--x, --y); excludes --b")
    compare_parser.add_argument("--x", type=float)
    compare_parser.add_argument("--y", type=float)
    compare_parser.add_argument("--budget-seconds", type=float, required=True, help="same wall budget for both sides")
    compare_parser.add_argument("--out", type=Path, required=True, help="new or empty directory")
    compare_parser.add_argument("--html", action="store_true", help="also write a self-contained comparison.html (P16-T05)")
    compare_parser.add_argument("--policy-a", help="PICK:VEHICLE: A = --a executed with nominal S1 under these policies (needs --policy-b) (P17-T07a)")
    compare_parser.add_argument("--policy-b", help="PICK:VEHICLE: B = --a executed with nominal S1 under these policies; excludes --b and --move-machine (P17-T07a)")
    editor_parser = commands.add_parser("editor", help="local layout editor on 127.0.0.1 with a session token (P16-T06)")
    editor_parser.add_argument("instance", type=Path, help="instance file (never modified)")
    editor_parser.add_argument("--out", type=Path, required=True, help="new or empty directory; the only place written")
    editor_parser.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default 0: a free port)")
    layout_parser = commands.add_parser("optimize-layout")
    layout_parser.add_argument("--config", type=Path, required=True)
    layout_parser.add_argument("--out", type=Path, required=True)
    benchmark = commands.add_parser("benchmark")
    benchmark.add_argument("--config", type=Path, required=True)
    benchmark.add_argument("--out", type=Path, required=True)
    experiment = commands.add_parser("experiment", help="P14 campaign over the frozen battery")
    experiment_actions = experiment.add_subparsers(dest="experiment_action", required=True)
    experiment_run = experiment_actions.add_parser("run")
    experiment_run.add_argument("config", type=Path)
    experiment_run.add_argument("--out", type=Path, required=True)
    experiment_reproduce = experiment_actions.add_parser("reproduce")
    experiment_reproduce.add_argument("directory", type=Path)
    experiment_reproduce.add_argument("--out", type=Path, required=True)
    analysis = commands.add_parser("analyze-benchmark")
    analysis.add_argument("--rows", type=Path, required=True)
    analysis.add_argument("--out", type=Path, required=True)
    analysis.add_argument("--baseline", default="A")
    analysis.add_argument("--bootstrap-seed", type=int, default=0)
    analysis.add_argument("--bootstrap-samples", type=int, default=2000)
    commands.add_parser("status", help="LEGACY-FROZEN: P10 process status (read-only); not maintained", description="LEGACY-FROZEN (P11-T11d): P10 orchestration status, read-only (writes nothing under state/); development is governed by AGENTS.md + Git.")
    commands.add_parser("snapshot")
    schemas = commands.add_parser("export-schemas")
    schemas.add_argument("--out", type=Path, required=True)
    orchestrate = commands.add_parser("orchestrate", help="LEGACY-FROZEN: P10 orchestration; not maintained", description="LEGACY-FROZEN (P11-T11d): P10 orchestration, kept unchanged for compatibility; development is governed by AGENTS.md + Git.")
    orchestrate.add_argument("--config", type=Path, required=True)
    orchestrate.add_argument("--resume", action="store_true")
    orchestrate.add_argument("--runtime-cycle", type=Path, help="isolated real Codex fixture proof output")
    orchestrate.add_argument("--task-id", default="P10-final-automation-audit")
    orchestrate.add_argument("--interrupt-after-review", action="store_true")
    orchestrate.add_argument("--provider-timeout", type=float, default=300)
    acceptance = commands.add_parser("acceptance", help="LEGACY-FROZEN: P10 final acceptance; not maintained", description="LEGACY-FROZEN (P11-T11d): P10 orchestration, kept unchanged for compatibility; development is governed by AGENTS.md + Git.")
    acceptance.add_argument("--out", type=Path, required=True)
    acceptance.add_argument("--evidence", type=Path, help="register precomputed final engineering manifest")
    args = parser.parse_args(argv)
    try:
        supervisor = Supervisor(args.root)
        if args.command == "benchmark":
            from fms.experiments.config import load_config
            from fms.experiments.runner import run
            result = run(load_config(args.config), args.out, args.root)
            print(json.dumps(dict(attempted=result["manifest"]["attempted"], completed=result["manifest"]["completed"], artifacts=str(args.out)), indent=2))
            return 0
        elif args.command == "experiment" and args.experiment_action == "reproduce":
            from fms.experiments.battery_reproduce import reproduce_experiment
            report = reproduce_experiment(args.directory, args.out)
            print(json.dumps(dict(all_match=report["all_match"], artifacts=str(args.out)), indent=2))
            return 0 if report["all_match"] else 1
        elif args.command == "experiment":
            from fms.experiments.battery_runner import run_experiment
            manifest = run_experiment(args.config, args.out, args.root)
            print(json.dumps(dict(experiment_id=manifest["experiment_id"], runs=manifest["runs"],
                                  status_counts=manifest["status_counts"], artifacts=str(args.out)), indent=2))
            return 0
        elif args.command == "analyze-benchmark":
            from fms.experiments.analysis import export_analysis
            text = args.rows.read_text()
            if args.rows.suffix == ".json":
                rows = read_document(args.rows, label='experiment rows', fmt='json')
            else:
                rows = []
                for number, line in enumerate(text.splitlines(),1):
                    if line.strip():
                        try:
                            rows.append(load_mapping_document(line,'json'))
                        except ValueError as error:
                            raise ValueError(f'{args.rows}, row {number}: {error}') from error
            if type(rows) is not list:raise ValueError('benchmark rows must be a JSON array')
            export_analysis(rows, args.out, baseline=args.baseline, bootstrap_seed=args.bootstrap_seed, bootstrap_samples=args.bootstrap_samples)
            print(json.dumps(dict(artifacts=str(args.out), solver_invoked=False)))
            return 0
        elif args.command == "optimize-layout":
            from fms.layout.config import load_config
            from fms.layout.search import optimize
            layout_config = load_config(args.config)
            _warn_legacy_profile(layout_config.evaluator.profile)
            result = optimize(layout_config, args.out, args.root)
            print(json.dumps(dict(selected_candidate_id=result["selected_candidate_id"], selection_status=result["selection_status"], certificate=result["certificate"], artifacts=str(args.out)), indent=2))
            return 0 if result["selected_candidate_id"] is not None else 4
        elif args.command == "compare":
            from fms.layout.compare import compare
            document, code = compare(args.a, args.out, args.budget_seconds, b_path=args.b, move_machine_id=args.move_machine,
                                     x=args.x, y=args.y, root=args.root, html=args.html,
                                     policy_a=args.policy_a, policy_b=args.policy_b)
            print(json.dumps(dict(comparison=str(args.out / "comparison.json"),
                                  A=document["sides"]["A"]["status"], B=document["sides"]["B"]["status"],
                                  verdict=document["verdict"]["verdict"])))
            return code
        elif args.command == "editor":
            from fms.editor.server import serve
            return serve(args.instance, args.out, args.port)
        elif args.command in ("move-machine", "move-arm"):
            from fms.layout.move import move_arm, move_machine
            if args.out.resolve() == args.instance.resolve():
                raise ValueError("--out must not be the --instance file")
            if args.command == "move-arm":
                moved = move_arm(load_instance(args.instance), args.arm, [args.x, args.y])
            else:
                moved = move_machine(load_instance(args.instance), args.machine, [args.x, args.y])
            print(json.dumps(dict(status=moved["status"], reasons=moved["reasons"]), indent=2))
            if moved["status"] != "ACCEPTED":
                return 3 if moved["status"] == "REJECTED" else 4
            args.out.write_text(json.dumps(moved["instance"].model_dump(mode="json"), indent=2))
            return 0
        elif args.command == "validate-instance":
            from fms.validation.arm_separation import check_arm_separation, is_pre_rule
            instance = load_instance(args.instance)
            violations = check_arm_separation(instance)
            if violations:
                print(json.dumps({"error": "ARM_SEPARATION", "detail": "; ".join(v["message"] for v in violations),
                                  "violations": violations, "pre_rule": is_pre_rule(instance)}), file=sys.stderr)
                return 2
            result = {"valid": True, "instance_id": instance.instance_id, "instance_hash": instance.content_hash(),
                      "arm_separation": "PASS",
                      "scope": "schema; arm_separation (D-05); physical feasibility not certified"}
        elif args.command == "route":
            from fms.routing.pathfinding import route
            instance = load_instance(args.instance)
            vehicle = next((v for v in instance.vehicles if v.id == args.vehicle), None)
            if vehicle is None: raise ValueError("unknown vehicle")
            result = route(instance, vehicle, args.origin, args.destination)
            atomic_json(args.out, result)
            print(json.dumps(result, indent=2))
            return 0 if result['status'] == 'FOUND' else 4
        elif args.command == "spatial-replay":
            from fms.simulation.spatial_replay import spatial_replay
            if args.max_events < 0: raise ValueError("max-events must be nonnegative")
            instance = load_instance(args.instance)
            raw_plan = _read_object(args.plan, 'plan')
            output = claim_output(args.out)
            if raw_plan.get('model_profile') == 'FLEET_SPATIAL':
                from fms.simulation.spacetime_replay import verify_bundle as spatial_replay
            bundle = spatial_replay(instance, raw_plan,
                code_snapshot=build_snapshot(), max_events=args.max_events)
            paths = publish_spatial(instance, raw_plan, bundle, output)
            result = dict(bundle['report'], artifacts=paths)
            print(json.dumps(result, indent=2))
            return 0 if result['executable'] else 4
        elif args.command == "visualize":
            from fms.visualization.spatial import export_spatial
            outdir = args.out.parent if args.out.suffix == '.html' else args.out
            if (outdir/'.fms-run').exists() and args.trace.parent.resolve() != outdir.resolve():
                raise ValueError('visualization destination belongs to another run; choose a fresh --out')
            perturbation_path=args.trace if args.trace.name=='perturbation_bundle.json' else args.trace.parent/'perturbation_bundle.json'
            if perturbation_path.exists():
                from fms.validation.perturbations import verify_execution
                bundle=_read_object(perturbation_path, 'perturbation bundle')
                if type(bundle) is not dict or type(bundle.get('instance')) is not dict:raise ValueError('perturbation visualization requires a bundle and instance object')
                instance=Instance.model_validate(bundle['instance'])
                report=verify_execution(instance,bundle)
                if not report['executable']:raise ValueError('perturbed visualization requires a passing independent history check')
                if args.trace.name!='perturbation_bundle.json' and _read_object(args.trace, 'trace')!=bundle['trace']:raise ValueError('trace differs from perturbation bundle')
                paths=export_spatial(instance,bundle['trajectories'],bundle['trace'],report,outdir)
                if args.out.suffix=='.html':args.out.write_text(Path(paths['html']).read_text())
                print(json.dumps(dict(artifacts=paths,executable=True),indent=2));return 0
            bundle_path = args.trace if args.trace.name == 'spatial_bundle.json' else args.trace.parent / 'spatial_bundle.json'
            if not bundle_path.exists(): raise ValueError("spatial visualization requires spatial-replay bundle alongside trace")
            bundle = _read_object(bundle_path, 'spatial bundle')
            for field in ('instance','plan','trace','trajectories','report'):
                _object(bundle.get(field), 'spatial bundle '+field)
            if args.trace.name != 'spatial_bundle.json' and _read_object(args.trace, 'trace') != bundle['trace']:
                raise ValueError("trace differs from spatial bundle")
            from fms.simulation.spatial_replay import validate_bundle
            if bundle['plan'].get('model_profile') == 'FLEET_SPATIAL':
                from fms.simulation.spacetime_replay import validate_bundle
            instance = validate_bundle(bundle)
            paths = export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], outdir)
            if args.out.suffix == '.html':
                source = Path(paths['html'])
                if source != args.out: args.out.write_text(source.read_text())
                paths['html'] = str(args.out)
            result = dict(artifacts=paths, executable=bundle['report']['executable'])
        elif args.command == 'portability':
            from fms.simulation.portability import compare
            result=compare(_config_file(args.config, 'configuration'),args.out,root=args.root,code_snapshot=build_snapshot())
            print(json.dumps(result,indent=2))
            return 0 if result['status']=='SIMULATED_PORTABILITY_COMPLETED' else 4
        elif args.command == 'verify-perturbation':
            from fms.validation.perturbations import verify_execution
            bundle=_read_object(args.bundle, 'bundle')
            if type(bundle) is not dict:raise ValueError('perturbation bundle must be a JSON object')
            if type(bundle.get('instance')) is not dict:raise ValueError('perturbation bundle requires an instance object')
            result=verify_execution(Instance.model_validate(bundle['instance']),bundle)
            print(json.dumps(result,indent=2))
            return 0 if result['executable'] else 4
        elif args.command == "simulate":
            from fms.simulation import replay, dispatch
            from fms.visualization.metrics import metrics
            from fms.visualization.gantt import gantt
            if args.max_events < 0: raise ValueError("max-events must be nonnegative")
            instance = load_instance(args.instance)
            if args.strategy is not None:
                if args.plan is None:raise ValueError('--strategy requires --plan')
                if args.replan or args.repair or args.checkpoint:raise ValueError('--strategy cannot be combined with --replan, --repair or --checkpoint')
                if args.mode != 'replay':raise ValueError('--strategy requires --mode replay')
                from fms.simulation.strategies import run_strategy
                from fms.simulation.portability import export_run
                config=_config_file(args.perturbations, 'perturbations') if args.perturbations else {}
                if type(config) is not dict:raise ValueError('perturbations must be a configuration object')
                raw_plan=_read_object(args.plan, 'plan')
                result=run_strategy(instance, raw_plan, config, args.strategy, max_seconds=args.routing_seconds, max_events=args.max_events, code_snapshot=build_snapshot())
                output = claim_output(args.out)
                export_run(result, output, instance=instance)
                print(json.dumps(dict(status=result['status'],executable=result.get('executable',False),strategy=args.strategy,out=str(args.out)),indent=2))
                return 0 if result.get('executable') else 4
            if args.plan is not None and (args.perturbations or args.checkpoint or args.replan):
                if args.replan:raise ValueError('--plan with --replan is unsupported: replanning over a supplied plan is not implemented')
                if args.checkpoint:raise ValueError('--plan cannot resume a checkpoint')
                from fms.simulation.plan_execution import run_plan
                from fms.simulation.portability import export_run
                config=_config_file(args.perturbations, 'perturbations')
                if type(config) is not dict:raise ValueError('perturbations must be a configuration object')
                raw_plan=_read_object(args.plan, 'plan')
                result=run_plan(instance, raw_plan, config, max_events=args.max_events)
                output = claim_output(args.out)
                export_run(result, output, instance=instance)
                print(json.dumps(dict(status=result['status'],executable=result['executable'],out=str(args.out)),indent=2))
                return 0 if result['executable'] else 4
            if args.perturbations or args.checkpoint or args.replan:
                if not args.replan:raise ValueError('perturbed control requires explicit --replan')
                if args.plan is not None:raise ValueError('residual policy builds intents from physical state; --plan is only for exact nominal replay')
                if args.checkpoint and args.perturbations:raise ValueError('checkpoint contains its immutable perturbation scenario')
                from fms.simulation.controller import run
                from fms.simulation.portability import export_run
                config=_config_file(args.perturbations, 'perturbations') if args.perturbations else {}
                if type(config) is not dict:raise ValueError('perturbations must be a configuration object')
                checkpoint=_read_object(args.checkpoint, 'checkpoint') if args.checkpoint else None
                if args.checkpoint and type(checkpoint) is not dict:raise ValueError('checkpoint must be a JSON object')
                output = claim_output(args.out)
                options = dict(max_seconds=args.routing_seconds, max_events=args.max_events,
                               code_snapshot=build_snapshot())
                result = run(instance, config, checkpoint=checkpoint, repair=args.repair,
                             on_checkpoint=output.checkpoint, **options)
                export_run(result, output, instance=instance)
                if checkpoint is None:
                    nominal_output = claim_output(args.out/'nominal')
                    nominal = run(instance, {}, on_checkpoint=nominal_output.checkpoint, **options)
                    export_run(nominal, nominal_output, instance=instance)
                    result['nominal_comparison']=dict(nominal_status=nominal['status'],actual_status=result['status'],nominal_metrics=nominal.get('metrics'),actual_metrics=result.get('metrics'))
                    atomic_json(args.out/'receipt.json', result, compact=True)
                print(json.dumps(dict(status=result['status'],executable=result.get('executable',False),out=str(args.out)),indent=2))
                return 0 if result.get('executable') else 4
            if args.mode == "replay" and args.plan is None: raise ValueError("replay requires --plan")
            if args.mode == "policy" and args.plan is not None: raise ValueError("policy does not consume a plan")
            raw_plan=_read_object(args.plan, 'plan') if args.plan is not None else None
            output = claim_output(args.out)
            if raw_plan is not None and raw_plan.get('model_profile')=='FLEET_SPATIAL':
                from fms.simulation.spacetime_replay import verify_bundle
                bundle=verify_bundle(instance,raw_plan,code_snapshot=build_snapshot(),max_events=args.max_events)
                publish_spatial(instance, raw_plan, bundle, output, replay_report=True)
                print(json.dumps(bundle['report'],indent=2))
                return 0 if bundle['report']['executable'] else 4
            kw = dict(code_snapshot=build_snapshot(), max_events=args.max_events)
            trace = replay(instance, raw_plan, **kw) if args.mode == "replay" else dispatch(instance, **kw)
            atomic_json(args.out / "trace.json", trace.model_dump())
            atomic_json(args.out / "metrics.json", metrics(trace))
            result = dict(status=trace.status, diagnostics=trace.diagnostics, geometry_validated=False, trace=str(args.out / "trace.json"))
            atomic_json(args.out / "replay_report.json", result)
            (args.out / "gantt.svg").write_text(gantt(trace))
            print(json.dumps(result, indent=2))
            return 0 if trace.status == "COMPLETED" else 4
        elif args.command == "solve":
            from fms.scheduling.fleet_model import solve as solve_fleet
            from fms.scheduling.handling_model import solve as solve_handling
            from fms.scheduling.model_builder import solve
            budget = _budget_request(args)
            data_identity = data_project_snapshot(args.root.resolve())
            instance = load_instance(args.instance)
            if budget is not None:
                from fms.routing import budget_selection
                budget = budget_selection.select(args.budget_seconds, args.decision, instance)
                if args.decision == 'bound':
                    return _budget_bound_only(budget, instance, args.out)
                if instance.layout.source_dock_id is None or instance.layout.sink_dock_id is None:
                    raise ValueError(f'--budget-seconds with --decision {args.decision} needs a spatial instance '
                                     '(layout.source_dock_id and layout.sink_dock_id); use --decision bound')
                plan_stage = budget_selection.stage(budget, budget_selection.PLAN_STAGE)
                args.profile, args.portfolio_strategy = plan_stage['profile'], plan_stage['portfolio_strategy']
                args.routing_seconds, args.max_iterations = plan_stage['nominal_seconds'], plan_stage['max_iterations']
            if args.profile == 'auto':args.profile=instance.default_solver_profile
            _warn_legacy_profile(args.profile)
            from math import isfinite
            if not isfinite(args.bound_seconds) or args.bound_seconds < 0:
                raise ValueError('bound-seconds must be finite and nonnegative')
            _within_cap('bound-seconds', args.bound_seconds, instance)
            if args.profile != 'spatial-parallel' and args.retiming_only:
                raise ValueError('retiming-only applies to spatial-parallel')
            from fms.layout.config import BUDGETED_SPATIAL_PROFILES
            if args.profile not in BUDGETED_SPATIAL_PROFILES and args.bound_seconds:
                raise ValueError('bound-seconds requires a budgeted spatial planner')
            if args.profile not in {'spatial-missions', 'spatial-portfolio'} and args.warm_start:
                raise ValueError('warm-start applies to spatial-missions and spatial-portfolio')
            if args.portfolio_strategy and args.profile != 'spatial-portfolio':
                raise ValueError('portfolio-strategy applies to spatial-portfolio')
            if args.max_iterations is not None and args.profile not in ITERATIVE_SPATIAL_PROFILES:
                raise ValueError(f'max-iterations applies to {", ".join(sorted(ITERATIVE_SPATIAL_PROFILES))}, '
                                 f'not to {args.profile}')
            if args.stage_profile and not args.profile.startswith('spatial-'):
                raise ValueError(f'stage-profile applies to spatial profiles (spatial-*), not to {args.profile}')
            iterations = {} if args.max_iterations is None else dict(max_iterations=args.max_iterations)
            if args.profile.startswith('spatial-'):
                from fms.routing.spacetime_model import solve as solve_reference
                from fms.routing.decomposed import solve as solve_decomposed
                from fms.simulation.spacetime_replay import verify_bundle
                if args.routing_seconds is not None and (not isfinite(args.routing_seconds) or args.routing_seconds < 0):
                    raise ValueError('routing-seconds must be finite and nonnegative')
                if args.max_iterations is not None and args.max_iterations < 1:
                    raise ValueError('max-iterations must be positive')
                if args.graphs and args.profile != 'spatial-reference':
                    raise ValueError('--graphs applies to spatial-reference')
                graphs = _read_object(args.graphs, 'graphs') if args.graphs else None
                warm_start = _read_object(args.warm_start, 'warm-start plan') if args.warm_start else None
                output = claim_output(args.out)
                from fms.routing import stage_profile
                with stage_profile.session(args.stage_profile) as profiler:
                    with stage_profile.stage('search'):
                        if args.profile == 'spatial-reference':
                            plan=solve_reference(instance,root=args.root,graphs=graphs,max_build_seconds=args.routing_seconds)
                        elif args.profile == 'spatial-parallel':
                            from fms.routing.parallel import solve as solve_parallel
                            plan = solve_parallel(
                                instance, root=args.root, max_seconds=args.routing_seconds,
                                **iterations, neighborhoods=not args.retiming_only,
                            )
                        elif args.profile == 'spatial-missions':
                            from fms.routing.parallel_missions import solve as solve_missions
                            plan = solve_missions(
                                instance, root=args.root, max_seconds=args.routing_seconds,
                                **iterations, warm_start=warm_start,
                                on_incumbent=lambda plan: atomic_json(args.out / 'incumbent.json', plan.model_dump(mode='json')),
                                on_mission_incumbent=lambda plan: atomic_json(
                                    args.out / 'mission_incumbent.json', plan.model_dump(mode='json')),
                            )
                        elif args.profile == 'spatial-portfolio':
                            from fms.routing.portfolio import solve as solve_portfolio
                            plan = solve_portfolio(
                                instance, root=args.root, max_seconds=args.routing_seconds,
                                **iterations, warm_start=warm_start,
                                policy=args.portfolio_strategy or 'portfolio',
                                on_incumbent=lambda plan: atomic_json(args.out / 'incumbent.json', plan.model_dump(mode='json')),
                            )
                        else:
                            plan=solve_decomposed(instance,root=args.root,max_seconds=args.routing_seconds,**iterations)
                    with stage_profile.stage('publication'):
                        executable=False
                        plan_path = args.out / 'unvalidated_plan.json'
                        published = plan.model_dump()
                        if plan.status in {'OPTIMAL','FEASIBLE'}:
                            with stage_profile.stage('validation'):
                                bundle=verify_bundle(instance,plan)
                            executable=bundle['report']['executable']
                            if executable:
                                # plan.json is only the validated plan, carrying the validator's
                                # attestation; the attestation lies outside plan_hash.
                                from fms.validation.spacetime import plan_digest
                                published = SpatialSolution.model_validate({
                                    **published, 'execution_profile': bundle['report']['execution_profile'],
                                    'validation_report': dict(valid=True, executable=True, scope='FLEET_SPATIAL', violations=[],
                                                              piece_states=published['validation_report']['piece_states']),
                                }).model_dump()
                                if plan_digest(published) != bundle['report']['plan_hash']:
                                    raise RuntimeError('promoted plan identity differs from the validated plan')
                                plan_path = args.out / 'plan.json'
                            atomic_json(plan_path, published)
                            publish_spatial(instance, published, bundle, output)
                        else:
                            atomic_json(plan_path, published)
                    portfolio_profile = args.profile == 'spatial-portfolio'
                    solver_failures = [row for row in plan.metadata.get('search_attempts', [])
                                       if row.get('status') == 'SOLVER_FAILURE'] if portfolio_profile else []
                    if args.profile in BUDGETED_SPATIAL_PROFILES:
                        with stage_profile.stage('bound'):
                            from fms.routing.parallel_bounds import analytic_bound, gap_against_validated_makespan, relaxation_bound
                            from fms.orchestration.solver_budget import RecoverableSolverError, recoverable_solver_errors
                            bound_failure = None
                            try:
                                with recoverable_solver_errors(enabled=portfolio_profile) as scope:
                                    bound = (relaxation_bound(instance, root=args.root, max_seconds=args.bound_seconds,
                                                              code_snapshot=plan.code_snapshot) if args.bound_seconds
                                             else analytic_bound(instance, code_snapshot=plan.code_snapshot))
                            except RecoverableSolverError as exc:
                                if exc.scope is not scope:
                                    raise
                                bound = None
                                bound_failure = {**exc.diagnostic(), 'stage': 'makespan_relaxation'}
                                solver_failures.append(bound_failure)
                            gap = (gap_against_validated_makespan(instance, bound, plan.objective)
                                   if executable and bound is not None else None)
                            certificate = {
                                'lower_bound': bound, 'gap': gap,
                                'plan_hash': bundle['report']['plan_hash'] if executable else None,
                            }
                            if bound_failure is not None:
                                certificate['solver_failure'] = bound_failure
                            atomic_json(args.out / 'makespan_certificate.json', certificate)
                            bound_info = dict(best_bound=(bound or {}).get('lower_bound_ticks'), gap=(gap or {}).get('gap'),
                                              bound_method=(bound or {}).get('method'), bound_source='makespan_certificate.json')
                    else:
                        bound_info = dict(best_bound=plan.best_bound, gap=plan.gap,
                                          bound_method=plan.metadata.get('bound_kind') or plan.method, bound_source='plan')
                if profiler is not None:
                    # Telemetry outside plan_hash; written only with --stage-profile.
                    metrics_path = args.out / 'metrics.json'
                    published_metrics = (json.loads(metrics_path.read_text()) if metrics_path.exists()
                                         else dict(schema_version='1'))
                    atomic_json(metrics_path, {**published_metrics, 'stage_profile': profiler.result()})
                result = dict(status=plan.status, objective=plan.objective, **bound_info,
                              movement_objective=plan.movement_objective, profile=plan.model_profile,
                              method=plan.method, winning_stage=plan.metadata.get('winning_stage'),
                              cp_sat_invoked=plan.metadata.get('cp_sat_invoked'), solver_invoked=plan.solver_invoked,
                              executable=executable, plan=str(plan_path))
                if portfolio_profile and solver_failures:
                    result.update(stop_reason=plan.metadata['stop_reason'], solver_failures=solver_failures)
                result['code_snapshot'] = plan.code_snapshot
                result['data_project_snapshot'] = data_identity
                if budget is not None:
                    from fms.routing import budget_selection
                    budget_selection.record_plan(
                        budget, status=plan.status, objective=plan.objective, executable=executable,
                        plan_hash=bundle['report']['plan_hash'] if executable else None,
                        used_units=plan.metadata.get('budget_used_units'),
                        limit_units=plan.metadata.get('budget_limit_units'))
                    budget_selection.record_analytic(budget, bound)
                    result['budget_selection'] = _budget_publish(budget, instance, args.out)
                print(json.dumps(result, indent=2))
                return 0 if executable else 5 if plan.status=='MODEL_INVALID' else 4
            if (args.out/'.fms-run').exists():
                raise ValueError('output belongs to a previous run; choose a fresh --out')
            selected_solve = solve_fleet if args.profile == "fleet" else solve_handling if args.profile == "handling" else solve
            selected_verify = verify_fleet if args.profile == "fleet" else verify_handling if args.profile == "handling" else verify
            plan = selected_solve(instance, root=args.root)
            if plan.status in {"OPTIMAL", "FEASIBLE"}:
                report = selected_verify(instance, plan)
                plan.validation_report = report
                if not report["valid"]:
                    atomic_json(args.out / "plan.json", plan.model_dump())
                    print(json.dumps(report, indent=2))
                    return 4
            atomic_json(args.out / "plan.json", plan.model_dump())
            result = {"status": plan.status, "objective": plan.objective, "best_bound": plan.best_bound,
                      "profile": plan.model_profile, "executable": False, "plan": str(args.out / "plan.json")}
            result['code_snapshot'] = plan.code_snapshot
            result['data_project_snapshot'] = data_identity
            print(json.dumps(result, indent=2))
            return 0 if plan.status in {"OPTIMAL", "FEASIBLE"} else 5 if plan.status == "MODEL_INVALID" else 4
        elif args.command == "verify":
            raw = _read_object(args.plan, 'plan')
            selected_verify = verify_fleet if raw.get("model_profile") == "FLEET_TEMPORAL" else verify_handling if raw.get("model_profile") == "HANDLING_ABSTRACT_TRANSPORT" else verify
            if raw.get('model_profile') == 'FLEET_SPATIAL':
                from fms.validation.spacetime import verify as selected_verify
            report = selected_verify(load_instance(args.instance), raw)
            print(json.dumps(report, indent=2))
            return 0 if report["valid"] else 4
        elif args.command == "bound-certificate":
            return _bound_certificate(args)
        elif args.command == "verify-bound":
            return _verify_bound(args)
        elif args.command == "certify-missions":
            from fms.routing.mission_bounds import gap_against_exact_mission_plan, ordered_mission_bound
            instance = load_instance(args.instance)
            _within_cap('solver-seconds', args.solver_seconds, instance)
            plan = _read_object(args.plan, 'plan')
            code_snapshot = build_snapshot()
            certify, compare = ordered_mission_bound, gap_against_exact_mission_plan
            if args.bound_profile == "closed-docks":
                from fms.routing.mission_dock_bounds import closed_dock_bound, gap_against_exact_closed_dock_plan
                certify, compare = closed_dock_bound, gap_against_exact_closed_dock_plan
            bound = certify(instance, root=args.root, max_seconds=args.solver_seconds, code_snapshot=code_snapshot)
            comparison = compare(instance, bound, plan)
            atomic_json(args.out, dict(lower_bound=bound, comparison=comparison))
            result = dict(status=comparison['status'], scope=comparison['scope'],
                          lower_bound_ticks=comparison['lower_bound_ticks'], gap=comparison['gap'],
                          certificate=str(args.out))
            print(json.dumps(result, indent=2))
            return 0 if comparison['gap'] is not None else 4
        elif args.command == "snapshot":
            data_root = args.root.resolve()
            data_identity = data_project_snapshot(data_root)
            project_identity = snapshot(data_root) if (data_root/'src/fms').is_dir() and (data_root/'pyproject.toml').is_file() else data_identity
            result = {"snapshot": project_identity, "code_snapshot": build_snapshot(), "data_project_snapshot": data_identity}
        elif args.command == "export-schemas":
            from fms.domain.trace import SimulationTrace
            from fms.domain.spatial import SpatialSegment, Trajectories
            for model in [SpatialSegment, Trajectories, SpatialSolution, SimulationTrace, Instance, Solution, HandlingSolution, FleetSolution, TaskSpec, Decision, ExecutionReport, ReviewReport, Budget]:
                atomic_json(args.out / f"{model.__name__}.v1.json", model.model_json_schema())
            result = {"schemas": str(args.out), "schema_version": "1"}
        elif args.command == "orchestrate":
            budget = Budget.model_validate(_config_file(args.config, 'configuration'))
            supervisor = Supervisor(args.root, budget)
            supervisor.initialize()
            if args.runtime_cycle:
                from fms.orchestration.runtime_cycle import run_cycle
                result = run_cycle(supervisor, args.task_id, args.runtime_cycle, resume=args.resume,
                    interrupt_after_review=args.interrupt_after_review, timeout=args.provider_timeout)
                print(json.dumps(result, indent=2))
                return 0 if result["status"]=="REAL_CYCLE_VERIFIED" else 4
            else:
                result = supervisor.resume() if args.resume else supervisor.status()
        elif args.command == "status":
            result = supervisor.inspect()
        else:
            if args.evidence:
                supervisor.register_final_evidence(args.evidence)
            result = supervisor.acceptance()
            atomic_json(args.out / "acceptance.json", result)
            print(json.dumps(result, indent=2))
            return 0 if result["completed"] else 3
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError, KeyError, yaml.YAMLError) as exc:
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
