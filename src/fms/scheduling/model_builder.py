"""P1 CP-SAT processing reference. No arm/buffer/transport constraints claimed."""
from dataclasses import dataclass
import time
from pathlib import Path
import ortools
from ortools.sat.python import cp_model
from fms.domain.schemas import Instance
from fms.domain.solution import Solution
from fms.domain.units import ticks
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve

OMITTED = ['handling', 'finite_buffers', 'extended_machine_occupancy', 'vehicles', 'docks',
           'transport', 'spatial_collisions', 'final_sink_unload']


@dataclass
class BuiltModel:
    model: cp_model.CpModel
    starts: dict
    ends: dict
    choices: dict
    makespan: cp_model.IntVar
    converted: list


def _calendar_union(windows):
    merged = []
    for start, end in sorted((w.start, w.end) for w in windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def build_model(instance: Instance) -> BuiltModel:
    # Revalidate even a model_copy supplied by a programmatic caller.
    instance = Instance.model_validate(instance.model_dump())
    model = cp_model.CpModel()
    H, unit = instance.horizon, instance.time_unit.seconds_per_tick
    starts, ends, choices, converted = {}, {}, {}, []
    machine_intervals = {m.id: [] for m in instance.machines}
    for machine in instance.machines:
        for index, (start, end) in enumerate(_calendar_union(machine.calendar)):
            machine_intervals[machine.id].append(model.new_fixed_size_interval_var(start, end-start, f'calendar:{machine.id}:{index}'))
    for job in instance.jobs:
        previous = None
        release = ticks(job.release, unit)
        for op in job.operations:
            start = starts[op.id] = model.new_int_var(0, H, f's:{op.id}')
            end = ends[op.id] = model.new_int_var(0, H, f'e:{op.id}')
            model.add(start >= release)
            if previous is not None:
                model.add(start >= previous)
            previous = end
            presences, alternatives = [], []
            for alternative in op.alternatives:
                duration = ticks(alternative.duration, unit)
                presence = choices[op.id, alternative.machine_id] = model.new_bool_var(f'x:{op.id}:{alternative.machine_id}')
                interval = model.new_optional_interval_var(start, duration, end, presence, f'p:{op.id}:{alternative.machine_id}')
                machine_intervals[alternative.machine_id].append(interval)
                presences.append(presence)
                alternatives.append({'machine_id': alternative.machine_id, 'original_duration_seconds': alternative.duration, 'duration_ticks': duration})
            model.add_exactly_one(presences)
            converted.append({'job_id': job.id, 'operation_id': op.id, 'original_release_seconds': job.release,
                              'release_ticks': release, 'alternatives': alternatives})
    for intervals in machine_intervals.values():
        model.add_no_overlap(intervals)
    makespan = model.new_int_var(0, H, 'processing_makespan')
    model.add_max_equality(makespan, [ends[j.operations[-1].id] for j in instance.jobs])
    model.minimize(makespan)
    return BuiltModel(model, starts, ends, choices, makespan, converted)


def solve(instance: Instance, code_snapshot: str | None = None, *, root: Path | None = None) -> Solution:
    instance = Instance.model_validate(instance.model_dump())
    digest = code_snapshot or snapshot((root or Path.cwd()).resolve())
    start_build = time.perf_counter()
    diagnostics = []
    try:
        built = build_model(instance)
    except (OverflowError, TypeError, ValueError) as exc:
        # Binding range errors are invalid models, not infeasibility proofs.
        return Solution(instance_hash=instance.content_hash(), code_snapshot=digest, solver_version=ortools.__version__,
                        omitted_constraints=OMITTED, time_unit=instance.time_unit, horizon=instance.horizon, status='MODEL_INVALID',
                        objective=None, best_bound=None, gap=None, runtime=0.0, build_runtime=time.perf_counter()-start_build,
                        seeds=instance.seeds, workers=instance.solver_config.workers, solver_config=instance.solver_config,
                        assignments=[], actions=[], resource_reservations=[], terminal_states=[], converted_data=[],
                        model_statistics={}, diagnostics=[f'model_construction_error: {type(exc).__name__}: {exc}'], solver_invoked=False)
    build_runtime = time.perf_counter()-start_build
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = instance.solver_config.max_time_seconds
    solver.parameters.num_search_workers = instance.solver_config.workers
    solver.parameters.random_seed = instance.solver_config.random_seed
    validation_error = built.model.validate()
    if validation_error:
        diagnostics.append(f'model_validation: {validation_error}')
    outcome = budgeted_solve(solver,built.model,root=root)
    status_code = outcome.status
    if outcome.reason: diagnostics.append(outcome.reason)
    status = solver.status_name(status_code)
    incumbent = status_code in {cp_model.OPTIMAL, cp_model.FEASIBLE}
    actions, assignments, reservations, terminals = [], [], [], []
    if incumbent:
        for job in instance.jobs:
            for op in job.operations:
                machine_id = next(a.machine_id for a in op.alternatives if solver.boolean_value(built.choices[op.id, a.machine_id]))
                s, e = solver.value(built.starts[op.id]), solver.value(built.ends[op.id])
                action_id = f'process:{op.id}'
                actions.append({'id': action_id, 'job_id': job.id, 'operation_id': op.id, 'origin': machine_id,
                                'destination': machine_id, 'resources': [machine_id], 'start': s, 'end': e})
                assignments.append({'job_id': job.id, 'operation_id': op.id, 'machine_id': machine_id})
                reservations.append({'resource_id': machine_id, 'action_id': action_id, 'start': s, 'end': e})
            terminals.append({'job_id': job.id, 'last_operation_id': job.operations[-1].id,
                              'end': solver.value(built.ends[job.operations[-1].id])})
    objective = solver.value(built.makespan) if incumbent else None
    bound = solver.best_objective_bound if outcome.invoked and (incumbent or status == 'UNKNOWN') else None
    gap = max(0.0, objective-bound)/max(1, abs(objective)) if incumbent else None
    if status == 'INFEASIBLE':
        diagnostics.append('infeasible for PROCESSING_ONLY, supplied horizon, alternatives and calendars; not unrestricted physical infeasibility')
    if status == 'UNKNOWN':
        diagnostics.append('no incumbent within solver budget; not an infeasibility proof')
    return Solution(instance_hash=instance.content_hash(), code_snapshot=digest, solver_version=ortools.__version__,
                    omitted_constraints=OMITTED, time_unit=instance.time_unit, horizon=instance.horizon, status=status,
                    objective=objective, best_bound=bound, gap=gap, runtime=solver.wall_time if outcome.invoked else 0.0, build_runtime=build_runtime,
                    seeds=instance.seeds, workers=instance.solver_config.workers, solver_config=instance.solver_config,
                    assignments=assignments, actions=actions, resource_reservations=reservations, terminal_states=terminals,
                    converted_data=built.converted, model_statistics={'variables': len(built.model.proto.variables),
                    'constraints': len(built.model.proto.constraints), 'branches': solver.num_branches if outcome.invoked else 0,
                    'conflicts': solver.num_conflicts if outcome.invoked else 0}, diagnostics=diagnostics, solver_invoked=outcome.invoked, effective_solver_time_limit=outcome.allowance_seconds)
