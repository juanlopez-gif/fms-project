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
