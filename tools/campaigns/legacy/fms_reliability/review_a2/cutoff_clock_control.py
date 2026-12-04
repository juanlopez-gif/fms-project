import json
from pathlib import Path
from time import get_clock_info


HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def read(path):
    return json.loads(path.read_text())


def main():
    search_clock = get_clock_info('monotonic')
    wrapper_clock = get_clock_info('perf_counter')
    assert search_clock.implementation == wrapper_clock.implementation
    audit = read(HERE / 'operational.json')
    bounds = {}
    for name in audit['comparisons']:
        case = BASE / name
        result = read(case / 'result.json')
        search_seconds = read(case / 'plan.json')['runtime']
        event_seconds = result['last_validated_by_cutoff']['elapsed_seconds']
        # Preamble and post-search return time are nonnegative and together
        # cannot exceed the difference between these nested timers.
        overhead = result['planning_wall_seconds'] - search_seconds
        latest = event_seconds + overhead
        assert 0 <= overhead and latest <= 90
        bounds[name] = dict(replay_seconds=event_seconds, wrapper_overhead_upper_seconds=overhead,
                            replay_wall_upper_seconds=latest)
    output = dict(clock=search_clock.implementation, checks=bounds)
    (HERE / 'cutoff_clock.json').write_text(json.dumps(output, indent=2, sort_keys=True) + '\n')
    print(json.dumps(output, sort_keys=True))


if __name__ == '__main__':
    main()
