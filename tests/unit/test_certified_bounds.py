"""P15-T07: certified relaxation lower bounds and their independent integer checker."""
import copy
import json
import re
from pathlib import Path

import pytest

from fms.cli import main
from fms.domain.schemas import load_instance
from fms.routing.certified_bounds import REQUIRED, BoundUnavailable, certificate
from fms.routing.graph import build_graph
from fms.validation import bound_certificate
from fms.validation.bound_certificate import verify_certificate
from fms.validation.spacetime_enumeration import enumerate_joint

ROOT = Path(__file__).resolve().parents[2]
ORACLE_INSTANCES = ("instances/tiny/p6_joint_d05.json", "instances/tiny/parallel_static_blocker_d05.json")
MUTATION_INSTANCES = ("instances/tiny/p6_joint_d05.json", "instances/demo/cell_d05.yaml")
UNSUPPORTED = "instances/tiny/p1_single.yaml"


def _load(relative):
    return load_instance(ROOT / relative)


def _floats(value):
    if isinstance(value, float):
        return 1
    if isinstance(value, dict):
        return sum(_floats(v) for v in value.values())
    if isinstance(value, list):
        return sum(_floats(v) for v in value)
    return 0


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


def _bump(document, path, delta):
    node = document
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] += delta


@pytest.mark.parametrize("relative", ORACLE_INSTANCES)
def test_bound_is_at_most_the_enumerated_optimum(relative):
    instance = _load(relative)
    oracle = enumerate_joint(instance, {v.id: build_graph(instance, v) for v in instance.vehicles}, max_seconds=10.)
    assert oracle["exhaustive"] and oracle["status"] == "OPTIMAL"
    cert = certificate(instance)
    assert 1 <= cert["lower_bound_ticks"] <= oracle["objective"]
    assert all(b["lower_bound_ticks"] <= oracle["objective"] for b in cert["bounds"])
    assert verify_certificate(instance, json.loads(json.dumps(cert))) == {"valid": True, "errors": []}


@pytest.mark.parametrize("relative", MUTATION_INSTANCES)
def test_checker_rejects_every_integer_mutation(relative):
    instance = _load(relative)
    base = json.loads(json.dumps(certificate(instance)))
    mutations = []
    for delta in (1, -1):
        c = copy.deepcopy(base); c["lower_bound_ticks"] += delta; mutations.append(c)
    for i, bound in enumerate(base["bounds"]):
        c = copy.deepcopy(base); c["bounds"][i]["lower_bound_ticks"] += 1; mutations.append(c)
        c = copy.deepcopy(base); c["bounds"][i]["relaxes"] = []; mutations.append(c)
        for path in _int_paths(bound["witness"]):
            for delta in (1, -1):
                c = copy.deepcopy(base); _bump(c["bounds"][i]["witness"], path, delta); mutations.append(c)
    c = copy.deepcopy(base); c["instance_hash"] = "0" * 64; mutations.append(c)
    for name in REQUIRED:
        c = copy.deepcopy(base); c["bounds"] = [b for b in c["bounds"] if b["name"] != name]; mutations.append(c)
    lower = [b["name"] for b in base["bounds"] if b["lower_bound_ticks"] < base["lower_bound_ticks"]]
    c = copy.deepcopy(base); c["bound_name"] = lower[0]; mutations.append(c)
    c = copy.deepcopy(base); c["bounds"].append(copy.deepcopy(c["bounds"][0])); mutations.append(c)
    assert len(mutations) > 20
    for mutated in mutations:
        report = verify_certificate(instance, mutated)
        assert report["valid"] is False and report["errors"], mutated


def test_checker_rejects_type_mutations_and_foreign_instance():
    instance = _load("instances/tiny/p6_joint_d05.json")
    base = json.loads(json.dumps(certificate(instance)))
    as_float = copy.deepcopy(base); as_float["lower_bound_ticks"] = float(base["lower_bound_ticks"])
    assert not verify_certificate(instance, as_float)["valid"]
    witness = base["bounds"][0]["witness"]["subsets"][0]
    assert witness["capacity"] == 1
    as_bool = copy.deepcopy(base); as_bool["bounds"][0]["witness"]["subsets"][0]["capacity"] = True
    assert not verify_certificate(instance, as_bool)["valid"]
    other = _load("instances/tiny/parallel_static_blocker_d05.json")
    assert not verify_certificate(other, base)["valid"]
    assert not verify_certificate(instance, [base])["valid"]


def test_certificate_is_integer_and_byte_deterministic(tmp_path):
    paths = [tmp_path / "a.json", tmp_path / "b.json"]
    for path in paths:
        assert main(["--root", str(ROOT), "bound-certificate", "--instance",
                     str(ROOT / "instances/demo/cell_d05.yaml"), "--out", str(path)]) == 0
    assert paths[0].read_bytes() == paths[1].read_bytes()
    text = paths[0].read_text()
    cert = json.loads(text)
    assert _floats(cert) == 0 and str(tmp_path) not in text
    assert cert["kind"] == "fms-lower-bound-certificate"
    assert cert["instance_hash"] == _load("instances/demo/cell_d05.yaml").content_hash()
    names = [b["name"] for b in cert["bounds"]]
    assert len(names) == len(set(names)) and set(REQUIRED) <= set(names)
    assert all(b["relaxes"] for b in cert["bounds"])
    assert cert["lower_bound_ticks"] == max(b["lower_bound_ticks"] for b in cert["bounds"])


def test_unsupported_instance_gives_no_certificate(tmp_path):
    instance = _load(UNSUPPORTED)
    assert instance.layout.source_dock_id is None
    with pytest.raises(BoundUnavailable):
        certificate(instance)
    out = tmp_path / "none.json"
    assert main(["--root", str(ROOT), "bound-certificate", "--instance", str(ROOT / UNSUPPORTED),
                 "--out", str(out)]) != 0
    assert not out.exists()
    assert not verify_certificate(instance, {"kind": "fms-lower-bound-certificate"})["valid"]


def test_checker_failure_prevents_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(bound_certificate, "verify_certificate",
                        lambda instance, cert: {"valid": False, "errors": ["forced failure"]})
    out = tmp_path / "rejected.json"
    assert main(["--root", str(ROOT), "bound-certificate", "--instance",
                 str(ROOT / "instances/tiny/p6_joint_d05.json"), "--out", str(out)]) != 0
    assert not out.exists() and not list(tmp_path.iterdir())


def test_verify_bound_prints_gap_naming_the_bound(tmp_path, capsys):
    out = tmp_path / "c.json"
    instance = str(ROOT / "instances/tiny/p6_joint_d05.json")
    assert main(["--root", str(ROOT), "bound-certificate", "--instance", instance, "--out", str(out)]) == 0
    capsys.readouterr()
    assert main(["--root", str(ROOT), "verify-bound", "--instance", instance, "--certificate", str(out),
                 "--makespan", "12"]) == 0
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    cert = json.loads(out.read_text())
    assert result["valid"] is True and result["bound_name"] == cert["bound_name"]
    gap = result["gap"]
    assert gap["bound_name"] == cert["bound_name"] and gap["makespan_ticks"] == 12
    assert gap["numerator"] == 12 - cert["lower_bound_ticks"] and gap["denominator"] == 12
    mutated = tmp_path / "m.json"
    cert["lower_bound_ticks"] -= 1
    mutated.write_text(json.dumps(cert))
    assert main(["--root", str(ROOT), "verify-bound", "--instance", instance, "--certificate", str(mutated)]) == 1
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result["valid"] is False and "gap" not in result


def test_checker_is_independent_of_solver_packages():
    source = (ROOT / "src/fms/validation/bound_certificate.py").read_text()
    assert not re.search(r"^\s*(from|import)\s+(ortools|fms\.routing|fms\.scheduling|fms\.orchestration)\b",
                         source, re.M)
