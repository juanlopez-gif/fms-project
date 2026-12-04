"""Rebuild native threshold models in the frozen candidate and try exclusions."""

import json
from hashlib import sha256
from pathlib import Path

from ortools.sat import cp_model_pb2

from fms.domain.schemas import Instance
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.routing import mission_bounds, mission_dock_bounds, parallel_bounds
from fms.scheduling.handling_model import build_model

from reproduce_thresholds import (
    BASELINE, CLOSED, HERE, PHASE, archive, assignment, neutralize_floor, pairwise_closed_docks, solve,
)


CODE = "90136edd76fc44a016c427e79cc49f081e0a3de02c51da5b2479be3d0d9f9e22"


def build_native(case, instance, physically_valid_upper, c1_lower, inherited_prediction_floor):
    built = build_model(instance, fleet=True, spatial=True)
    parallel_bounds._add_transport_relaxation(instance, built, scope=parallel_bounds.EXACT_SCOPE)
    built.model.add(built.makespan >= inherited_prediction_floor)
    built.model.add(built.makespan <= physically_valid_upper)
    mission_bounds._add_ordered_missions(instance, built)
    built.model.clear_objective()
    built.model.add(built.makespan <= c1_lower)
    built.model.add(built.makespan >= c1_lower)
    components = mission_dock_bounds._add_closed_docks(instance, built)
    body = built.model.proto.SerializeToString(deterministic=True)
    expected_body = (CLOSED / f"run_{case}_c3_{c1_lower}/model.pb").read_bytes()
    assert body == expected_body, f"native C3 proof model drifted for {case}"
    return cp_model_pb2.CpModelProto.FromString(body), sha256(body).hexdigest(), components


def objective_to_ceiling(cp, floor, ceiling):
    ident = next(i for i, v in enumerate(cp.proto.variables) if v.name == "sink_makespan")
    x = cp.get_int_var_from_proto_index(ident)
    cp.clear_objective()
    if floor is not None:
        cp.add(x >= floor)
    cp.add(x <= ceiling)


def main():
    assert snapshot(Path.cwd()) == CODE
    evidence = PHASE / "evidence"
    cell_instance = json.loads((evidence / "baseline_cell_cold_missions/bundle.json").read_text())["instance"]
    expanded_instance = json.loads((evidence / "baseline_expanded_warm_missions/bundle.json").read_text())["instance"]
    out = {
        "port_identity_cell": build_native("cell", Instance.model_validate(cell_instance), 155, 92, 86)[1:],
        "port_identity_expanded": build_native("expanded", Instance.model_validate(expanded_instance), 271, 121, 121)[1:],
    }
    atomic_json(HERE / "tightening.json", out)
    cell_c1 = archive(BASELINE / "full_objective_cell")[0]
    neutralize_floor(cell_c1)

    def pairwise_ceiling(cp):
        objective_to_ceiling(cp, 92, 92)
        return pairwise_closed_docks(cp, cell_instance)

    out["cell_92_pairwise_threshold"] = solve("cell_c3_disj_92", cell_c1, 10.0, 1, 5, alternative=pairwise_ceiling)
    body = build_native("cell", Instance.model_validate(cell_instance), 155, 92, 86)[0]
    out["cell_92_frozen_native_threshold"] = solve("cell_c3_native_92", body, 5.0, 4, 1)
    atomic_json(HERE / "tightening.json", out)

    c1, _, target = archive(BASELINE / "full_objective_expanded")
    original_prior = neutralize_floor(c1)
    out["expanded_prior_neutralized"] = original_prior
    out["expanded_120_without_inherited_floor"] = solve(
        "expanded_c1_unseeded_120", c1, 18.0, 4, 1,
        alternative=lambda cp: objective_to_ceiling(cp, None, 120),
    )
    atomic_json(HERE / "tightening.json", out)
    if out["expanded_120_without_inherited_floor"]["status"] != "INFEASIBLE":
        previous = BASELINE / "extended_next_expanded"
        body, saved_response, proof_metadata = archive(previous)
        assert sha256((previous / "result.json").read_bytes()).hexdigest() == target["prior_proof_sha256"]
        assert proof_metadata["ceiling_ticks"] == 120 and proof_metadata["prior_lower_ticks"] == 119
        assert saved_response.status == cp_model_pb2.INFEASIBLE
        out["expanded_120_in_authenticated_chain"] = solve("expanded_c1_prior_120", body, 8.0, 4, 1)
        atomic_json(HERE / "tightening.json", out)
    # Preserve a direct feasibility check of the C3 assignment at 121.
    exp, response, _ = archive(CLOSED / "run_expanded_c3_121")
    out["expanded_C3_121_assignment"] = assignment(exp, response)
    atomic_json(HERE / "tightening.json", out)


if __name__ == "__main__":
    main()
