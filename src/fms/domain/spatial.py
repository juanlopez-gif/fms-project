"""Spatial evidence is separate from a temporal solver result."""
from typing import Literal
from pydantic import Field, model_validator
from fms.domain.schemas import StrictModel, Position, Identifier, Nonnegative

# Minimum translation length of the finite graph, in layout distance units.
MIN_EDGE_LENGTH = 1e-10


class SpatialSegment(StrictModel):
    vehicle_id: Identifier
    type: Literal['MOVE', 'EMPTY_MOVE', 'TURN', 'WAIT', 'SERVICE']
    start: Nonnegative
    end: Nonnegative
    start_position: Position
    end_position: Position
    start_yaw: float = Field(allow_inf_nan=False)
    end_yaw: float = Field(allow_inf_nan=False)
    action_id: str | None = None
    job_id: str | None = None
    loaded: bool

    @model_validator(mode='after')
    def ordered(self):
        if self.end < self.start:
            raise ValueError('segment end precedes start')
        return self

class Trajectories(StrictModel):
    schema_version: Literal['1'] = '1'
    segments: list[SpatialSegment]
    horizon: Nonnegative
    instance_hash: str
    code_snapshot: str
    plan_hash: str | None = None
    trace_hash: str | None = None
    graph_keys: dict[str, str] = Field(default_factory=dict)


def validate_graph_structure(graph, check=None):
    """Check explicit graph values before a planner interprets physical permissions."""
    from math import dist, isfinite

    if not isinstance(graph, dict) or graph.get('status') not in ('OK', 'BUDGET_EXHAUSTED', 'INVALID_GEOMETRY'):
        raise ValueError('vehicle graph requires a recognized status')
    diagnostics = graph.get('diagnostics', [])
    if not isinstance(diagnostics, (list, tuple)) or any(not isinstance(item, str) for item in diagnostics):
        raise ValueError('graph diagnostics must be a list of messages')
    if 'cache_key' in graph and not isinstance(graph['cache_key'], str):
        raise ValueError('graph cache_key must be a string')
    if graph['status'] != 'OK':
        return
    for field in ('nodes', 'edges', 'endpoints'):
        if not isinstance(graph.get(field), dict):
            raise ValueError(f'graph {field} must be an object')
    nodes = graph['nodes']
    for name, node in nodes.items():
        if check is not None:
            check()
        if not isinstance(name, str) or not name or not isinstance(node, dict):
            raise ValueError(f'invalid graph node {name!r}')
        point = node.get('position')
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or any(type(x) not in (int, float) or not isfinite(x) for x in point)):
            raise ValueError(f'graph node {name!r} requires two finite coordinates')
        if 'can_wait' in node and type(node['can_wait']) is not bool:
            raise ValueError(f'graph node {name!r} can_wait must be boolean')
    for origin, neighbors in graph['edges'].items():
        if check is not None:
            check()
        if origin not in nodes or not isinstance(neighbors, (list, tuple)):
            raise ValueError(f'graph edges from {origin!r} require a known node and a list')
        for neighbor in neighbors:
            if check is not None:
                check()
            if not isinstance(neighbor, str) or neighbor not in nodes:
                raise ValueError(f'graph edge from {origin!r} refers to unknown node {neighbor!r}')
            if dist(nodes[origin]['position'], nodes[neighbor]['position']) <= MIN_EDGE_LENGTH:
                raise ValueError(f'graph edge {origin!r} to {neighbor!r} below supported resolution')
    for name, target in graph['endpoints'].items():
        if check is not None:
            check()
        if not isinstance(name, str) or not name or not isinstance(target, str) or target not in nodes:
            raise ValueError(f'graph endpoint {name!r} must refer to a known node')

def validate_route_graph(graph, deadline):
    """Bound the validation of an operator-supplied graph by the route deadline."""
    from time import monotonic

    def check():
        if monotonic() >= deadline:
            raise TimeoutError('route graph validation deadline exhausted')

    validate_graph_structure(graph, check)
