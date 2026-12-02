"""Deterministic SVG of executed actions, physical waits and reservations."""
from html import escape


def _bars(trace, segments, window_end):
    spatial_vehicles = {segment['vehicle_id'] for segment in segments}
    actions = {event['action']['id']: event['action']
               for event in trace['events'] if event['type'] == 'END'}
    if window_end is not None:
        for event in trace['events']:
            if event['type'] == 'START' and event['timestamp'] < window_end:
                action = event['action']
                actions.setdefault(action['id'], dict(action, end=min(window_end, action['end'])))
    for action in actions.values():
        for resource in action.get('resources', []):
            kind, ident = resource['kind'], resource['id']
            if kind != 'vehicle' or ident not in spatial_vehicles:
                yield f'{kind}:{ident}', action['start'], action['end'], action['type']
    for segment in segments:
        yield f"vehicle:{segment['vehicle_id']}", segment['start'], segment['end'], segment['type']

    snapshots = [trace['initial_state'], *trace['snapshots']]
    for state, following in zip(snapshots, snapshots[1:]):
        start, end = state['timestamp'], following['timestamp']
        if start == end:
            continue
        for mid, owner in state['machines'].items():
            if owner:
                yield f'machine occupation:{mid}', start, end, 'OCCUPIED'
        for bid, buffer in state['buffers'].items():
            if buffer['reservations']:
                yield f'buffer:{bid}', start, end, 'RESERVED ' + ','.join(buffer['reservations'])
        for vid, vehicle in state['vehicles'].items():
            where = vehicle['location']
            if vid not in spatial_vehicles and vehicle['active'] is None:
                yield f'vehicle:{vid}', start, end, 'WAIT'
            if where['kind'] in {'dock', 'parking'}:
                yield f"{where['kind']}:{where['id']}", start, end, vid


def gantt(trace, *, window_end=None, segments=(), releases=(), seconds_per_tick=None, validated=False):
    trace = trace.model_dump() if hasattr(trace, 'model_dump') else trace
    bars = list(_bars(trace, segments, window_end))
    if window_end is None:
        end = max((bar[2] for bar in bars), default=1)
    else:
        end = window_end
        bars = [(row, start, min(finish, end), label) for row, start, finish, label in bars
                if start < end or start == finish == end]
    rows = {row: index for index, row in enumerate(sorted({bar[0] for bar in bars}))}
    height = 65 + 30 * len(rows)

    def x_at(tick):
        return 250 + 800 * (tick / end) if end else 250

    title = 'Validated spatial replay' if validated else 'Temporal replay — geometry not validated'
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{height}" '
        f'viewBox="0 0 1100 {height}" data-end-tick="{end}" role="img" aria-label="{title}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="10" y="20">{title}</text>',
    ]
    for tick in releases:
        if 0 < tick <= end:
            point = x_at(tick)
            out.append(f'<line x1="{point:.3f}" x2="{point:.3f}" y1="29" y2="{height - 23}" '
                       f'stroke="#aebac4" stroke-dasharray="3 3"><title>Liberación · {tick:g} ticks</title></line>')
    for row, index in rows.items():
        out.append(f'<text x="8" y="{55 + index * 30}" font-size="12">{escape(row)}</text>')
    for row, start, finish, label in bars:
        y = 38 + rows[row] * 30
        x = x_at(start)
        width = max(1, x_at(finish) - x)
        color = '#ddd' if label == 'WAIT' else '#70b7d8' if label == 'PROCESS' else '#a0c88b' if label.startswith('RESERVED') else '#d6ad77'
        out.append(f'<rect x="{x:.3f}" y="{y}" width="{width:.3f}" height="20" fill="{color}" stroke="white" '
                   f'data-resource="{escape(row)}" data-start-tick="{start}" data-end-tick="{finish}">'
                   f'<title>{escape(label)} [{start},{finish})</title></rect>')
    suffix = f' · {end * seconds_per_tick:g} s simulados' if seconds_per_tick is not None else ''
    if end:
        out.append(f'<text x="250" y="{height - 5}">0</text>')
    out.append(f'<text x="{1050 if end else 250}" y="{height - 5}" text-anchor="{"end" if end else "start"}">'
               f'{end:g} ticks{suffix}</text></svg>')
    return '\n'.join(out)
