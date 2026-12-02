"""Predeclared finite experiment suite and paired deterministic replicate seeds."""
from typing import Annotated, Literal
from fms.domain.structured_input import read_document
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier
from fms.layout.config import EvaluatorConfig
from fms.layout.candidates import LayoutCandidate
from fms.experiments.scenarios import ScenarioSpec


class BenchmarkConfig(StrictModel):
    schema_version: Literal['1']='1'
    scenarios: Annotated[list[ScenarioSpec],Field(min_length=2)]
    design_scenario_ids: Annotated[list[Identifier],Field(min_length=1)]
    evaluation_scenario_ids: Annotated[list[Identifier],Field(min_length=1)]
    candidates: Annotated[list[LayoutCandidate],Field(min_length=1)]
    evaluator: EvaluatorConfig=Field(default_factory=EvaluatorConfig)
    replicate_seeds: Annotated[list[Annotated[int,Field(ge=0,le=2147483647)]],Field(min_length=1)]=Field(default_factory=lambda:[0])
    methods: list[Literal['A','B','C','C_fixed_parking','local_advance','local_coordinated_arms']]=Field(default_factory=lambda:['A','B','C','C_fixed_parking','local_advance','local_coordinated_arms'])
    bootstrap_seed: Annotated[int,Field(ge=0)]=0
    bootstrap_samples: Annotated[int,Field(ge=2,le=100000)]=2000

    @model_validator(mode='after')
    def partitions(self):
        ids=[s.id for s in self.scenarios];design=self.design_scenario_ids;heldout=self.evaluation_scenario_ids
        if len(ids)!=len(set(ids)) or len({c.id for c in self.candidates})!=len(self.candidates):raise ValueError('duplicate scenario/candidate')
        if len(design)!=len(set(design)) or len(heldout)!=len(set(heldout)) or set(design)&set(heldout):raise ValueError('design/evaluation must be unique and disjoint')
        if set(design+heldout)!=set(ids):raise ValueError('partitions must cover scenarios')
        if len(self.replicate_seeds)!=len(set(self.replicate_seeds)):raise ValueError('duplicate replicate seed')
        if len(self.methods)!=len(set(self.methods)) or not {'A','B','C'}.issubset(self.methods):raise ValueError('unique A/B/C methods are mandatory')
        specs={s.id:s for s in self.scenarios}
        # Shared input template is allowed only with different declared demand.
        def identity(s):
            row=s.model_dump();row.pop('id');return row
        if any(identity(specs[d])==identity(specs[e]) for d in design for e in heldout):raise ValueError('design/evaluation declarations alias the same realization')
        return self


def load_config(path):
    return BenchmarkConfig.model_validate(read_document(path, label="experiments"))
