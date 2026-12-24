"""Independent discrete-event transition engine. No offline checker or solver.

A timestamp is transactional: complete positive actions, close instantaneous
moves, then acquire all service starts. A failing batch leaves its pre-state.
"""
from fractions import Fraction
from math import dist
from collections import Counter
from fms.simulation.state import State, plain_copy
from fms.domain.trace import SimulationTrace


def ticks(value, unit):
    q=Fraction(str(value))/Fraction(str(unit)); return -(-q.numerator//q.denominator)

def loc(kind, ident): return {'kind':kind,'id':ident}

def validate_event_budget(max_events):
    if type(max_events) is not int or max_events < 0:
        raise ValueError('max_events must be a nonnegative integer')


class Violation(ValueError):
    def __init__(self, code, detail, action, resource, timestamp):
        self.diagnostic=dict(code=code,detail=detail,action_id=action,resource_id=resource,timestamp=timestamp)
        super().__init__(detail)

class Engine:
    def __init__(self, instance, *, mode='replay', plan_hash=None, code_snapshot='unversioned', spatial=False, perturbations=None):
        self.perturbations=perturbations
        self.spatial=spatial
        self.i=instance; self.unit=instance.time_unit.seconds_per_tick
        self.jobs={j.id:j for j in instance.jobs}; self.ms={m.id:m for m in instance.machines}
        self.bs={b.id:b for b in instance.buffers}; self.rs={r.id:r for r in instance.arms}
        self.vs={v.id:v for v in instance.vehicles}; self.ds={d.id:d for d in instance.docks}
        self.travel={} if instance.fleet_transport is None else {(t.vehicle_id,t.mode,t.origin.kind,t.origin.id,t.destination.kind,t.destination.id):ticks(t.duration,self.unit) for t in instance.fleet_transport.travel_times}
        self.state=State(pieces={j.id:dict(location=loc('source','source'),stage='C_source',index=0,machine=None,ready=ticks(j.release,self.unit)) for j in instance.jobs},vehicles={v.id:dict(location=v.initial_location_ref.model_dump() if v.initial_location_ref else loc('initial',v.id),cargo=None,mission=None,active=None,ready=ticks(v.availability,self.unit)) for v in instance.vehicles},machines={m.id:None for m in instance.machines},arms={r.id:None for r in instance.arms},buffers={b.id:dict(pieces=[],reservations=[]) for b in instance.buffers})
        self.trace=SimulationTrace(instance_hash=instance.content_hash(),plan_hash=plan_hash,code_snapshot=code_snapshot,mode=mode,time_unit=instance.time_unit.model_dump(),seed=instance.seeds.scenario,initial_state=self.state.export(),model_profile='FLEET_SPATIAL' if spatial else 'FLEET_TEMPORAL')
        self.intervals=[]
        # action id -> (owner, type) of every started action (append-only, shared by copies);
        # the ordinal of a new start counts started actions of the physical state (rolled back with it).
        self._realized={}
    def fail(self,code,detail,a,resource=None):
        raise Violation(code,detail,a.get('id','engine'),resource or a.get('vehicle_id') or a.get('machine_id') or a.get('job_id') or 'engine',self.state.timestamp)
    def duration(self, v, mode, origin,destination):
        return self.travel.get((v,mode,origin['kind'],origin['id'],destination['kind'],destination['id']))
    def emit(self,kind,a):
        self.trace.events.append(dict(event_index=len(self.trace.events),timestamp=self.state.timestamp,type=kind,action=plain_copy(a)))
    def check_places(self,a):
        counts=Counter((v['location']['kind'],v['location']['id']) for v in self.state.vehicles.values() if v['location']['kind'] in {'dock','parking'})
        caps={('dock',d.id):d.capacity for d in self.i.docks}|{('parking',p.id):p.capacity for p in self.i.parking_slots}
        for k,n in counts.items():
            if n>caps.get(k,0):self.fail('LOCATION_CAPACITY',f'{k} has {n} vehicles',a,k[1])
    def check_conservation(self,a):
        for jid,p in self.state.pieces.items():
            at=p['location'];kind=at['kind'];ident=at['id']
            if kind=='buffer' and jid not in self.state.buffers[ident]['pieces']:self.fail('CONSERVATION','buffer physical membership missing',a,ident)
            if kind=='vehicle' and self.state.vehicles[ident]['cargo']!=jid:self.fail('CONSERVATION','onboard cargo missing',a,ident)
        for bid,b in self.state.buffers.items():
            if len(b['reservations'])>self.bs[bid].capacity:self.fail('BUFFER_CAPACITY','reserved slots exceed capacity',a,bid)
            if len(set(b['pieces']))!=len(b['pieces']):self.fail('CONSERVATION','duplicated buffer piece',a,bid)
        self.check_places(a)
    def next_ordinal(self,a):
        """Realization ordinal of an action about to start: started actions (active or
        completed in the physical state) of the same owner (job or vehicle) and type."""
        from fms.simulation.perturbations import realization_owner
        key=(realization_owner(a),a['type']);s=self.state
        return sum(1 for aid in [*s.completed,*s.active] if aid!=a['id'] and self._realized.get(aid)==key)
    def actual_duration(self,a,nominal):
        if self.perturbations is None:return nominal
        from fms.simulation.perturbations import duration_delay, keyed_by_sequence
        return nominal+duration_delay(self.perturbations,a,self.next_ordinal(a) if keyed_by_sequence(self.perturbations) else None)
    def windows(self):
        """Realized seeded unavailability of the perturbed world; none nominally."""
        if self.perturbations is None:return []
        cached=getattr(self,'_windows',None)
        if cached is None or cached[0] is not self.perturbations:
            from fms.simulation.perturbations import realize_unavailability
            cached=self._windows=(self.perturbations,realize_unavailability(self.perturbations))
        return cached[1]
    def check_available(self,a):
        # Nonpreemptive: only a START inside [start,end) is refused; begun work continues.
        from fms.simulation.perturbations import window_resource
        t=self.state.timestamp
        for w in self.windows():
            if w['start']<=t<w['end'] and window_resource(w) in a.get('resources',[]):
                self.fail('UNAVAILABLE',f"{w['kind']} {w['resource_id']} in [{w['start']},{w['end']})",a,w['resource_id'])
    def start(self,a):
        s=self.state;t=s.timestamp;k=a['type'];aid=a['id'];jid=a.get('job_id');vid=a.get('vehicle_id');v=s.vehicles.get(vid)
        if aid in s.active or aid in s.completed:self.fail('ACTION_ID','action executed twice',a)
        self.check_available(a)
        if a['start']!=t or a['end']<t or a['end']>self.i.horizon:self.fail('TIME','invalid scheduled interval',a)
        if k not in {'MOVE','EMPTY_MOVE'} and a['end']==t:self.fail('DURATION','service must be positive',a)
        if k=='EMPTY_MOVE':
            if v is None:self.fail('VEHICLE','unknown vehicle',a)
            if a.get('resources')!=[dict(kind='vehicle',id=vid)]:
                self.fail('RESOURCES','EMPTY_MOVE requires exactly its assigned vehicle resource',a,vid)
            if v['active'] or v['cargo'] is not None or v['mission'] is not None:self.fail('VEHICLE_BUSY','empty move while occupied',a,vid)
            if t<v['ready'] or v['location']!=a['origin']:self.fail('POSITION','empty origin/availability mismatch',a,vid)
            duration=self.duration(vid,'empty',a['origin'],a['destination'])
            if not self.spatial and (duration is None or a['end']-t!=duration):self.fail('DIRECTED_TRAVEL','empty duration mismatch',a,vid)
            v['active']=aid;v['location']=loc('in_transit',aid)
        else:
            if jid not in self.jobs:self.fail('PIECE','unknown piece',a,jid)
            p=s.pieces[jid];j=self.jobs[jid];idx=p['index'];_=j.operations[idx] if idx<len(j.operations) else None
            if p['stage']!=k or p['location']['kind']=='transfer':self.fail('PRECONDITION',f"piece stage {p['stage']} cannot start {k}",a,jid)
            if t<p['ready']:self.fail('RELEASE','piece not ready',a,jid)
            if a['origin']!=p['location']:self.fail('PIECE_LOCATION','piece origin mismatch',a,jid)
            machine=self.ms.get(a.get('machine_id')); expected=set();points=None
            if k in {'D','L','PROCESS','U','C'}:
                oi=idx-1 if k=='C' else idx
                if oi<0 or oi>=len(j.operations):self.fail('OPERATION','invalid operation index',a,jid)
                operation=j.operations[oi]
                if a.get('operation_id')!=operation.id or machine is None or machine.id not in {x.machine_id for x in operation.alternatives}:self.fail('OPERATION','wrong operation/machine alternative',a)
                if k!='D' and p['machine']!=machine.id:self.fail('MACHINE_LINK','machine changed within operation',a,machine.id)
            elif a.get('operation_id') is not None or a.get('machine_id') is not None:self.fail('ACTION_LINK','unexpected operation or machine',a)
            if k in {'C_source','C','D','D_sink','MOVE'}:
                if v is None:self.fail('VEHICLE','unknown vehicle',a)
                if j.load_class not in self.vs[vid].compatible_load_classes:self.fail('LOAD_COMPATIBILITY','vehicle incompatible',a,vid)
                if v['active'] or t<v['ready']:self.fail('VEHICLE_BUSY','vehicle unavailable',a,vid)
                expected.add(('vehicle',vid))
                mid=f'{jid}/mission/{idx}'
                if a.get('mission_id')!=mid:self.fail('MISSION','wrong mission sequence',a,vid)
                if k in {'C_source','C'}:
                    if v['cargo'] is not None or v['mission'] is not None:self.fail('VEHICLE_CAPACITY','load occupied vehicle',a,vid)
                elif v['cargo']!=jid or v['mission']!=mid:self.fail('CARGO','wrong cargo or mission',a,vid)
            elif vid is not None or a.get('mission_id') is not None:self.fail('ACTION_LINK','nontransport assigned vehicle',a)
            if k=='MOVE':
                origin=loc('dock',a['origin_dock_id']);destination=loc('dock',a['destination_dock_id'])
                if v['location']!=origin:self.fail('POSITION','loaded move origin mismatch',a,vid)
                duration=self.duration(vid,'loaded',origin,destination)
                if not self.spatial and (duration is None or a['end']-t!=duration):self.fail('DIRECTED_TRAVEL','loaded duration mismatch',a,vid)
                if a['destination']!=loc('vehicle',vid):self.fail('PIECE_LOCATION','move changes carrier',a,vid)
                v['location']=loc('in_transit',aid)
            elif k=='PROCESS':
                duration=ticks(next(x.duration for x in operation.alternatives if x.machine_id==machine.id),self.unit)
                if a['end']-t!=self.actual_duration(a,duration):self.fail('DURATION','processing duration mismatch',a,machine.id)
                expected.add(('machine',machine.id))
                if a['destination']!=loc('machine',machine.id):self.fail('PIECE_LOCATION','process destination',a,machine.id)
            else:
                if k=='C_source':
                    dock=self.i.layout.source_dock_id;dest=loc('vehicle',vid);points=[self.i.layout.source,self.ds[dock].position]
                elif k=='D_sink':
                    dock=self.i.layout.sink_dock_id;dest=loc('sink','sink');points=[self.ds[dock].position,self.i.layout.sink]
                elif k=='D':dock=machine.dock;dest=loc('buffer',machine.in_buffer);points=[self.ds[dock].position,self.bs[machine.in_buffer].position]
                elif k=='C':dock=machine.dock;dest=loc('vehicle',vid);points=[self.bs[machine.out_buffer].position,self.ds[dock].position]
                elif k=='L':dest=loc('machine',machine.id);points=[self.bs[machine.in_buffer].position,machine.position]
                elif k=='U':dest=loc('buffer',machine.out_buffer);points=[machine.position,self.bs[machine.out_buffer].position]
                if a['destination']!=dest:self.fail('PIECE_LOCATION','service destination mismatch',a)
                if k in {'C_source','C','D','D_sink'}:
                    expected.add(('dock',dock))
                    if v['location']!=loc('dock',dock):self.fail('POSITION','service vehicle not at dock',a,dock)
                else:expected.add(('machine',machine.id))
                refs=[x['id'] for x in a['resources'] if x['kind']=='arm']
                if len(refs)!=1 or refs[0] not in self.rs:self.fail('ARM','one known arm required',a)
                arm=self.rs[refs[0]];expected.add(('arm',arm.id))
                permitted=arm.serves_source if k=='C_source' else arm.serves_sink if k=='D_sink' else machine.id in arm.compatible_machines
                if not permitted or any(dist(arm.position,point)>arm.reach+1e-9 for point in points):self.fail('ARM_COMPATIBILITY','permission/reach violation',a,arm.id)
                if self.spatial:
                    for obstacle in self.i.obstacles:
                        dx=max(obstacle.minimum[0]-arm.position[0],0,arm.position[0]-obstacle.maximum[0])
                        dy=max(obstacle.minimum[1]-arm.position[1],0,arm.position[1]-obstacle.maximum[1])
                        if dx*dx+dy*dy<=(arm.reach+self.i.spatial_config.tolerance)**2:self.fail('ARM_OBSTACLE','circular arm workspace intersects obstacle '+obstacle.id,a,arm.id)
                if a['end']-t!=self.actual_duration(a,ticks(arm.service_duration,self.unit)):self.fail('DURATION','service duration mismatch',a,arm.id)
                if s.arms[arm.id] is not None:self.fail('ARM_BUSY','arm already active',a,arm.id)
            actual=[(r['kind'],r['id']) for r in a['resources']]
            if set(actual)!=expected or len(actual)!=len(expected):self.fail('RESOURCES','simultaneous resource set differs',a)
            if k in {'L','PROCESS','U'}:
                owner=s.machines[machine.id]
                if (k=='L' and owner is not None) or (k!='L' and owner!=jid):self.fail('MACHINE_CAPACITY','wrong machine ownership',a,machine.id)
                if any(t<w.end and w.start<a['end'] for w in machine.calendar):self.fail('CALENDAR','machine unavailable',a,machine.id)
                s.machines[machine.id]=jid
            if k in {'D','U'}:
                bid=machine.in_buffer if k=='D' else machine.out_buffer;b=s.buffers[bid]
                if len(b['reservations'])>=self.bs[bid].capacity:self.fail('BUFFER_CAPACITY','no reserved destination slot',a,bid)
                b['reservations'].append(jid)
            if k in {'L','C'}:
                bid=machine.in_buffer if k=='L' else machine.out_buffer
                if jid not in s.buffers[bid]['pieces'] or jid not in s.buffers[bid]['reservations']:self.fail('BUFFER_STATE','piece/reservation missing',a,bid)
                s.buffers[bid]['pieces'].remove(jid)
            if points is not None:
                s.arms[arm.id]=aid;p['location']=loc('transfer',aid)
            if v is not None:
                v['active']=aid
                if k in {'C_source','C'}:v['mission']=a['mission_id']
                if k in {'D','D_sink'}:v['cargo']=None
            p['ready']=a['end']
        s.active[aid]=plain_copy(a)
        from fms.simulation.perturbations import realization_owner
        self._realized[aid]=(realization_owner(a),k)
        self.emit('START',a)
    def complete(self,a):
        s=self.state;k=a['type'];vid=a.get('vehicle_id');v=s.vehicles.get(vid)
        if a['id'] not in s.active:self.fail('COMPLETION','action not active',a)
        if k=='EMPTY_MOVE':v['location']=plain_copy(a['destination']);v['active']=None
        else:
            jid=a['job_id'];p=s.pieces[jid];p['location']=plain_copy(a['destination']);p['ready']=s.timestamp
            for r in a['resources']:
                if r['kind']=='arm':s.arms[r['id']]=None
            if k in {'D','U'}:s.buffers[a['destination']['id']]['pieces'].append(jid)
            if k in {'L','C'}:s.buffers[a['origin']['id']]['reservations'].remove(jid)
            if k=='D':p['machine']=a['machine_id']
            if k=='U':s.machines[a['machine_id']]=None;p['index']+=1
            if v is not None:
                v['active']=None
                if k in {'C','C_source'}:v['cargo']=jid
                if k in {'D','D_sink'}:v['mission']=None
                if k=='MOVE':v['location']=loc('dock',a['destination_dock_id'])
            p['stage']={'C_source':'MOVE','C':'MOVE','D':'L','L':'PROCESS','PROCESS':'U','U':'C','D_sink':'DONE'}.get(k,'D' if p['index']<len(self.jobs[jid].operations) else 'D_sink')
        del s.active[a['id']];s.completed.append(a['id']);self.intervals.append(plain_copy(a));self.emit('END',a)
    def advance(self,t,starts):
        old=self.state.clone();ne=len(self.trace.events);ni=len(self.intervals)
        try:
            if not isinstance(t,int) or t<old.timestamp or t>self.i.horizon:
                raise Violation('CLOCK','event time must be monotone and within horizon','clock','event_queue',t)
            # Ownership persists through a jump even when no action ends there.
            # Check [old_t,t), before releasing completions at t. A release at
            # the exact start of a calendar window remains valid.
            for mid,owner in old.machines.items():
                if owner is not None:
                    for window in self.ms[mid].calendar:
                        if old.timestamp<window.end and window.start<t:
                            raise Violation('CALENDAR','occupied machine crosses unavailable time',f'machine/{mid}',mid,max(old.timestamp,window.start))
            self.state.timestamp=t
            for a in sorted(list(self.state.active.values()),key=lambda a:a['id']):
                if a['end']==t:self.complete(a)
                elif a['end']<t:self.fail('MISSED_EVENT','completion skipped',a)
            # Complete zero moves before dependent positive starts. Each round
            # may enable another zero transition; never invent a time shift.
            zero=[a for a in starts if a['end']==a['start']];positive=[a for a in starts if a['end']!=a['start']]
            while zero:
                progressed=False;errors=[]
                for a in sorted(zero,key=lambda a:a['id']):
                    trial=self.state.clone();n=len(self.trace.events)
                    try:self.start(a);self.complete(a)
                    except Violation as exc:self.state=trial;del self.trace.events[n:];errors.append(exc);continue
                    zero.remove(a);progressed=True
                if not progressed:raise errors[0] if len(zero)==1 else Violation('INSTANTANEOUS_CYCLE',str(errors[0]),zero[0]['id'],zero[0].get('vehicle_id','engine'),t)
            # Departure starts first to implement half-open physical dwell.
            for a in sorted(positive,key=lambda a:(a['type'] not in {'MOVE','EMPTY_MOVE'},a['id'])):self.start(a)
            for mid,jid in self.state.machines.items():
                if jid is not None and any(w.start<=t<w.end for w in self.ms[mid].calendar):self.fail('CALENDAR','occupied machine in calendar',{'id':f'machine/{mid}','job_id':jid},mid)
            self.check_conservation({'id':'batch','job_id':'all'})
            self.trace.snapshots.append(self.state.export())
        except Violation:
            self.state=old;del self.trace.events[ne:];del self.intervals[ni:];raise
    def run(self,actions,*,max_events=100000):
        validate_event_budget(max_events)
        try:
            if not self.spatial and (self.i.fleet_transport is None or self.i.obstacles):self.fail('UNSUPPORTED_PROFILE','temporal fleet without obstacles required',{'id':'input'})
            self.check_conservation({'id':'initial_state','job_id':'all'})
            ids=[a['id'] for a in actions]
            if len(ids)!=len(set(ids)):self.fail('ACTION_ID','duplicate action identifiers',{'id':next(x for x,n in Counter(ids).items() if n>1)})
            times=sorted({0,self.i.horizon,*[a[x] for a in actions for x in ['start','end']],*[w.start for m in self.i.machines for w in m.calendar]})
            costs = Counter(a[key] for a in actions for key in ('start','end'))
            by_start={}
            for a in actions:by_start.setdefault(a['start'],[]).append(a)
            for t in times:
                if len(self.trace.events) + costs[t] > max_events:
                    self.trace.status='BUDGET_EXHAUSTED';self.trace.diagnostics.append(dict(code='EVENT_BUDGET',detail='event limit reached',action_id='engine',resource_id='event_queue',timestamp=t));break
                self.advance(t,[a for a in by_start.get(t,()) if a['start']==t])
            else:
                done=all(p['stage']=='DONE' for p in self.state.pieces.values()) and not self.state.active
                if done:
                    # A configured terminal destination remains an obligation
                    # after the last piece is unloaded. Infer participation
                    # from executed actions, never from exported terminal data.
                    for vid, vehicle in self.vs.items():
                        executed=[a for a in self.intervals if a.get('vehicle_id')==vid]
                        if (executed and vehicle.terminal_parking_id is not None
                                and self.state.vehicles[vid]['location']!=loc('parking',vehicle.terminal_parking_id)):
                            self.fail('TERMINAL_PARKING',f'vehicle {vid} has not reached required parking {vehicle.terminal_parking_id}',executed[-1],vehicle.terminal_parking_id)
                self.trace.status='COMPLETED' if done else 'STALLED_ENGINE'
                if not done:self.trace.diagnostics.append(dict(code='MISSING_EVENT',detail='incomplete pieces with no remaining events',action_id='engine',resource_id=next((j for j,p in self.state.pieces.items() if p['stage']!='DONE'),'event_queue'),timestamp=self.state.timestamp))
        except Violation as exc:self.trace.status='INVALID_PLAN';self.trace.diagnostics.append(exc.diagnostic)
        return self.trace
