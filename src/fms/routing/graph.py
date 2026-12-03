"""Per-profile free-space lattice with exact, unsnapped endpoint connectors."""
import copy
import hashlib
import json
import math
from fractions import Fraction
import time
from fms.domain.spatial import MIN_EDGE_LENGTH
from fms.routing.geometry import segment_free, geometry_issues

_CACHE={}
_GRAPH_CACHE_VERSION = 'disk-lattice-v3'

def cache_key(instance, vehicle):
    """Identity of the static graph, excluding demand and time budgets.

    Ordered lists preserve lattice/connector insertion and traversal order.
    Geometry prechecks use solid and obstacle IDs for diagnostics and the
    terminal parking footprint. Keep profile, yaw and unit provenance on
    these graphs as they also feed the orientation-state model.
    """
    config = instance.spatial_config.model_dump(exclude={'max_search_seconds'})
    data = {
        'version': _GRAPH_CACHE_VERSION,
        'instance_schema_version': instance.schema_version,
        'layout': instance.layout.model_dump(),
        'obstacles': [obstacle.model_dump() for obstacle in instance.obstacles],
        'solids': [
            {'id': solid.id, 'position': solid.position, 'radius': solid.radius}
            for solid in [*instance.machines, *instance.arms, *instance.buffers]
        ],
        'docks': [dock.model_dump() for dock in instance.docks],
        'parking': [parking.model_dump() for parking in instance.parking_slots],
        'vehicle': vehicle.model_dump(exclude={
            'availability', 'initial_load', 'compatible_load_classes',
        }),
        'time_unit': instance.time_unit.model_dump(),
        'discretization': config,
    }
    encoded = json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()

def endpoint_positions(instance,vehicle):
    points={'initial:'+vehicle.id:list(vehicle.initial_position)}
    points.update({'dock:'+d.id:list(d.position) for d in instance.docks})
    points.update({'parking:'+p.id:list(p.position) for p in instance.parking_slots})
    return points

def build_graph(instance,vehicle,*,use_cache=True,deadline=None):
    """No-path is relative to this finite graph, never continuous infeasibility.

    max_nodes bounds lattice candidates before allocation, not problem size.
    An explicit budget failure may be retried with a finer/larger budget.
    """
    key=cache_key(instance,vehicle)
    deadline=time.monotonic()+instance.spatial_config.max_search_seconds if deadline is None else deadline
    result=dict(status='OK',cache_key=key,nodes={},edges={},endpoints={},blocked_endpoints=[],
                resolution=instance.spatial_config.resolution,connectivity=instance.spatial_config.connectivity,
                scope='finite free-space discretization; disk footprint',diagnostics=[])
    if time.monotonic()>=deadline:
        result.update(status='BUDGET_EXHAUSTED',diagnostics=['graph deadline exhausted']);return result
    if use_cache and key in _CACHE:return copy.deepcopy(_CACHE[key])
    issues=geometry_issues(instance,vehicle)
    if issues:result.update(status='INVALID_GEOMETRY',diagnostics=issues);return result
    cfg=instance.spatial_config;r=cfg.resolution
    # Use the same decimal units as physical travel times. Calculate counts
    # before allocation, including ratios beyond the range of binary floats.
    spacing = Fraction(str(r))
    nx = Fraction(str(instance.layout.width)) // spacing
    ny = Fraction(str(instance.layout.height)) // spacing
    if (nx+1)*(ny+1)>cfg.max_nodes:
        result.update(status='BUDGET_EXHAUSTED',diagnostics=['lattice candidate count exceeds max_nodes']);return result
    positions={};lattice={}
    def add(pos,endpoint=False):
        xy=tuple(pos)
        if xy in positions:return positions[xy]
        name='n'+str(len(positions));positions[xy]=name
        result['nodes'][name]=dict(position=list(pos),can_wait=cfg.allow_wait or endpoint)
        result['edges'][name]=[]
        return name
    for ix in range(nx+1):
        if time.monotonic()>=deadline:
            result.update(status='BUDGET_EXHAUSTED',diagnostics=['graph deadline exhausted']);return result
        x = float(ix * spacing)
        for iy in range(ny+1):
            if iy % 64 == 0 and time.monotonic() >= deadline:
                result.update(status='BUDGET_EXHAUSTED', diagnostics=['graph deadline exhausted'])
                return result
            pos = (x, float(iy * spacing))
            if segment_free(instance,vehicle,pos,pos):lattice[ix,iy]=add(pos)
    def edge(a,b):
        if a==b or b in result['edges'][a]:return
        pa,pb=result['nodes'][a]['position'],result['nodes'][b]['position']
        # Distinct nearby endpoints retain their exact poses. Only admit
        # connectors that belong to the finite graph's physical edge domain.
        if math.dist(pa, pb) > MIN_EDGE_LENGTH and segment_free(instance,vehicle,pa,pb):
            result['edges'][a].append(b);result['edges'][b].append(a)
    offsets=[(1,0),(0,1)]+([(1,1),(1,-1)] if cfg.connectivity==8 else [])
    for (ix,iy),name in lattice.items():
        if time.monotonic()>=deadline:
            result.update(status='BUDGET_EXHAUSTED',diagnostics=['edge deadline exhausted']);return result
        for dx,dy in offsets:
            if (ix+dx,iy+dy) in lattice:edge(name,lattice[ix+dx,iy+dy])
    for ref,pos in endpoint_positions(instance,vehicle).items():
        if not segment_free(instance,vehicle,pos,pos):
            result['blocked_endpoints'].append(ref);continue
        node=add(pos,True);result['nodes'][node]['can_wait']=True;result['endpoints'][ref]=node
        # Local connectors preserve exact endpoint positions, not snap-to-grid.
        ix, iy = (Fraction(str(coordinate)) // spacing for coordinate in pos)
        for gx in range(ix-1,ix+3):
            for gy in range(iy-1,iy+3):
                other=lattice.get((gx,gy))
                if other and math.dist(pos,result['nodes'][other]['position'])<=r*math.sqrt(2)+cfg.tolerance:edge(node,other)
    # Exact endpoints also have direct line-of-sight edges when free.
    endpoint_nodes=list(dict.fromkeys(result['endpoints'].values()))
    for i,a in enumerate(endpoint_nodes):
        for b in endpoint_nodes[i+1:]:
            if time.monotonic()>=deadline:
                result.update(status='BUDGET_EXHAUSTED',diagnostics=['connector deadline exhausted']);return result
            edge(a,b)
    if use_cache:
        if len(_CACHE)>=32:_CACHE.pop(next(iter(_CACHE)))
        _CACHE[key]=copy.deepcopy(result)
    return result

def clear_cache():
    _CACHE.clear()
