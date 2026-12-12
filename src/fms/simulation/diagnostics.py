"""Conservative blocker classification: a timeout is never a deadlock proof."""
def classify_block(pending, *, future_events=(), budget_exhausted=False, wait_for=None, alternatives_exhausted=False):
    graph=wait_for or {}
    status='BUDGET_EXHAUSTED' if budget_exhausted else 'TEMPORARY_BLOCK' if future_events else 'STALLED_ENGINE'
    def cycle(node,path):
        if node in path:return path[path.index(node):]+[node]
        for other in graph.get(node,[]):
            found=cycle(other,path+[node])
            if found:return found
        return []
    witness=next((c for n in graph if (c:=cycle(n,[]))),[])
    if status=='STALLED_ENGINE' and witness and alternatives_exhausted:status='DEADLOCK'
    return dict(status=status,pending=pending,wait_for=graph,cycle=witness,future_events=list(future_events),alternatives_exhausted=alternatives_exhausted)


def classify_dispatch_wait(engine, pending, *, exclude=()):
    """Certify a closed set of jobs from necessary custody dependencies.

    Every admissible next transition for a certified piece needs a resource
    held by the closed set. Unmodelled conditions and unowned alternatives
    leave the result inconclusive. This describes this serial policy only.
    Jobs in ``exclude`` (e.g. cancelled orders) never wait and are never certified.
    """
    state = engine.state
    alternatives = {}
    for jid, piece in state.pieces.items():
        if jid in exclude:
            continue
        job = engine.jobs[jid]
        stage = piece['stage']
        choices = []
        if stage in {'C', 'C_source'}:
            for vid, vehicle in state.vehicles.items():
                if job.load_class in engine.vs[vid].compatible_load_classes:
                    owner = vehicle['cargo']
                    choices.append(('vehicle:' + vid, [owner] if owner else []))
        elif stage == 'L':
            mid = piece['machine']
            owner = state.machines[mid]
            choices.append(('machine:' + mid, [owner] if owner else []))
        elif stage in {'D', 'U'}:
            if stage == 'U':
                buffers = [engine.ms[piece['machine']].out_buffer]
            else:
                dock = state.vehicles[piece['location']['id']]['location']
                buffers = [engine.ms[alt.machine_id].in_buffer
                           for alt in job.operations[piece['index']].alternatives
                           if dock == {'kind': 'dock', 'id': engine.ms[alt.machine_id].dock}]
            for bid in sorted(set(buffers)):
                owners = state.buffers[bid]['reservations']
                choices.append(('buffer:' + bid, owners if len(owners) == engine.bs[bid].capacity else []))
        if stage != 'DONE':
            alternatives[jid] = {resource: list(owners) for resource, owners in choices}

    # A resource with multiple holders can become available when *any* holder
    # progresses. A job with multiple choices can progress through *any* choice.
    closed = set(alternatives)
    while closed:
        retained = {jid for jid in closed if alternatives[jid] and
                    all(owners and set(owners) <= closed for owners in alternatives[jid].values())}
        if retained == closed:
            break
        closed = retained
    graph = {}
    for jid in sorted(closed):
        piece = 'piece:' + jid
        graph[piece] = sorted(alternatives[jid])
        for resource, owners in alternatives[jid].items():
            graph[resource] = sorted('piece:' + owner for owner in owners)
    proof = classify_block(pending, wait_for=graph, alternatives_exhausted=bool(closed))
    proof.update(scope='serial dispatch, current custody, all compatible vehicles and admissible destination buffers',
                 alternatives=alternatives, closed_jobs=sorted(closed))
    return proof


DOCK_WAIT_SCOPE = 'política S1: despacho voraz serial; un AMR solo se mueve para recoger o con su pieza; destinos retenidos por AMR parados'


def dock_wait_certificate(engine, instance, positions, pending, *, exclude=()):
    """D-04 (amendment P13-T10) ``dock_wait`` certificate of a stop of S1 (producer side).

    For every unfinished, uncancelled piece and every AMR, its choices under the S1 rules and the node
    that blocks each one: a piece on board (``piece:<id>``) or the stopped AMR whose pose holds the
    destination dock (``vehicle:<id>``, within the sum of radii plus margins plus tolerance of the dock
    endpoint). Custody of machines and buffers (L/D/U) as ``classify_dispatch_wait``; any other stage is
    a free choice. ``closed`` lists the pieces of the largest closed set. Only the independent
    ``fms.validation.order_deadlock.verify_dock_deadlock`` decides whether the certificate is accepted.
    """
    from math import dist
    state = engine.state
    exclude = set(exclude)
    radius = {v.id: v.profile.radius + v.profile.margin for v in instance.vehicles}
    tol = max(1e-8, instance.spatial_config.tolerance)
    dock_at = {d.id: list(d.position) for d in instance.docks}

    def holder(vid, dock):
        for w in sorted(positions):
            if w != vid and dist(positions[w], dock_at[dock]) <= radius[vid] + radius[w] + tol:
                return ['vehicle:' + w]
        return []

    def at(vid, dock):
        return state.vehicles[vid]['location'] == {'kind': 'dock', 'id': dock}

    def pickup_dock(piece):
        return instance.layout.source_dock_id if piece['stage'] == 'C_source' else engine.ms[piece['machine']].dock

    left = sorted(jid for jid in pending if jid not in exclude)
    alternatives = {}
    for jid in left:
        piece, job, stage = state.pieces[jid], engine.jobs[jid], state.pieces[jid]['stage']
        rows = []
        if stage in {'C', 'C_source'}:
            dock = pickup_dock(piece)
            for vid in sorted(state.vehicles):
                if job.load_class not in engine.vs[vid].compatible_load_classes:
                    continue
                cargo = state.vehicles[vid]['cargo']
                rows.append(('vehicle:' + vid, ['piece:' + cargo] if cargo else [] if at(vid, dock) else holder(vid, dock)))
        elif stage == 'MOVE':
            vid, idx = piece['location']['id'], piece['index']
            docks = [instance.layout.sink_dock_id] if idx == len(job.operations) else \
                [engine.ms[a.machine_id].dock for a in job.operations[idx].alternatives]
            for dock in sorted(set(docks)):
                rows.append(('dock:' + dock, [] if at(vid, dock) else holder(vid, dock)))
        elif stage == 'L':
            owner = state.machines[piece['machine']]
            rows.append(('machine:' + piece['machine'], ['piece:' + owner] if owner else []))
        elif stage in {'D', 'U'}:
            if stage == 'U':
                buffers = [engine.ms[piece['machine']].out_buffer]
            else:
                where = state.vehicles[piece['location']['id']]['location']
                buffers = [engine.ms[a.machine_id].in_buffer for a in job.operations[piece['index']].alternatives
                           if where == {'kind': 'dock', 'id': engine.ms[a.machine_id].dock}]
            for bid in sorted(set(buffers)):
                owners = state.buffers[bid]['reservations']
                rows.append(('buffer:' + bid, sorted('piece:' + o for o in owners) if len(owners) == engine.bs[bid].capacity else []))
        else:
            rows.append(('stage:' + stage, []))
        alternatives['piece:' + jid] = [dict(choice=c, blocked_by=b) for c, b in rows]
    for vid in sorted(state.vehicles):
        cargo = state.vehicles[vid]['cargo']
        if cargo:
            rows = [('piece:' + cargo, ['piece:' + cargo])]
        else:
            rows = []
            for jid in left:
                piece = state.pieces[jid]
                if piece['stage'] in {'C', 'C_source'} and engine.jobs[jid].load_class in engine.vs[vid].compatible_load_classes:
                    dock = pickup_dock(piece)
                    rows.append(('pickup:' + jid, [] if at(vid, dock) else holder(vid, dock)))
        alternatives['vehicle:' + vid] = [dict(choice=c, blocked_by=b) for c, b in rows]
    closed = set(alternatives)
    while True:
        kept = {n for n in closed if (alternatives[n] or n.startswith('vehicle:'))
                and all(r['blocked_by'] and set(r['blocked_by']) <= closed for r in alternatives[n])}
        if kept == closed:
            break
        closed = kept
    return dict(kind='dock_wait', schema_version=1, strategy='S1', tick=state.timestamp,
                completed=sorted(state.completed), active=sorted(state.active), pending_jobs=list(left),
                closed=sorted(n[len('piece:'):] for n in closed if n.startswith('piece:')),
                alternatives=alternatives, scope=DOCK_WAIT_SCOPE)
