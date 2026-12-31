"""Simulated closed-loop execution with physical custody and prefix recovery.

The serial residual dispatcher is conservative. Disturbances affect real Engine
intervals; observations do not own physical state. No hardware is contacted.
"""
from copy import deepcopy, copy
from fms.adapters import HardwareCommand, Observation, SimulatedHardware, SimulatedVision
from fms.domain.observed_state import ControllerCheckpoint
from fms.simulation.engine import Engine, Violation
from fms.simulation.perturbations import (PerturbationConfig, blocking, duration_delay, draw, effective_cancellations,
    extended_instance, realization_ordinals, realize_job_cancellations, realize_movement, realize_new_jobs, realize_path_blocks,
    window_resource)
from fms.routing.reservations import stationary
from fms.validation.spacetime import digest, plan_digest


def pose_at(position,yaw,segments,t):
    position=list(position)
    for s in sorted(segments,key=lambda s:(s['start'],s['end'])):
        if t<s['start']:break
        if t>=s['end']:
            position=list(s['end_position']);yaw=s['end_yaw'];continue
        q=(t-s['start'])/(s['end']-s['start'])
        position=[a+q*(b-a) for a,b in zip(s['start_position'],s['end_position'])]
        delta=(s['end_yaw']-s['start_yaw']+3.141592653589793)%(2*3.141592653589793)-3.141592653589793
        yaw=s['start_yaw']+q*delta
        break
    return dict(position=position,yaw=yaw)

class Controller:
    def __init__(self,instance,config=None,*,code_snapshot='unversioned'):
        self.instance=instance;self.config=PerturbationConfig.model_validate({} if config is None else config)
        # NEW_JOB: the world holds the extended instance (copies released at their arrival);
        # the dispatcher learns of a new job only from its tick (see belief, arrived).
        self.new_jobs=realize_new_jobs(self.config);self.world=extended_instance(instance,self.config)
        self.engine=Engine(self.world,mode='policy',spatial=True,code_snapshot=code_snapshot,perturbations=self.config)
        known=dict(machine={m.id for m in instance.machines},vehicle={v.id for v in instance.vehicles})
        for w in self.engine.windows():
            ref=window_resource(w)
            if ref['id'] not in known[ref['kind']]:raise ValueError(f"{w['kind']}: unknown {ref['kind']} {ref['id']}")
        # PATH_BLOCKED windows are world-only: the dispatcher never reads them.
        self.blocks=realize_path_blocks(self.config)
        for b in self.blocks:
            x,y=b['center']
            if not (0<=x<=instance.layout.width and 0<=y<=instance.layout.height):raise ValueError(f"PATH_BLOCKED: center {b['center']} outside the instance")
        # JOB_CANCELLED orders: external, known to the dispatcher only from their tick.
        self.cancellations=realize_job_cancellations(self.config)
        for c in self.cancellations:
            if c['job_id'] not in {j.id for j in instance.jobs}:raise ValueError(f"JOB_CANCELLED: unknown job {c['job_id']}")
        self.hardware=SimulatedHardware();self.vision=SimulatedVision()
        self.paths=[];self.timelines=[]
        self.positions={v.id:list(v.initial_position) for v in instance.vehicles}
        self.yaws={v.id:v.initial_yaw for v in instance.vehicles}
        self.realized_movement=[]
        self.pending_segments=[];self.pending_observations=[];self.replans=[];self.safe_stops=[]
        self.checkpoints=[];self.retries=[];self.failure_used=False;self.stopped=False;self.final_bundle=None
        self.dispatch_counter = 0
        self.terminal_plan = None
        self._verified_engine = None
        self._verified_checkpoint = None
        self.on_checkpoint = None
        self._last_capture=-1
    def ordinal(self,a):
        """Realization ordinal of an action about to start (None under the default key)."""
        return self.engine.next_ordinal(a) if self.config.realization_key=='job_sequence' else None
    def prepare(self,a,ordinal=None):
        a=deepcopy(a);a['end']+=duration_delay(self.config,a,self.ordinal(a) if ordinal is None else ordinal);return a
    def poses(self):
        t=self.engine.state.timestamp
        return {v.id:pose_at(self.positions[v.id],self.yaws[v.id],[s for s in self.pending_segments if s['vehicle_id']==v.id],t) for v in self.instance.vehicles}
    def capture(self):
        t=self.engine.state.timestamp
        if t<=self._last_capture:return
        self._last_capture=t;oid=f'observation/{t}'
        state=dict(physical=self.engine.state.export(),poses=self.poses())
        self.pending_observations.append(Observation(observation_id=oid,captured_at=t,
            received_at=t+draw(self.config,'observation',oid),state=state).model_dump(mode='json'))
    def cancelled(self,now=None):
        """{job_id: at} of effective cancellations already issued at tick ``now``
        (default: the world's current tick); none is revealed before its ``at``."""
        now=self.engine.state.timestamp if now is None else now
        return effective_cancellations([c for c in self.cancellations if c['at']<=now],self.engine.trace.events)
    def arrived(self,now=None):
        """{job_id: at} of NEW_JOB orders already issued at tick ``now`` (default: the world's tick)."""
        now=self.engine.state.timestamp if now is None else now
        return {n['job_id']:n['at'] for n in self.new_jobs if n['at']<=now}
    def awaiting(self):
        """World: a NEW_JOB order is still to come, so the execution cannot finish yet."""
        return len(self.arrived())<len(self.new_jobs)
    def resume_world(self,t,before=None):
        """World step while the dispatcher waits: a resource returns at the end of
        its active window (or a blocked path reopens) and the world captures an observation there. The
        dispatcher never reads the windows; it only receives that observation.
        Returns True once something is deliverable now, False if nothing to do."""
        ends=[w['end'] for w in list(self.engine.windows())+self.blocks if w['start']<=t<w['end'] and w['end']<=self.instance.horizon and (before is None or w['end']<before)]
        # A waiting dispatcher is woken by a cancellation order at its tick (only one that
        # takes effect: nothing starts while it waits, so the job has not begun).
        ends+=[at for at in effective_cancellations([c for c in self.cancellations if c['at']>t],self.engine.trace.events).values()
            if at<=self.instance.horizon and (before is None or at<before)]
        # ... and by a NEW_JOB order at its arrival tick.
        ends+=[n['at'] for n in self.new_jobs if t<n['at']<=self.instance.horizon and (before is None or n['at']<before)]
        if not ends:return False
        self.engine.advance(min(ends),[]);self.capture()
        return True
    def deliver(self):
        now=self.engine.state.timestamp
        ready=sorted([o for o in self.pending_observations if o['received_at']<=now],key=lambda o:(o['received_at'],o['observation_id']))
        for o in ready:
            self.vision.ingest(Observation.model_validate(o));self.pending_observations.remove(o)
    def checkpoint(self):
        raw=dict(schema_version='1',instance_hash=self.instance.content_hash(),config=self.config.model_dump(mode='json'),
            timestamp=self.engine.state.timestamp,state=self.engine.state.export(),trace=self.engine.trace.model_dump(mode='json'),
            poses=self.poses(),paths=self.paths,timelines=self.timelines,positions=self.positions,yaws=self.yaws,
            pending_segments=self.pending_segments,commands=self.hardware.commands(),acknowledgements=self.hardware.history(),
            observations=self.vision.history(),pending_observations=self.pending_observations,retries=self.retries,replans=self.replans,
            safe_stops=self.safe_stops,failure_used=self.failure_used,stopped=self.stopped)
        raw['dispatch_counter'] = self.dispatch_counter
        if self.final_bundle is not None and self.final_bundle['report']['executable']:
            raw['terminal_plan'] = self.final_bundle['plan']
        raw['digest']=digest(raw)
        return ControllerCheckpoint.model_validate(raw).model_dump(mode='json', exclude_unset=True)
    def reconcile(self,checkpoint):
        """Authenticate observed prefix, then retain the newer actual world."""
        from fms.validation.perturbations import verify_checkpoint
        report=verify_checkpoint(self.instance,checkpoint)
        if not report['valid']:raise ValueError('UNSUPPORTED_STATE: '+str(report['diagnostics']))
        return deepcopy(self._record_reconciliation(checkpoint))

    def _verify_live_checkpoint(self, checkpoint):
        # Live verification replays with the independent validation history, never an Engine.
        from fms.validation.history import History
        from fms.validation.perturbations import _verify_checkpoint
        if self._verified_engine is None:
            self._verified_engine = History(self.world, config=self.config, mode='policy',
                                            code_snapshot=self.engine.trace.code_snapshot)
        report = _verify_checkpoint(self.instance, checkpoint, replay_engine=self._verified_engine,
                                    previous=self._verified_checkpoint)
        if not report['valid']:
            self._verified_engine = None
            raise ValueError('UNSUPPORTED_STATE: '+str(report['diagnostics']))
        self._verified_checkpoint = checkpoint

    def persist_completion(self):
        if self.on_checkpoint is not None:
            checkpoint = self.checkpoint()
            self._verify_live_checkpoint(checkpoint)
            self.on_checkpoint(checkpoint)

    def _record_reconciliation(self,checkpoint):
        if checkpoint['config']!=self.config.model_dump(mode='json'):raise ValueError('UNSUPPORTED_STATE: perturbation scenario differs')
        t=checkpoint['timestamp'];past=[x for x in self.engine.trace.events if x['timestamp']<=t]
        # At equal ticks a capture can precede subsequent starts: it must be an exact prefix.
        prefix=checkpoint['trace']['events']
        if past[:len(prefix)]!=prefix or t>self.engine.state.timestamp:
            raise ValueError('UNSUPPORTED_STATE: checkpoint is not an authenticated actual prefix')
        observed=self.vision.latest()
        basis=observed.state['physical'] if observed else deepcopy(self.engine.trace.initial_state)
        states=[self.engine.trace.initial_state]+self.engine.trace.snapshots
        if basis not in states:raise ValueError('UNSUPPORTED_STATE: observed state has no authenticated physical prefix')
        known_started=set(basis['completed'])|set(basis['active']);known_ended=set(basis['completed'])
        suffix=[deepcopy(event) for event in self.engine.trace.events if (event['type']=='START' and event['action']['id'] not in known_started) or (event['type']=='END' and event['action']['id'] not in known_ended)]
        record=dict(timestamp=self.engine.state.timestamp,observation_basis=deepcopy(basis),reconciled_events=suffix,captured_at=observed.captured_at if observed else None,
            received_at=observed.received_at if observed else None,checkpoint_digest=checkpoint['digest'],
            prefix_digest=digest(prefix),preserved_active=deepcopy(checkpoint['state']['active']),
            preserved_state=deepcopy(checkpoint['state']),poses=deepcopy(checkpoint['poses']),
            actual_state=self.engine.state.export(),status='RESIDUAL_DISPATCH',
            policy='complete begun actions, retain custody, re-enumerate future intents with actual-state interlock')
        self.replans.append(record);return record
    def execute(self,a,movement=None):
        """Preflight transaction, then exactly one physical start despite retries."""
        e=self.engine
        if self.stopped:raise Violation('SAFE_STOP','new actions inhibited',a['id'],'controller',e.state.timestamp)
        # World: no action of a job with an effective cancellation starts from its tick on.
        if a.get('job_id') in self.cancelled(e.state.timestamp):
            raise Violation('JOB_CANCELLED',f"job {a['job_id']} cancelled at {self.cancelled()[a['job_id']]}",a['id'],a['job_id'],e.state.timestamp)
        # World: no action of a new job starts before its arrival.
        arrival=next((n['at'] for n in self.new_jobs if n['job_id']==a.get('job_id')),None)
        if arrival is not None and e.state.timestamp<arrival:
            raise Violation('NEW_JOB',f"job {a['job_id']} arrives at {arrival}",a['id'],a['job_id'],e.state.timestamp)
        # Decision layer: preflight with the NOMINAL duration (no perturbations).
        nominal=copy(e);nominal.perturbations=None;nominal.state=deepcopy(e.state);nominal.intervals=[]
        nominal.trace=e.trace.model_copy(update=dict(events=[],snapshots=[],diagnostics=[]))
        nominal.advance(a['start'],[a])
        if a['end']>a['start']:nominal.advance(a['end'],[])
        # World step: the realized duration is applied just before the physical start.
        # A transport delay holds the vehicle at its origin pose, then the route runs shifted.
        if movement is not None:movement=realize_movement(self.config,a,movement,self.ordinal(a))
        # A movement whose realized route (hold included) crosses an active blocked path
        # cannot start; rejected before any physical or adapter effect (non-preemptive).
        if movement and a['type'] in {'MOVE','EMPTY_MOVE'}:
            hit=blocking(self.blocks,a['start'],movement)
            if hit:raise Violation('PATH_BLOCKED',f"path blocked in [{hit[0]['start']},{hit[0]['end']})",a['id'],a.get('vehicle_id') or 'geometry',e.state.timestamp)
        a=self.prepare(a)
        # A zero-length route with a realized transport delay: the vehicle holds its current pose for the
        # realized interval (same semantics as S0), so the action keeps an exact trajectory.
        if movement is not None and not movement and a['type'] in {'MOVE','EMPTY_MOVE'} and a['end']>a['start']:
            vid=a['vehicle_id']
            movement=[stationary(vid,self.positions[vid],self.yaws[vid],a['start'],a['end'],loaded=a['type']=='MOVE',kind=a['type'])]
        trial=copy(e);trial.state=deepcopy(e.state);trial.intervals=[]
        trial.trace=e.trace.model_copy(update=dict(events=[],snapshots=[],diagnostics=[]))
        trial.advance(a['start'],[a])
        if a['end']>a['start']:trial.advance(a['end'],[])
        if a['end']>a['start']:
            from fms.validation.perturbations import check_prefix_geometry
            prefix_trial=copy(e);prefix_trial.state=deepcopy(e.state);prefix_trial.intervals=[]
            prefix_trial.trace=e.trace.model_copy(update=dict(events=list(e.trace.events),snapshots=[],diagnostics=[]))
            prefix_trial.advance(a['start'],[a])
            try:check_prefix_geometry(self.instance,dict(trace=prefix_trial.trace.model_dump(mode='json'),state=prefix_trial.state.export(),paths=self.paths,timelines=self.timelines,pending_segments=movement or [],yaws=self.yaws))
            except ValueError as exc:raise Violation('SPATIAL_INTERLOCK',str(exc),a['id'],a.get('vehicle_id') or 'geometry',e.state.timestamp) from exc
        command=HardwareCommand(order_id='order/'+a['id'],action_id=a['id'],kind=a['type'],issued_at=a['start'],
            resource_ids=[r['kind']+':'+r['id'] for r in a['resources']],payload=deepcopy(a))
        self.hardware.submit(command,now=a['start'])
        if self.config.duplicate_submit:
            ack=self.hardware.submit(command,now=a['start'])
            self.retries.append(dict(order_id=command.order_id,timestamp=a['start'],reason='duplicate',reconciled_status=ack.status))
        failed=not self.failure_used and self.config.fail_action_type==a['type']
        if failed and not self.config.fail_after_start:
            self.hardware.fail(command.order_id,now=a['start'],error='injected pre-start rejection')
            self.failure_used=True;self.stopped=True
            self.safe_stops.append(dict(timestamp=e.state.timestamp,reason='command rejected before physical start',order_id=command.order_id,state=e.state.export(),poses=self.poses(),nonpreemptive=True,drained_at=e.state.timestamp,retained_state=e.state.export()))
            self._configured_repair(self.safe_stops[-1])
            raise Violation('ADAPTER_FAILURE','command rejected; physical state retained',a['id'],a.get('vehicle_id') or 'controller',e.state.timestamp)
        self.pending_segments=deepcopy(movement or [])
        self.realized_movement=deepcopy(movement or [])
        e.advance(a['start'],[a]);self.hardware.start(command.order_id,now=a['start'])
        if a['end']==a['start']:
            # Instantaneous physical moves are already closed by Engine.advance.
            # Reconcile their command/fault before capturing a persistent state.
            self._settle_command(a)
            if self.config.lost_ack:
                ack=self.hardware.submit(command,now=e.state.timestamp)
                self.retries.append(dict(order_id=command.order_id,timestamp=e.state.timestamp,reason='ack_lost',reconciled_status=ack.status))
            self.pending_segments=[]
            self.deliver()
            return a
        # Mid-action checkpoint preserves transfers, processing, onboard custody and continuous pose.
        midpoint=a['start']+(a['end']-a['start'])//2
        if midpoint>a['start']:e.advance(midpoint,[])
        if self.config.lost_ack:
            # The started acknowledgement is lost after the real effect began.
            # Resubmission reconciles status, never calls Engine.start again.
            ack=self.hardware.submit(command,now=e.state.timestamp)
            self.retries.append(dict(order_id=command.order_id,timestamp=e.state.timestamp,reason='ack_lost',reconciled_status=ack.status))
        self.capture();self.deliver()
        checkpoint=self.checkpoint()
        # Keep the first checkpoint of each physical action class and the latest.
        # The full immutable event/observation/replan history remains in every final bundle.
        first={}
        for previous in self.checkpoints+[checkpoint]:
            kinds=tuple(sorted({x['type'] for x in previous['state']['active'].values()}))
            first.setdefault(kinds,previous)
        self.checkpoints=list(first.values())
        if self.checkpoints[-1]['digest']!=checkpoint['digest']:self.checkpoints.append(checkpoint)
        self._verify_live_checkpoint(checkpoint)
        self._record_reconciliation(checkpoint)
        if self.on_checkpoint is not None:
            self.on_checkpoint(checkpoint)
        self._settle_command(a)
        # End capture: after the completions of this tick, before new orders.
        self.capture()
        self.pending_segments=[]
        self.deliver()
        return a
    def belief(self):
        """Observed state used to decide, or None while an own completion is unobserved.

        Latest delivered observation plus what the controller knows without
        observing: its own orders and the immediate effect of its zero-duration
        actions. A positive action is known finished only once an observation
        captured at or after its end has been delivered.
        """
        from fms.simulation.state import State
        e=self.engine;observed=self.vision.latest()
        base=deepcopy(observed.state['physical'] if observed else e.trace.initial_state)
        # A new job is unknown to the dispatcher before its arrival order.
        for n in self.new_jobs:
            if n['job_id'] not in self.arrived():base['pieces'].pop(n['job_id'],None)
        started={ack['order_id'] for ack in self.hardware.history() if ack['status']=='started'}
        view=copy(e);view.state=State(**base);view.intervals=[]
        view.trace=e.trace.model_copy(update=dict(events=[],snapshots=[],diagnostics=[]))
        for command in self.hardware.commands():
            a=command['payload']
            if command['order_id'] not in started or a['id'] in base['completed']:continue
            if a['end']>a['start']:return None
            view.state.timestamp=a['start'];view.start(a);view.complete(a)
        view.state.timestamp=e.state.timestamp
        return view.state
    def _configured_repair(self,record):
        if self.config.recover:
            self.stopped=False
            record['recovery']='explicit configured simulated repair; custody retained'
            record['recovery_at']=self.engine.state.timestamp
    def _settle_command(self,a):
        """Resume the same deterministic lifecycle, including a pending fault."""
        e=self.engine;oid='order/'+a['id']
        failed=not self.failure_used and self.config.fail_action_type==a['type']
        if failed:
            if not self.config.fail_after_start:raise ValueError('pre-start failure cannot have a physical start')
            due=a['start']+(a['end']-a['start'])//2
            if e.state.timestamp>due:raise ValueError('pending fault timestamp was skipped')
            if e.state.timestamp<due:e.advance(due,[])
            self.capture();self.deliver()
            self.hardware.fail(oid,now=e.state.timestamp,error='injected adapter fault; nonpreemptive drain')
            self.failure_used=True;self.stopped=True
            self.safe_stops.append(dict(timestamp=e.state.timestamp,reason='adapter error',order_id=oid,state=e.state.export(),poses=self.poses(),nonpreemptive=True))
        if a['end']>e.state.timestamp:e.advance(a['end'],[])
        status=self.hardware.status(oid).status
        if status=='started':self.hardware.complete(oid,now=e.state.timestamp)
        elif status=='failed':
            record=next(row for row in self.safe_stops if row.get('order_id')==oid and row['reason']=='adapter error')
            record.update(drained_at=e.state.timestamp,retained_state=e.state.export())
            self._configured_repair(record)
        self.deliver()
    def finish_active(self):
        """Recovery drains begun work before any new dispatch, never restarts it."""
        e=self.engine
        for a in sorted(list(e.state.active.values()),key=lambda a:a['end']):
            old=deepcopy(e.state)
            self._settle_command(a)
            self.capture();self.deliver()
            vid=a.get('vehicle_id')
            if vid:
                if a['type'] in {'MOVE','EMPTY_MOVE'}:
                    segments=deepcopy(self.pending_segments)
                    for s in segments:s.update(action_id=a['id'] if a['type']=='MOVE' else 'timeline/'+a['id'],job_id=a.get('job_id') if a['type']=='MOVE' else None)
                    self.paths.extend(segments)
                    if segments:self.positions[vid]=list(segments[-1]['end_position']);self.yaws[vid]=segments[-1]['end_yaw']
                    origin={'kind':'dock','id':a['origin_dock_id']} if a['type']=='MOVE' else a['origin']
                else:
                    self.paths.append(stationary(vid,self.positions[vid],self.yaws[vid],a['start'],a['end'],loaded=a['type'] in {'D','D_sink'},action_id=a['id'],job_id=a.get('job_id'),kind='SERVICE'))
                    origin=old.vehicles[vid]['location']
                self.timelines.append(dict(id=a['id'],type=a['type'],vehicle_id=vid,mission_id=a.get('mission_id'),action_id=a['id'] if a['type']!='EMPTY_MOVE' else None,start=a['start'],end=a['end'],origin=origin,destination=deepcopy(e.state.vehicles[vid]['location']),loaded=a['type'] in {'MOVE','D','D_sink'}))
        self.pending_segments=[]
    def bundle(self,plan):
        if self.engine.state.timestamp<self.instance.horizon:self.engine.advance(self.instance.horizon,[])
        self.deliver()
        self.engine.trace.status='COMPLETED'
        self.engine.trace.plan_hash=plan_digest(plan)
        from fms.validation.spacetime import trajectory_export
        return dict(instance=self.instance.model_dump(mode='json'),plan=plan,trace=self.engine.trace.model_dump(mode='json'),trajectories=trajectory_export(self.instance,plan,trace=self.engine.trace),
            config=self.config.model_dump(mode='json'),config_hash=digest(self.config),commands=self.hardware.commands(),acknowledgements=self.hardware.history(),
            observations=self.vision.history(),pending_observations=deepcopy(self.pending_observations),replans=deepcopy(self.replans),safe_stops=deepcopy(self.safe_stops),
            checkpoints=deepcopy(self.checkpoints),retries=deepcopy(self.retries),physical_actions=deepcopy(self.engine.intervals))
    def metrics(self,plan):
        from fms.visualization.metrics import metrics
        from fms.validation.spacetime import trajectory_export
        # Metrics bind the trace identity: the world (extended) instance under NEW_JOB.
        result=metrics(self.engine.trace,trajectory_export(self.world,plan,trace=self.engine.trace))
        ordinals=realization_ordinals(self.engine.trace.events)
        result.update(process_delay=sum(duration_delay(self.config,a,ordinals.get(a['id'])) for a in self.engine.intervals if a['type']=='PROCESS'),
            handling_delay=sum(duration_delay(self.config,a,ordinals.get(a['id'])) for a in self.engine.intervals if a['type'] not in {'PROCESS','MOVE','EMPTY_MOVE'}),
            replans=len(self.replans),retries=len(self.retries),safe_stops=len(self.safe_stops))
        if self.cancelled():
            # Effectively cancelled jobs never start; the makespan covers the jobs produced.
            result['makespan']=max((a['end'] for a in self.engine.intervals if a['type']=='D_sink'),default=0)
        return result


def run(instance,config=None,*,max_seconds=10.,max_events=100000,code_snapshot=None,checkpoint=None,repair=False,on_checkpoint=None,work_budget=None,pick_policy='oldest_request',vehicle_policy='nearest_free'):
    from fms.experiments.local import dispatch
    from fms.scheduling.replan import restore
    if checkpoint is not None:
        # restore authenticates the complete input before any field is trusted.
        c = restore(instance, checkpoint, repair=repair, max_events=max_events)
        recorded = c.engine.trace.code_snapshot
        if code_snapshot is not None and code_snapshot != recorded:
            raise ValueError('checkpoint code snapshot differs; explicit migration is unsupported')
        code_snapshot = recorded
    if code_snapshot is None:
        from fms.orchestration.snapshot import build_snapshot
        code_snapshot=build_snapshot()
    if checkpoint is None:
        c = Controller(instance, config, code_snapshot=code_snapshot)
    c.on_checkpoint = on_checkpoint
    # work_budget (D-04 S1): deterministic work units decide the TIMEOUT instead of max_seconds.
    receipt=dispatch(instance,controller=c,max_seconds=max_seconds,max_events=max_events,code_snapshot=code_snapshot,work_budget=work_budget,pick_policy=pick_policy,vehicle_policy=vehicle_policy)
    receipt.update(config=c.config.model_dump(mode='json'),actual_trace=c.engine.trace.model_dump(mode='json'),
        observations=c.vision.history(),pending_observations=c.pending_observations,commands=c.hardware.commands(),acknowledgements=c.hardware.history(),
        replans=c.replans,safe_stops=c.safe_stops,checkpoints=c.checkpoints,retries=c.retries,checkpoint=c.checkpoint())
    if receipt['status']!='FEASIBLE':
        receipt['actual_trace']['status']=receipt['status']
        if not receipt['safe_stops']:
            receipt['safe_stops'].append(dict(timestamp=c.engine.state.timestamp,reason=receipt['status'],state=c.engine.state.export(),poses=c.poses(),nonpreemptive=True))
    if receipt['status']!='FEASIBLE':
        from fms.validation.perturbations import verify_hold
        receipt['safe_stop_report'] = verify_hold(instance, receipt['checkpoint'])
        if not receipt['safe_stop_report']['valid']:
            receipt['status']='SAFE_STOP_FAILED'
            receipt['actual_trace']['status']='SAFE_STOP_FAILED'
            receipt['diagnostics'].extend(receipt['safe_stop_report']['diagnostics'])
    return receipt
