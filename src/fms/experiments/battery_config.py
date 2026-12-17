"""P14-T01a: campaign configuration over the frozen P14 battery (not the P8 benchmark config)."""
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Optional

from pydantic import Field, model_validator

from fms.domain.schemas import StrictModel
from fms.domain.structured_input import read_document

# Identifiers become file names (run_id = <stem>__<method_id>__s<seed>): no separators, no traversal.
SafeId = Annotated[str, Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]*$', max_length=80)]
RelPath = Annotated[str, Field(min_length=1)]
Seed = Annotated[int, Field(ge=0, le=2147483647)]
PROFILES = ('auto', 'spatial-decomposed', 'spatial-parallel', 'spatial-missions', 'spatial-portfolio')


def _relative(path, label):
    pure = PurePosixPath(path)
    if pure.is_absolute() or '..' in pure.parts or '\\' in path:
        raise ValueError(f'{label} must be a relative path inside ROOT: {path!r}')


class MethodSpec(StrictModel):
    id: SafeId
    profile: Literal['auto', 'spatial-decomposed', 'spatial-parallel', 'spatial-missions', 'spatial-portfolio']
    portfolio_strategy: Optional[Literal['portfolio', 'arm_repair', 'missions_first']] = None
    routing_seconds: Optional[Annotated[float, Field(gt=0, allow_inf_nan=False)]] = None
    max_iterations: Optional[Annotated[int, Field(ge=1)]] = None

    @model_validator(mode='after')
    def strategy_needs_portfolio(self):
        if self.portfolio_strategy is not None and self.profile != 'spatial-portfolio':
            raise ValueError(f'method {self.id}: portfolio_strategy applies only to spatial-portfolio')
        return self


class ExperimentConfig(StrictModel):
    schema_version: Literal['1']
    experiment_id: SafeId
    battery: RelPath
    instances: Optional[Annotated[list[RelPath], Field(min_length=1)]] = None
    methods: Annotated[list[MethodSpec], Field(min_length=1)]
    seeds: Annotated[list[Seed], Field(min_length=1)]
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)]

    @model_validator(mode='after')
    def unique_and_relative(self):
        _relative(self.battery, 'battery')
        if self.instances is not None:
            for path in self.instances:
                _relative(path, 'instance')
            if len(self.instances) != len(set(self.instances)):
                raise ValueError('duplicate instance path')
        ids = [m.id for m in self.methods]
        if len(ids) != len(set(ids)):
            raise ValueError('duplicate method id')
        if len(self.seeds) != len(set(self.seeds)):
            raise ValueError('duplicate seed')
        return self


def load_experiment_config(path):
    path = Path(path)
    fmt = 'json' if path.suffix.lower() == '.json' else 'yaml'
    data = read_document(path, label='experiment configuration', fmt=fmt)
    if type(data) is not dict:
        raise ValueError(f'{path}: experiment configuration must be a mapping')
    return ExperimentConfig.model_validate(data)


def load_battery(path):
    """Frozen battery (format of experiments/p14_battery.yaml): battery_id and instances[{path, content_hash}]."""
    path = Path(path)
    data = read_document(path, label='battery', fmt='json' if path.suffix.lower() == '.json' else 'yaml')
    if type(data) is not dict or type(data.get('battery_id')) is not str or type(data.get('instances')) is not list:
        raise ValueError(f'{path}: battery needs battery_id and an instances list')
    entries = {}
    for entry in data['instances']:
        if (type(entry) is not dict or type(entry.get('path')) is not str
                or type(entry.get('content_hash')) is not str):
            raise ValueError(f'{path}: every battery instance needs path and content_hash')
        if entry['path'] in entries:
            raise ValueError(f'{path}: duplicate battery instance {entry["path"]}')
        entries[entry['path']] = entry['content_hash']
    return data['battery_id'], entries
