"""Conservative disk geometry used ONLY by the route generator.

Independent checking lives in validation/spatial.py. Closed contact is blocked;
rectangles use exact capsule distance rather than a square inflation.
"""
import math

def point_segment_distance(p, a, b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    den=dx*dx+dy*dy
    t=max(0.,min(1.,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0.
    return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)

def _intersects(a,b,c,d):
    def cross(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    u,v,w,z=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    if u*v<0 and w*z<0:return True
    def on(p,q,r):return min(p[0],q[0])<=r[0]<=max(p[0],q[0]) and min(p[1],q[1])<=r[1]<=max(p[1],q[1])
    return (u==0 and on(a,b,c)) or (v==0 and on(a,b,d)) or (w==0 and on(c,d,a)) or (z==0 and on(c,d,b))

def segment_rectangle_distance(a,b,minimum,maximum):
    lo,hi=minimum,maximum
    if any(lo[0]<=p[0]<=hi[0] and lo[1]<=p[1]<=hi[1] for p in (a,b)):return 0.
    corners=[lo,(hi[0],lo[1]),hi,(lo[0],hi[1])]
    best=math.inf
    for c,d in zip(corners,corners[1:]+corners[:1]):
        if _intersects(a,b,c,d):return 0.
        best=min(best,point_segment_distance(a,c,d),point_segment_distance(b,c,d),point_segment_distance(c,a,b),point_segment_distance(d,a,b))
    return best

def segment_free(instance, vehicle, a, b):
    radius=vehicle.profile.radius+vehicle.profile.margin
    threshold=radius+max(1e-8,instance.spatial_config.tolerance)
    if any(not(threshold<p[0]<instance.layout.width-threshold and threshold<p[1]<instance.layout.height-threshold) for p in (a,b)):return False
    for obstacle in instance.obstacles:
        if segment_rectangle_distance(a,b,obstacle.minimum,obstacle.maximum)<=threshold:return False
    for body in [*instance.machines,*instance.arms,*instance.buffers]:
        if point_segment_distance(body.position,a,b)<=threshold+body.radius:return False
    return True

def geometry_issues(instance,vehicle):
    issues=[]
    if vehicle.profile.motion=='differential' and vehicle.profile.turn_seconds<=0:
        issues.append('differential requires positive seconds per 90-degree turn')
    tol=max(1e-8,instance.spatial_config.tolerance)
    solids=[*instance.machines,*instance.arms,*instance.buffers]
    for index,body in enumerate(solids):
        x,y=body.position
        if min(x,y,instance.layout.width-x,instance.layout.height-y)<=body.radius+tol:
            issues.append('solid body touches or crosses layout border: '+body.id)
        for other in solids[index+1:]:
            if math.dist(body.position,other.position)<=body.radius+other.radius+tol:
                issues.append('overlapping solid bodies: '+body.id+' / '+other.id)
        for obstacle in instance.obstacles:
            if segment_rectangle_distance(body.position,body.position,obstacle.minimum,obstacle.maximum)<=body.radius+tol:
                issues.append('solid body intersects obstacle: '+body.id+' / '+obstacle.id)
    for index,obstacle in enumerate(instance.obstacles):
        if not (0<=obstacle.minimum[0]<obstacle.maximum[0]<=instance.layout.width and 0<=obstacle.minimum[1]<obstacle.maximum[1]<=instance.layout.height):
            issues.append('obstacle outside layout: '+obstacle.id)
        for other in instance.obstacles[index+1:]:
            dx=max(0.,obstacle.minimum[0]-other.maximum[0],other.minimum[0]-obstacle.maximum[0])
            dy=max(0.,obstacle.minimum[1]-other.maximum[1],other.minimum[1]-obstacle.maximum[1])
            if math.hypot(dx,dy)<=tol:
                issues.append('overlapping obstacles: '+obstacle.id+' / '+other.id)
    if vehicle.terminal_parking_id:
        parking=next((p for p in instance.parking_slots if p.id==vehicle.terminal_parking_id),None)
        if parking is None or parking.radius<vehicle.profile.radius+vehicle.profile.margin:
            issues.append('terminal parking does not contain mobile footprint')
    return issues
