"""Derive display limits without changing the simulation evidence."""
from collections import Counter


MOTION = frozenset({'MOVE', 'EMPTY_MOVE'})
ACTIVE_SEGMENTS = MOTION | {'TURN', 'SERVICE'}


def playback_window(instance, trajectories, trace, report):
    horizon = trajectories['horizon']
    last_state = max(
        state['timestamp']
        for state in [trace['initial_state'], *trace.get('snapshots', [])]
    )
    completed = [
        event['action'] for event in trace.get('events', [])
        if event['type'] == 'END' and event['timestamp'] <= last_state
    ]
    deliveries = [action for action in completed if action['type'] == 'D_sink']
    jobs = Counter(job['id'] for job in instance['jobs'])
    trace_complete = trace.get('status') == 'COMPLETED'
    makespan = (
        max((action['end'] for action in deliveries), default=0)
        if (deliveries or trace_complete) and Counter(action['job_id'] for action in deliveries) == jobs
        else None
    )
    success = bool(report.get('executable') and trace_complete and makespan is not None)
    operational_end = None
    if success:
        segments = trajectories['segments']
        linked = {
            (segment['vehicle_id'], segment['action_id'])
            for segment in segments if segment.get('action_id') is not None
        }
        # A temporal move can hold a route through H after physically parking.
        # Its linked segments delimit actual movement and keep its waits visible.
        activity = [
            action['end'] for action in completed if action['type'] != 'WAIT'
            and (action['type'] not in MOTION or (action.get('vehicle_id'), action['id']) not in linked)
        ]
        activity.extend(segment['end'] for segment in segments if segment['type'] in ACTIVE_SEGMENTS)
        operational_end = max([makespan, *activity])

    visual_end = min(last_state, horizon, operational_end if success else horizon)
    return dict(horizon=horizon, makespan=makespan, operational_end=operational_end,
                last_state=last_state, visual_end=visual_end, complete=success,
                full_horizon_available=success and visual_end < horizon <= last_state)
