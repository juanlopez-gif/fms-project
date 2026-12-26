"""P16-T00b: travel-aware certified lower bounds (job_chain_travel, machine_window_travel)."""
import copy
import json
from fractions import Fraction
from pathlib import Path

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.routing.certified_bounds import BoundUnavailable, _travel_ticks, certificate
from fms.routing.graph import build_graph
from fms.validation.bound_certificate import verify_certificate
from fms.validation.spacetime_enumeration import enumerate_joint
from fms.validation.spatial import TOL

ROOT = Path(__file__).resolve().parents[2]
NEW = {"job_chain_travel": "job_chain", "machine_window_travel": "machine_window"}
ORACLE_INSTANCES = ("instances/tiny/p6_joint_d05.json", "instances/tiny/parallel_static_blocker_d05.json")
STRICT = ("instances/demo/alvik_bottleneck.yaml", "instances/demo/cell_d05.yaml")
MUTATION_INSTANCES = ("instances/tiny/p6_joint_d05.json", "instances/demo/cell_d05.yaml")


def _load(relative):
    return load_instance(ROOT / relative)


def _bounds(cert):
    return {b["name"]: b for b in cert["bounds"]}


def _int_paths(value, path=()):
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        yield path
    elif isinstance(value, dict):
        for key in value:
            yield from _int_paths(value[key], path + (key,))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _int_paths(item, path + (index,))


def _node(document, path):
    for key in path[:-1]:
        document = document[key]
    return document


def _certified_instances():
    for path in sorted((ROOT / "instances/demo").glob("*")) + sorted((ROOT / "instances/tiny").glob("*")):
        try:
            instance = load_instance(path)
            yield path.relative_to(ROOT).as_posix(), instance, certificate(instance)
        except BoundUnavailable:
            continue
        except Exception:  # not an instance file (manifests, expected outputs)
            continue


def _modified(relative, change):
    """Instance rebuilt from its raw document after change(raw)."""
    instance = _load(relative)
    raw = instance.model_dump()
    change(raw)
    return Instance.model_validate(raw)


# (a) Soundness against exhaustive enumeration.
@pytest.mark.parametrize("relative", ORACLE_INSTANCES)
def test_new_bounds_are_at_most_the_enumerated_optimum(relative):
    instance = _load(relative)
    oracle = enumerate_joint(instance, {v.id: build_graph(instance, v) for v in instance.vehicles}, max_seconds=10.)
    assert oracle["exhaustive"] and oracle["status"] == "OPTIMAL"
    by = _bounds(certificate(instance))
    for name in NEW:
        assert by[name]["lower_bound_ticks"] <= oracle["objective"]


# (b) Travel strictly raises the job chain on the demo cells.
@pytest.mark.parametrize("relative", STRICT)
def test_job_chain_travel_is_strictly_larger_on_demo_cells(relative):
    by = _bounds(certificate(_load(relative)))
    assert by["job_chain_travel"]["lower_bound_ticks"] > by["job_chain"]["lower_bound_ticks"]


def test_alvik_bottleneck_bound_exceeds_the_p15_value():
    assert certificate(_load("instances/demo/alvik_bottleneck.yaml"))["lower_bound_ticks"] > 28


# (c) Exact travel ticks: the tolerance never removes a tick, and one more tick past k*speed*unit.
@pytest.mark.parametrize("speed,unit", [(Fraction(1), Fraction(1)), (Fraction(0.5), Fraction(0.1)),
                                        (Fraction(0.3), Fraction(0.25))])
@pytest.mark.parametrize("k", [1, 2, 3, 7])
def test_exact_travel_ticks(speed, unit, k):
    exact = k * speed * unit
    assert _travel_ticks((Fraction(0), Fraction(0)), (exact, Fraction(0)), speed, unit) == k
    assert _travel_ticks((Fraction(0), Fraction(0)), (Fraction(0), exact), speed, unit) == k
    assert _travel_ticks((Fraction(0), Fraction(0)), (exact + 10 * Fraction(TOL), Fraction(0)), speed, unit) == k + 1


def test_travel_within_tolerance_is_zero_never_one():
    one = Fraction(1)
    for d in (Fraction(0), Fraction(TOL) / 2, Fraction(TOL)):
        assert _travel_ticks((Fraction(0), Fraction(0)), (d, Fraction(0)), one, one) == 0


def test_same_dock_operations_add_no_travel():
    """Two consecutive operations on machines sharing one dock: the leg between them costs 0."""
    def same_dock(raw):
        dock = raw["machines"][0]["dock"]
        for machine in raw["machines"]:
            machine["dock"] = dock
    instance = _modified("instances/demo/cell_d05.yaml", same_dock)
    cert = certificate(instance)
    assert verify_certificate(instance, json.loads(json.dumps(cert)))["valid"]
    for name in NEW:
        legs = _bounds(cert)[name]["witness"]["travel"]
        assert all(leg["origin"] != leg["destination"] for leg in legs)


def test_fastest_compatible_vehicle_speed_is_used():
    base = _load("instances/demo/cell_d05.yaml")
    by_base = _bounds(certificate(base))

    def faster_one(raw):
        raw["vehicles"][0]["profile"]["speed"] *= 4
    faster = _modified("instances/demo/cell_d05.yaml", faster_one)
    cert = certificate(faster)
    assert verify_certificate(faster, json.loads(json.dumps(cert)))["valid"]
    by = _bounds(cert)
    assert by["job_chain_travel"]["lower_bound_ticks"] <= by_base["job_chain_travel"]["lower_bound_ticks"]


def test_non_binary_decimal_coordinates_use_the_validator_floats():
    def shift(raw):
        for dock in raw["docks"]:
            dock["position"] = [dock["position"][0] + 0.1, dock["position"][1] + 0.1]
        for body in raw["machines"] + raw["arms"] + raw["buffers"]:
            body["position"] = [body["position"][0] + 0.1, body["position"][1] + 0.1]
    instance = _modified("instances/demo/cell_d05.yaml", shift)
    cert = certificate(instance)
    assert verify_certificate(instance, json.loads(json.dumps(cert)))["valid"]


# (d) The checker rejects every +-1 mutation of the new witnesses, relaxes emptied, floats, duplicates.
@pytest.mark.parametrize("relative", MUTATION_INSTANCES)
def test_checker_rejects_mutations_of_new_witnesses(relative):
    instance = _load(relative)
    base = json.loads(json.dumps(certificate(instance)))
    assert verify_certificate(instance, base) == {"valid": True, "errors": []}
    for i, bound in enumerate(base["bounds"]):
        if bound["name"] not in NEW:
            continue
        assert bound["witness"]["travel"], "the travel table must not be empty on this instance"
        mutations = []
        c = copy.deepcopy(base); c["bounds"][i]["relaxes"] = []; mutations.append(c)
        c = copy.deepcopy(base); c["bounds"][i]["lower_bound_ticks"] += 1; mutations.append(c)
        c = copy.deepcopy(base); leg = c["bounds"][i]["witness"]["travel"][0]
        leg["travel_ticks"] = float(leg["travel_ticks"]); mutations.append(c)
        c = copy.deepcopy(base); c["bounds"].append(copy.deepcopy(bound)); mutations.append(c)
        for path in _int_paths(bound["witness"]):
            for delta in (1, -1):
                c = copy.deepcopy(base); _node(c["bounds"][i]["witness"], path)[path[-1]] += delta
                mutations.append(c)
        for c in mutations:
            assert verify_certificate(instance, c)["valid"] is False


# (e) Backward compatibility: a certificate without the new families still verifies.
@pytest.mark.parametrize("relative", MUTATION_INSTANCES + STRICT)
def test_certificate_without_new_families_is_still_valid(relative):
    instance = _load(relative)
    cert = json.loads(json.dumps(certificate(instance)))
    cert["bounds"] = [b for b in cert["bounds"] if b["name"] not in NEW]
    cert["lower_bound_ticks"] = max(b["lower_bound_ticks"] for b in cert["bounds"])
    cert["bound_name"] = next(b["name"] for b in cert["bounds"] if b["lower_bound_ticks"] == cert["lower_bound_ticks"])
    assert verify_certificate(instance, cert) == {"valid": True, "errors": []}


# (f) Monotonicity on every certified instance of instances/demo and instances/tiny.
def test_travel_families_dominate_their_zero_travel_versions_everywhere():
    seen = 0
    for relative, instance, cert in _certified_instances():
        by = _bounds(cert)
        for new, old in NEW.items():
            assert by[new]["lower_bound_ticks"] >= by[old]["lower_bound_ticks"], relative
            assert "travel time (MOVE counted as zero ticks)" not in by[new]["relaxes"]
        assert verify_certificate(instance, json.loads(json.dumps(cert)))["valid"], relative
        seen += 1
    assert seen >= 20
