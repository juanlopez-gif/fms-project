"""Reconstruct the controller's stored fleet timeline and motion ownership from events."""
from bisect import bisect_right
from collections import defaultdict

from fms.validation.spatial import waiting_cargo_mismatches


def issued_policy_counter(commands):
    """Historical dispatches may skip IDs for discarded intents, but never reuse or reverse one."""
    highest = 0
    for command in commands:
        aid = command['action_id']
        if not aid.startswith('policy/'):
            continue
        number = int(aid.removeprefix('policy/'))
        if aid != f'policy/{number}' or number <= highest:
            raise ValueError('policy order IDs must increase in submission order')
        highest = number
    return highest


def _locations(action):
    if action['type'] == 'MOVE':
        return ({'kind': 'dock', 'id': action['origin_dock_id']},
                {'kind': 'dock', 'id': action['destination_dock_id']})
    if action['type'] == 'EMPTY_MOVE':
        return action['origin'], action['destination']
    sites = [r['id'] for r in action['resources'] if r['kind'] == 'dock']
    if len(sites) != 1:
        raise ValueError('completed vehicle service requires exactly one dock')
    dock = {'kind': 'dock', 'id': sites[0]}
    return dock, dock


def _check_legacy_waits(rows, checkpoint, completed):
    """Older terminal checkpoints included exporter-generated dwell in their timelines."""
    states = [checkpoint['trace']['initial_state'], *checkpoint['trace']['snapshots']]
    ticks = [s['timestamp'] for s in states]
    occupied = defaultdict(list)
    for a in [*completed, *checkpoint['state']['active'].values()]:
        if a.get('vehicle_id'):
            occupied[a['vehicle_id']].append((a['start'], a['end']))
    for row in rows:
        vid, start, end = row['vehicle_id'], row['start'], row['end']
        if not 0 <= start < end <= checkpoint['state']['timestamp']:
            raise ValueError('checkpoint wait exceeds its confirmed time')
        vehicle = states[bisect_right(ticks, start) - 1]['vehicles'][vid]
        if (row.get('mission_id') is not None or row.get('action_id') is not None
                or row['origin'] != vehicle['location'] or row['destination'] != vehicle['location']
                or row['loaded'] is not (vehicle['cargo'] is not None)):
            raise ValueError('checkpoint wait disagrees with recorded location or custody')
        if any(start < other_end and other_start < end for other_start, other_end in occupied[vid]):
            raise ValueError('checkpoint wait overlaps a physical interval or another wait')
        occupied[vid].append((start, end))


def check_checkpoint_records(checkpoint):
    """Validate all resumable timeline fields and separate completed from pending geometry."""
    trace = checkpoint['trace']
    completed = [e['action'] for e in trace['events'] if e['type'] == 'END' and e['action'].get('vehicle_id')]
    rows = checkpoint['timelines']
    finished = [r for r in rows if r['type'] != 'WAIT']
    if len({r['id'] for r in rows}) != len(rows) or len(finished) != len(completed):
        raise ValueError('checkpoint timeline coverage differs')
    completed_links = set()
    for a, row in zip(completed, finished):
        origin, destination = _locations(a)
        empty = a['type'] == 'EMPTY_MOVE'
        expected = dict(id=a['id'], vehicle_id=a['vehicle_id'], type=a['type'], start=a['start'], end=a['end'],
                        action_id=None if empty else a['id'], mission_id=a.get('mission_id'),
                        loaded=a['type'] in {'MOVE', 'D', 'D_sink'}, origin=origin, destination=destination)
        if any(row.get(key) != value for key, value in expected.items()) or row['loaded'] is not expected['loaded']:
            raise ValueError('checkpoint timeline differs from completed action '+a['id'])
        completed_links.add('timeline/'+a['id'] if empty else a['id'])
    waits = [r for r in rows if r['type'] == 'WAIT']
    if waits:
        _check_legacy_waits(waits, checkpoint, completed)
    legacy_segments = []
    for segment in checkpoint['paths']:
        aid = segment.get('action_id')
        if aid is None and segment['type'] == 'WAIT' and segment['end'] <= checkpoint['state']['timestamp']:
            legacy_segments.append(segment)
        elif aid not in completed_links:
            raise ValueError('checkpoint path is not owned by a completed action')
    if legacy_segments and any(waiting_cargo_mismatches(legacy_segments, trace)):
        raise ValueError('checkpoint waiting path differs from historical custody')
    active_moves = {a['vehicle_id']:a for a in checkpoint['state']['active'].values()
                    if a['type'] in {'MOVE','EMPTY_MOVE'}}
    pending = defaultdict(list)
    for segment in checkpoint['pending_segments']:
        vid = segment['vehicle_id']
        action = active_moves.get(vid)
        if action is None:
            raise ValueError('pending route has no active movement for '+vid)
        link = action['id'] if action['type'] == 'MOVE' else 'timeline/'+action['id']
        if (segment.get('action_id') not in (None, link)
                or segment.get('job_id') not in (None, action.get('job_id'))
                or segment['loaded'] is not (action['type'] == 'MOVE')):
            raise ValueError('pending route ownership or cargo differs from its active movement')
        pending[vid].append(segment)
    return pending


def check_controller_receipts(data):
    """Reconcile retry and observation counts against the deterministic adapter lifecycle."""
    config = data['config']
    trace = data['trace']
    now = data.get('timestamp', trace['snapshots'][-1]['timestamp'] if trace['snapshots'] else 0)
    begun = {e['action']['id'] for e in trace['events'] if e['type'] == 'START'}
    failed = {ack['order_id'] for ack in data['acknowledgements'] if ack['status'] == 'failed'}
    retries = []
    captures = {}
    for command in data['commands']:
        order, action = command['order_id'], command['payload']
        start, end = action['start'], action['end']
        if config['duplicate_submit']:
            retries.append(dict(order_id=order, timestamp=start, reason='duplicate', reconciled_status='accepted'))
        if action['id'] not in begun:
            continue
        midpoint = start + (end-start)//2
        if midpoint > now:
            continue
        if config['lost_ack']:
            status = 'started' if end > start else 'failed' if order in failed else 'completed'
            retries.append(dict(order_id=order, timestamp=midpoint, reason='ack_lost', reconciled_status=status))
        if end > start or order in failed:
            captures.setdefault(midpoint, (action['id'], end == start))
    if data['retries'] != retries:
        raise ValueError('retry history differs from the configured submissions and acknowledgements')
    delivered = [row['observation'] for row in data['observations']]
    pending = data.get('pending_observations', [])
    if any(o['received_at'] <= now for o in pending):
        raise ValueError('observation still pending after its delivery time')
    all_observations = delivered + pending
    if len(all_observations) != len(captures):
        raise ValueError('observation coverage differs from physical capture times')
    seen = set()
    for observation in all_observations:
        tick = observation['captured_at']
        if tick not in captures or tick in seen or observation['observation_id'] != f'observation/{tick}':
            raise ValueError('observation identity differs from its unique physical capture')
        action_id, instantaneous = captures[tick]
        state = observation['state']['physical']
        if action_id not in state['completed' if instantaneous else 'active']:
            raise ValueError('observation state differs from the action present at capture')
        seen.add(tick)
    stop_reasons = {'adapter error', 'command rejected before physical start', 'explicit simulated repair'}
    if any(row['reason'] not in stop_reasons for row in data['safe_stops']):
        raise ValueError('controller stop record lacks a matching fault or repair')
