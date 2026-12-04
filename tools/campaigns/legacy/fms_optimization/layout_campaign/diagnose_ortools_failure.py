"""Capture a failing legacy layout submodel and reproduce the library call."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import ortools
from ortools.sat.python import cp_model

import campaign
from fms.layout.config import EvaluatorConfig
from fms.layout.evaluator import evaluate
from fms.orchestration.snapshot import snapshot
from fms.orchestration.solver_budget import budgeted_solve
from fms.orchestration.state import atomic_json
from fms.routing import parallel_events


ATTEMPT = 'cell-refinement-toward_sink-missions'
ERROR = 'absl::container_internal::raw_hash_map<>::at'


def capture(manifest_path, out):
    manifest = campaign.checked_manifest(manifest_path)
    _, instance = campaign.read_input(manifest_path, manifest, spec := next(
        row for row in manifest['attempt_specs'] if row['id'] == ATTEMPT
    ))
    config = EvaluatorConfig.model_validate(spec['settings'])
    original = parallel_events.budgeted_solve
    try:
        def diagnose(solver, model, *, root=None):
            try:
                return original(solver, model, root=root)
            except IndexError as exc:
                if str(exc) != ERROR:
                    raise
                body = model.proto.SerializeToString(deterministic=True)
                parameters = solver.parameters.SerializeToString(deterministic=True)
                (out/'model.pb').write_bytes(body)
                (out/'parameters.pb').write_bytes(parameters)
                atomic_json(out/'capture.json', dict(
                    error=str(exc), error_class=type(exc).__name__, code_snapshot=snapshot(Path.cwd()),
                    OR_tools=ortools.__version__, origin=str(manifest_path), input_instance_hash=instance.content_hash(),
                    config=spec['settings'], model_sha256=sha256(body).hexdigest(),
                    parameters_sha256=sha256(parameters).hexdigest(), model_validation=model.validate(),
                    variables=len(model.proto.variables), constraints=len(model.proto.constraints),
                ))
                raise

        parallel_events.budgeted_solve = diagnose
        result = evaluate(instance, config, Path.cwd(), out/'cache')
    except IndexError as exc:
        if str(exc) != ERROR or not (out/'capture.json').exists():
            raise
    else:
        atomic_json(out/'no_failure.json', result)
        raise RuntimeError('expected legacy library failure did not occur')
    finally:
        parallel_events.budgeted_solve = original


def reproduce(out):
    metadata = json.loads((out/'capture.json').read_text())
    body = (out/'model.pb').read_bytes()
    settings = (out/'parameters.pb').read_bytes()
    if (sha256(body).hexdigest() != metadata['model_sha256']
            or sha256(settings).hexdigest() != metadata['parameters_sha256']
            or ortools.__version__ != metadata['OR_tools']):
        raise ValueError('saved CP submodel differs')
    model = cp_model.CpModel()
    model.proto.ParseFromString(body)
    solver = cp_model.CpSolver()
    solver.parameters.ParseFromString(settings)
    try:
        outcome = budgeted_solve(solver, model, root=Path.cwd())
    except IndexError as exc:
        if str(exc) != ERROR:
            raise
        atomic_json(out/'standalone.json', dict(model_sha256=metadata['model_sha256'],
                    reproduced=True, error=str(exc), validation=model.validate(), ortools=ortools.__version__))
        return
    atomic_json(out/'standalone.json', dict(model_sha256=metadata['model_sha256'], reproduced=False,
                solver_status=solver.status_name(outcome.status)))
    raise RuntimeError('standalone invocation did not reproduce')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--capture', type=Path)
    args = parser.parse_args()
    if args.capture:
        args.out.mkdir(parents=True, exist_ok=False)
        capture(args.capture, args.out)
    else:
        reproduce(args.out)
