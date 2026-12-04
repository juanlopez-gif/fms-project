"""Inspect candidate protobufs and compare dock contacts with the archived threshold."""
import argparse
from collections import Counter
from pathlib import Path

from ortools.sat import cp_model_pb2

from fms.orchestration.state import atomic_json

from run import PREVIOUS, digest, verify_assignment
from dock_diagnosis import diagnose


def compare(probe, out):
    original = PREVIOUS/'run_expanded_c3_121'
    old_model = (original/'model.pb').read_bytes()
    new_model = (probe/'model.pb').read_bytes()
    old_response = (original/'response.pb').read_bytes()
    old_values = cp_model_pb2.CpSolverResponse.FromString(old_response).solution
    new_values = cp_model_pb2.CpSolverResponse.FromString((probe/'response.pb').read_bytes()).solution
    base = cp_model_pb2.CpModelProto.FromString(old_model)
    strengthened = cp_model_pb2.CpModelProto.FromString(new_model)
    extra = strengthened.constraints[len(base.constraints):]
    assert base.constraints == strengthened.constraints[:len(base.constraints)]
    assert base.variables == strengthened.variables
    assert list(strengthened.solution_hint.vars) == list(range(len(old_values)))
    assert list(strengthened.solution_hint.values) == list(old_values)
    violated = []
    for row in extra:
        if not all(old_values[i] if i >= 0 else 1-old_values[-i-1] for i in row.enforcement_literal):
            continue
        assert row.HasField('linear')
        indices = list(row.linear.vars)
        lhs = sum(old_values[i] * c for i, c in zip(indices, row.linear.coeffs, strict=True))
        if any(lo <= lhs <= hi for lo, hi in zip(row.linear.domain[::2], row.linear.domain[1::2], strict=True)):
            continue
        violated.append(dict(variables=[dict(name=base.variables[i].name, before=old_values[i], after=new_values[i])
                                       for i in indices], domain=list(row.linear.domain)))
    old_docks = diagnose('expanded', original/'response.pb')
    new_docks = diagnose('expanded', probe/'response.pb')
    changed = Counter(var.name.split(':', 1)[0] for var, old, new in
                      zip(base.variables, old_values, new_values, strict=True) if old != new)
    result = dict(previous_model_sha256=digest(old_model), strengthened_model_sha256=digest(new_model),
                  previous_response_sha256=digest(old_response), retained_constraints=len(base.constraints),
                  retained_variables=len(base.variables), added_constraints=len(extra),
                  contacts_before=old_docks, contacts_after=new_docks, hint_violations=violated,
                  changed_variables=changed.total(), changed_assignment_variables={key: changed[key] for key in
                      ('successor', 'arm', 'x', 'edge')}, verified_active_constraints=verify_assignment(new_model, new_values),
                  solver_seconds=0)
    atomic_json(out, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    compare(args.probe, args.out)
