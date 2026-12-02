"""Strict experiment declarations; held-out membership is fixed before search."""
from typing import Annotated, Literal
from fms.domain.structured_input import read_document
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Identifier, Positive, Nonnegative
from fms.layout.candidates import LayoutCandidate


BUDGETED_SPATIAL_PROFILES = frozenset({'spatial-parallel', 'spatial-missions', 'spatial-portfolio'})


class Scenario(StrictModel):
    id: Identifier
    instance: Identifier


class EvaluatorConfig(StrictModel):
    profile: Literal['spatial-reference','spatial-decomposed','spatial-parallel','spatial-missions',
                     'spatial-portfolio']='spatial-reference'
    solver_seconds: Positive=2.0
    routing_seconds: Nonnegative=2.0
    max_iterations: Annotated[int,Field(ge=1)]=3
    workers: Annotated[int,Field(ge=1)]=1
    seed: Annotated[int,Field(ge=0,le=2147483647)]=0
    bound_seconds: Nonnegative=0.0

    @model_validator(mode='after')
    def bound_profile(self):
        if self.bound_seconds and self.profile not in BUDGETED_SPATIAL_PROFILES:
            raise ValueError('bound_seconds requires a budgeted spatial evaluator')
        return self


class RefinementConfig(StrictModel):
    """A second pass over at most this many surviving layout candidates."""
    max_finalists: Annotated[int, Field(ge=1)]
    routing_seconds: Positive
    solver_seconds: Positive
    max_iterations: Annotated[int, Field(ge=1)]=3


class SearchConfig(StrictModel):
    method: Literal['enumeration','local']='enumeration'
    max_evaluations: Annotated[int,Field(ge=1)]=100
    seed: Annotated[int,Field(ge=0)]=0
    start_candidate_id: str | None=None
    neighbor_count: Annotated[int,Field(ge=1)]=2
    refinement: RefinementConfig | None = None


class LayoutConfig(StrictModel):
    schema_version: Literal['1']='1'
    scenarios: Annotated[list[Scenario],Field(min_length=1)]
    design_scenario_ids: Annotated[list[Identifier],Field(min_length=1)]
    evaluation_scenario_ids: list[Identifier]
    candidates: Annotated[list[LayoutCandidate],Field(min_length=1)]
    search: SearchConfig=Field(default_factory=SearchConfig)
    evaluator: EvaluatorConfig=Field(default_factory=EvaluatorConfig)
    evaluation_evaluator: EvaluatorConfig | None = None

    @model_validator(mode='after')
    def partitions(self):
        ids=[s.id for s in self.scenarios];cids=[c.id for c in self.candidates]
        if len(ids)!=len(set(ids)) or len(cids)!=len(set(cids)):raise ValueError('duplicate scenario/candidate ID')
        design=self.design_scenario_ids;heldout=self.evaluation_scenario_ids
        if len(set(design))!=len(design) or len(set(heldout))!=len(heldout):raise ValueError('duplicate partition ID')
        if set(design)&set(heldout):raise ValueError('design and evaluation IDs must be disjoint')
        if set(design+heldout)!=set(ids):raise ValueError('scenario partitions must exactly cover scenarios')
        if self.search.start_candidate_id is not None and self.search.start_candidate_id not in cids:raise ValueError('unknown start candidate')
        if self.search.method=='enumeration' and self.search.max_evaluations<len(cids):raise ValueError('enumeration budget must cover every candidate')
        if self.evaluation_evaluator is not None:
            fields = ('profile', 'workers', 'seed')
            if any(getattr(self.evaluation_evaluator, field) != getattr(self.evaluator, field)
                   for field in fields):
                raise ValueError('held-out evaluation changes only the search budget')
        refinement = self.search.refinement
        if refinement is not None:
            if self.evaluator.profile not in BUDGETED_SPATIAL_PROFILES:
                raise ValueError('layout refinement requires a budgeted spatial evaluator')
            if (refinement.routing_seconds < self.evaluator.routing_seconds
                    or refinement.solver_seconds < self.evaluator.solver_seconds
                    or refinement.max_iterations < self.evaluator.max_iterations):
                raise ValueError('refinement must preserve or increase per-run limits')
        return self


def load_config(path):
    return LayoutConfig.model_validate(read_document(path, label="layout"))
