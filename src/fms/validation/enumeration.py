"""Exhaustive tiny oracle using explicit integer starts, independent of CP-SAT.

Every assignment and every start in the finite horizon is visited unless the
explicit node budget is exhausted. An exhausted search never proves optimality
or infeasibility. Cardinalities are not restricted by an example-size constant.
"""
from fractions import Fraction
from fms.domain.schemas import Instance


def enumerate_jobshop(instance: Instance, *, node_budget: int = 1_000_000) -> dict:
    if isinstance(node_budget, bool) or not isinstance(node_budget, int) or node_budget < 1:
        raise ValueError('node_budget must be a positive integer')
    unit = Fraction(str(instance.time_unit.seconds_per_tick))
    def ceiling(value):
        ratio = Fraction(str(value))/unit
        return (ratio.numerator+ratio.denominator-1)//ratio.denominator
    operations = []
    for job in instance.jobs:
        for index, operation in enumerate(job.operations):
            predecessor = job.operations[index-1].id if index else None
            operations.append((job, operation, predecessor))
    calendars = {m.id: [(c.start, c.end) for c in m.calendar] for m in instance.machines}
    chosen, busy = {}, {m.id: [] for m in instance.machines}
    best, witness, nodes, exhausted = None, None, 0, False

    def visit(index):
        nonlocal best, witness, nodes, exhausted
        if exhausted:
            return
        if index == len(operations):
            objective = max(row['end'] for row in chosen.values())
            if best is None or objective < best:
                best, witness = objective, [dict(row) for row in chosen.values()]
            return
        job, op, predecessor = operations[index]
        earliest = max(ceiling(job.release), chosen[predecessor]['end'] if predecessor else 0)
        for alternative in op.alternatives:
            duration = ceiling(alternative.duration)
            machine = alternative.machine_id
            for start in range(earliest, instance.horizon-duration+1):
                if nodes >= node_budget:
                    exhausted = True
                    return
                nodes += 1
                end = start+duration
                if any(start < b and a < end for a, b in calendars[machine]+busy[machine]):
                    continue
                chosen[op.id] = {'operation_id': op.id, 'job_id': job.id, 'machine_id': machine, 'start': start, 'end': end}
                busy[machine].append((start, end))
                visit(index+1)
                busy[machine].pop()
                del chosen[op.id]
                if exhausted:
                    return
    visit(0)
    return {'status': ('BUDGET_EXHAUSTED' if exhausted else 'OPTIMAL' if best is not None else 'INFEASIBLE'),
            'exhaustive': not exhausted, 'objective': best, 'witness': witness, 'nodes': nodes,
            'node_budget': node_budget, 'profile': 'PROCESSING_ONLY'}
