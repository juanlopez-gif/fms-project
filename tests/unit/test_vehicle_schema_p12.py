"""P-12 (P11-T15): comprobaciones intrínsecas de vehículo independientes de fleet_transport."""
import copy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from fms.domain.schemas import Instance

ROOT = Path(__file__).parents[2]


def _load(rel):
    return yaml.safe_load((ROOT / rel).read_text())


def _cell():
    data = _load("instances/demo/cell.yaml")
    assert data.get("fleet_transport") is None
    return data


def test_terminal_parking_unknown_rejected_without_fleet():
    data = _cell()
    data["vehicles"][0]["terminal_parking_id"] = "NOPE"
    with pytest.raises(ValidationError, match="unknown terminal parking"):
        Instance.model_validate(data)


def test_initial_location_ref_unknown_rejected_without_fleet():
    data = _cell()
    data["vehicles"][0]["initial_location_ref"] = {"kind": "parking", "id": "NOPE"}
    with pytest.raises(ValidationError, match="unknown initial_location_ref"):
        Instance.model_validate(data)


@pytest.mark.parametrize("pattern", [lambda c: c * 2, lambda c: c + [c[0]]])
def test_duplicate_load_class_rejected_without_fleet(pattern):
    data = _cell()
    vehicle = data["vehicles"][0]
    classes = vehicle.get("compatible_load_classes") or ["general"]
    vehicle["compatible_load_classes"] = pattern(list(classes))
    with pytest.raises(ValidationError, match="duplicate load class") as exc:
        Instance.model_validate(data)
    assert vehicle["id"] in str(exc.value)


def test_duplicate_load_class_rejected_with_fleet():
    data = _load("instances/tiny/p5_terminal.yaml")
    assert data.get("fleet_transport") is not None
    Instance.model_validate(copy.deepcopy(data))
    vehicle = next(v for v in data["vehicles"] if v.get("compatible_load_classes"))
    vehicle["compatible_load_classes"] = vehicle["compatible_load_classes"] * 2
    with pytest.raises(ValidationError, match="duplicate load class") as exc:
        Instance.model_validate(data)
    assert vehicle["id"] in str(exc.value)


def test_fleet_scoped_checks_not_applied_without_fleet():
    ambiguous = _cell()
    park = copy.deepcopy(next(p for p in ambiguous["parking_slots"] if p["id"] == "park0"))
    park["id"] = "park_dup"
    ambiguous["parking_slots"].append(park)
    Instance.model_validate(ambiguous)

    capacity = _cell()
    v0, v1 = capacity["vehicles"][0], capacity["vehicles"][1]
    v1["initial_position"] = list(v0["initial_position"])
    v1["initial_location_ref"] = dict(v0["initial_location_ref"])
    Instance.model_validate(capacity)


@pytest.mark.parametrize("name", ["cell", "expanded", "alvik_bottleneck"])
def test_demos_validate(name):
    Instance.model_validate(_load(f"instances/demo/{name}.yaml"))
