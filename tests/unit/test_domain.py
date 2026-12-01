from copy import deepcopy
from pathlib import Path
import pytest
import yaml
from pydantic import ValidationError
from fms.domain.schemas import Instance
from fms.domain.units import ticks, overlaps

ROOT = Path(__file__).resolve().parents[2]

@pytest.fixture
def data():
    return yaml.safe_load((ROOT / "instances/tiny/p0.yaml").read_text())


def test_valid_and_hash(data):
    instance = Instance.model_validate(data)
    assert instance.content_hash() == Instance.model_validate(deepcopy(data)).content_hash()


@pytest.mark.parametrize("change", [
    lambda d: d["jobs"].append(deepcopy(d["jobs"][0])),
    lambda d: d["jobs"][0]["operations"][0]["alternatives"][0].update(machine_id="missing"),
    lambda d: d["machines"][0].update(in_buffer="out1"),
    lambda d: d["buffers"][0].update(machine_id="missing"),
    lambda d: d["solver_config"].update(random_seed=1),
    lambda d: d["jobs"][0]["operations"][0]["alternatives"][0].update(duration=0.0),
    lambda d: d.update(horizon=True),
    lambda d: d.update(unknown_option=True),
    lambda d: d["vehicles"][0]["profile"].update(speed=float("nan")),
    lambda d: d["vehicles"][0].update(initial_position=[100.0, 1.0]),
])
def test_rejects_incoherent(data, change):
    change(data)
    with pytest.raises(ValidationError):
        Instance.model_validate(data)


@pytest.mark.parametrize("change", [
    lambda d: d["buffers"][0].update(capacity=0),
    lambda d: d["vehicles"][0].update(capacity=2),
    lambda d: d["arms"][0].update(capacity=2),
    lambda d: d["machines"][0].update(capacity=2),
    lambda d: d["buffers"][0].update(initial_jobs=["j1"]),
    lambda d: d["vehicles"][0].update(initial_load="j1"),
])
def test_unsupported(data, change):
    change(data)
    with pytest.raises(ValidationError, match="UNSUPPORTED_FEATURE"):
        Instance.model_validate(data)


def test_decimal_rounding_and_boundaries():
    assert ticks(0.3, 0.1) == 3
    assert ticks(0.31, 0.1) == 4
    assert ticks(0, 1) == 0
    assert not overlaps((0, 3), (3, 5))
    assert not overlaps((2, 2), (1, 3))
    assert overlaps((0, 4), (3, 5))
    with pytest.raises(ValueError):
        ticks("NaN", 1)
    with pytest.raises(ValueError):
        ticks(1, 0)


def test_exact_conservative_ceiling_independent_of_decimal_context():
    from decimal import localcontext
    # A1-001: a positive excess after digit 28 must not be rounded away.
    assert ticks('1.0000000000000000000000000001', '1') == 2
    with localcontext() as context:
        context.prec = 2
        assert ticks('100.0000000000000000000000000001', '1') == 101
        assert ticks('1', '0.9999999999999999999999999999') == 2
        assert ticks('0.3', '0.1') == 3
        assert ticks('0', '0.0000000000000000000000000001') == 0


def test_json_exponent_roundtrip_uses_json_numbers(data, tmp_path):
    import json
    from fms.domain.schemas import load_instance
    data['solver_config']['max_time_seconds'] = 1e-9
    data['jobs'][0]['release'] = 1e-7
    data['vehicles'][0]['profile']['margin'] = 2e-8
    expected = Instance.model_validate(data)
    encoded = json.dumps(data)
    assert '1e-09' in encoded
    path = tmp_path/'instance.json'
    path.write_text(encoded)
    assert load_instance(path) == expected
    upper = tmp_path/'instance.JSON'
    upper.write_text(encoded)
    assert load_instance(upper).content_hash() == expected.content_hash()


def test_yaml_loading_preserved(data, tmp_path):
    from fms.domain.schemas import load_instance
    for suffix in ['.yaml', '.yml']:
        path = tmp_path/f'instance{suffix}'
        path.write_text(yaml.safe_dump(data))
        assert load_instance(path) == Instance.model_validate(data)


@pytest.mark.parametrize('text', ['{instance_id: not_json}', '{"horizon": 10,}', '{"horizon":'])
def test_malformed_json_never_falls_back_to_yaml(text, tmp_path):
    import json
    from fms.domain.schemas import load_instance
    path = tmp_path/'invalid.json';path.write_text(text)
    with pytest.raises(json.JSONDecodeError):
        load_instance(path)


@pytest.mark.parametrize('text,match', [('{"horizon":NaN}', 'numeric constant'),
                                      ('{"horizon":Infinity}', 'numeric constant'),
                                      ('{"horizon":1,"horizon":2}', 'duplicate JSON member')])
def test_nonstandard_json_and_duplicate_members_rejected(text, match, tmp_path):
    from fms.domain.schemas import load_instance
    path=tmp_path/'invalid.json';path.write_text(text)
    with pytest.raises(ValueError, match=match):
        load_instance(path)


def test_unsupported_instance_file_format_rejected(data, tmp_path):
    import json
    from fms.domain.schemas import load_instance
    path=tmp_path/'instance.txt';path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='unsupported instance format'):
        load_instance(path)


@pytest.mark.parametrize('value', [True, False, 1.0, '1'])
def test_unit_dock_and_parking_capacity_require_actual_integer(value):
    from fms.domain.schemas import Dock, Parking
    for model in (Dock, Parking):
        with pytest.raises(ValidationError):
            model(id='unit',position=[1.0,1.0],radius=0.1,capacity=value)
        assert model(id='unit',position=[1.0,1.0],radius=0.1,capacity=1).capacity == 1
