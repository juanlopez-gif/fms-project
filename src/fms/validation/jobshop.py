"""Independent P1 checker. No OR-Tools or scheduling builder imports."""
from collections import Counter
from fractions import Fraction
from pydantic import ValidationError
from fms.domain.schemas import Instance
from fms.domain.solution import Solution


def _ceil(seconds, unit):
    value = Fraction(str(seconds)) / Fraction(str(unit))
    return -(-value.numerator // value.denominator)


def verify(instance: Instance, exported: dict | Solution) -> dict:
    violations = []
    def fail(code, detail, action=None, resource=None, timestamp=None):
        violations.append({'code': code, 'detail': detail, 'action_id': action,
                           'resource_id': resource, 'timestamp': timestamp})
    def result():
        return {'valid': not violations, 'executable': False, 'scope': 'PROCESSING_ONLY', 'violations': violations}
    try:
        plan = Solution.model_validate(exported.model_dump() if isinstance(exported, Solution) else exported)
    except (ValidationError, ValueError, TypeError) as exc:
        fail('SOLUTION_SCHEMA', str(exc))
        return result()
    if plan.instance_hash != instance.content_hash():
        fail('INSTANCE_HASH', 'plan refers to a different instance')
    if plan.horizon != instance.horizon or plan.time_unit != instance.time_unit:
        fail('TIME_METADATA', 'horizon or tick unit differs from instance')
    if plan.seeds != instance.seeds or plan.workers != instance.solver_config.workers or plan.solver_config != instance.solver_config:
        fail('SOLVER_METADATA', 'configuration or seeds differ from instance')
    required_omissions = {'handling', 'finite_buffers', 'extended_machine_occupancy', 'vehicles', 'docks',
                          'transport', 'spatial_collisions', 'final_sink_unload'}
    if set(plan.omitted_constraints) != required_omissions:
        fail('MODEL_SCOPE', 'processing relaxation omissions must be explicit')
    if plan.status not in {'OPTIMAL', 'FEASIBLE'}:
        fail('NO_INCUMBENT', f'{plan.status} is a solver result, not a schedule')
        return result()
    operations = {op.id: (job, op) for job in instance.jobs for op in job.operations}
    by_op = {}
    for action in plan.actions:
        by_op.setdefault(action.operation_id, []).append(action)
    if Counter(a.operation_id for a in plan.actions) != Counter(operations.keys()):
        fail('OPERATION_COVERAGE', 'every operation needs exactly one processing action')
    if len({a.id for a in plan.actions}) != len(plan.actions):
        fail('ACTION_ID', 'duplicate action identifiers')
    if Counter(a.operation_id for a in plan.assignments) != Counter(operations.keys()):
        fail('ASSIGNMENT_COVERAGE', 'every operation needs exactly one assignment')
    assignments = {a.operation_id: a for a in plan.assignments}
    machines = {m.id: m for m in instance.machines}
    intervals = {m.id: [] for m in instance.machines}
    converted = []
    for job in instance.jobs:
        release = _ceil(job.release, instance.time_unit.seconds_per_tick)
        previous = None
        for operation in job.operations:
            converted.append({'job_id': job.id, 'operation_id': operation.id, 'original_release_seconds': job.release,
                              'release_ticks': release, 'alternatives': [
                                  {'machine_id': a.machine_id, 'original_duration_seconds': a.duration,
                                   'duration_ticks': _ceil(a.duration, instance.time_unit.seconds_per_tick)} for a in operation.alternatives]})
            candidates = by_op.get(operation.id, [])
            if len(candidates) != 1:
                previous = None
                continue
            action = candidates[0]
            machine = action.resources[0]
            compatible = {a.machine_id: a.duration for a in operation.alternatives}
            assignment = assignments.get(operation.id)
            if action.job_id != job.id or action.origin != machine or action.destination != machine:
                fail('ACTION_LINK', 'job or origin/destination disagrees with selected operation/machine', action.id, machine, action.start)
            if assignment is None or (assignment.machine_id, assignment.job_id) != (machine, job.id):
                fail('ASSIGNMENT_LINK', 'assignment disagrees with action', action.id, machine, action.start)
            if machine not in compatible:
                fail('MACHINE_COMPATIBILITY', 'machine not an alternative', action.id, machine, action.start)
            elif action.end-action.start != _ceil(compatible[machine], instance.time_unit.seconds_per_tick):
                fail('DURATION', 'duration differs from selected alternative', action.id, machine, action.start)
            if action.end > instance.horizon or action.start < release:
                fail('TIME_WINDOW', 'release/horizon violated', action.id, machine, action.start)
            if previous is not None and previous.end > action.start:
                fail('PRECEDENCE', f'predecessor {previous.id} has not finished', action.id, machine, action.start)
            previous = action
            if machine in machines:
                for window in machines[machine].calendar:
                    if action.start < window.end and window.start < action.end:
                        fail('CALENDAR', 'processing intersects machine unavailability', action.id, machine, max(action.start, window.start))
                intervals[machine].append(action)
    if [c.model_dump() for c in plan.converted_data] != converted:
        fail('UNIT_CONVERSION', 'original/converted data inconsistent with instance')
    for machine, actions in intervals.items():
        ordered = sorted(actions, key=lambda a: (a.start, a.end, a.id))
        for left, right in zip(ordered, ordered[1:]):
            if right.start < left.end:
                fail('MACHINE_OVERLAP', f'overlap with {left.id}', right.id, machine, right.start)
    expected_reservations = Counter((a.resources[0], a.id, a.start, a.end) for a in plan.actions)
    actual_reservations = Counter((r.resource_id, r.action_id, r.start, r.end) for r in plan.resource_reservations)
    for difference,label in [(expected_reservations-actual_reservations,'missing expected'),(actual_reservations-expected_reservations,'unexpected or corrupted')]:
        for (resource,action,start,end),count in difference.items():
            fail('RESERVATION_LINK',f'{label} reservation [{start},{end}), count={count}',action,resource,start)

    terminals = Counter((t.job_id, t.last_operation_id, t.end) for t in plan.terminal_states)
    expected_terminals = Counter()
    for job in instance.jobs:
        actions = by_op.get(job.operations[-1].id, [])
        if len(actions) == 1:
            expected_terminals[job.id, job.operations[-1].id, actions[0].end] += 1
    for difference,label in [(expected_terminals-terminals,'missing expected'),(terminals-expected_terminals,'unexpected or corrupted')]:
        for (job,operation,end),count in difference.items():
            anchor=next((a for a in plan.actions if a.job_id==job and a.operation_id==operation),None)
            fail('TERMINAL_STATE',f'{label} terminal job={job}, operation={operation}, count={count}',anchor.id if anchor else operation,anchor.resources[0] if anchor else job,end)

    if plan.objective != max((a.end for a in plan.actions), default=0):
        fail('MAKESPAN', 'objective differs from final processing completion')
    return result()
