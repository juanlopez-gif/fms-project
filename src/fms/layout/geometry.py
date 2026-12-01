"""Preflight design admissibility, separate from operational feasibility."""
from math import dist
from fms.routing.graph import build_graph
from fms.routing.geometry import geometry_issues, segment_rectangle_distance, segment_free


def validate_layout(instance):
    reasons=[];graphs={};unknown=False
    def fail(code,detail):reasons.append(dict(code=code,detail=detail))
    docks={d.id:d for d in instance.docks};buffers={b.id:b for b in instance.buffers}
    def reachable(points,permission):
        return any(permission(a) and all(dist(a.position,p)<=a.reach+1e-9 for p in points)
            and all(segment_rectangle_distance(a.position,a.position,o.minimum,o.maximum)>a.reach+instance.spatial_config.tolerance for o in instance.obstacles) for a in instance.arms)
    for kind in ('source','sink'):
        ref=getattr(instance.layout,kind+'_dock_id')
        if ref is None:fail('MISSING_ENDPOINT',kind)
        elif not reachable([getattr(instance.layout,kind),docks[ref].position],lambda a:getattr(a,'serves_'+kind)):fail('ARM_REACH',kind)
    feasible_machines=set()
    for m in instance.machines:
        points=[(docks[m.dock].position,buffers[m.in_buffer].position),(buffers[m.in_buffer].position,m.position),(m.position,buffers[m.out_buffer].position),(buffers[m.out_buffer].position,docks[m.dock].position)]
        if all(reachable(pair,lambda a:m.id in a.compatible_machines) for pair in points):feasible_machines.add(m.id)
    for job in instance.jobs:
        for op in job.operations:
            if not any(a.machine_id in feasible_machines for a in op.alternatives):fail('ARM_REACH',job.id+'/'+op.id+' has no fully serviceable alternative')
    if not instance.vehicles:fail('NO_VEHICLES','spatial operation requires vehicles')
    for v in instance.vehicles:
        for issue in geometry_issues(instance,v):fail('GEOMETRY',v.id+': '+issue)
        for p in instance.parking_slots:
            if p.radius<v.profile.radius+v.profile.margin:fail('PARKING_FOOTPRINT',v.id+'/'+p.id)
        for endpoint in [*instance.docks,*instance.parking_slots]:
            if not segment_free(instance,v,endpoint.position,endpoint.position):fail('ENDPOINT_BLOCKED',v.id+'/'+endpoint.id)
        if reasons:continue
        graph=build_graph(instance,v,use_cache=False);graphs[v.id]=graph
        if graph['status']=='BUDGET_EXHAUSTED':unknown=True;fail('GRAPH_BUDGET',v.id);continue
        if graph['status']!='OK':fail('GRAPH_INVALID',v.id+': '+str(graph['diagnostics']));continue
        if graph['blocked_endpoints']:fail('ENDPOINT_BLOCKED',v.id+': '+str(graph['blocked_endpoints']));continue
        start=graph['endpoints'].get('initial:'+v.id)
        seen=set();todo=[start] if start else []
        while todo:
            node=todo.pop()
            if node in seen:continue
            seen.add(node);todo.extend(n for n in graph['edges'][node] if n not in seen)
        for ref,node in graph['endpoints'].items():
            if node not in seen:fail('DISCONNECTED_IN_DISCRETIZATION',v.id+'/'+ref)
    return dict(status='UNKNOWN' if unknown else 'INVALID' if reasons else 'VALID',valid=not reasons,reasons=reasons,graphs=graphs,
        scope='conservative design: all docks/parkings accessible from initial pose for every mobile profile; circular clear-workspace arm reach; finite graph connectivity, not continuous infeasibility')
