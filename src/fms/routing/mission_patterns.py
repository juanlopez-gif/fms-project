"""Mission assignment and order proposals for a fixed production selection."""
from collections import defaultdict, deque
from dataclasses import dataclass
from math import dist

from fms.domain.units import ticks, travel_ticks
from fms.routing.graph import endpoint_positions
from fms.scheduling.fleet_model import initial, loc


def reference(location):
    return location['kind'] + ':' + location['id']


def duration(action):
    return action['end'] - action['start']


@dataclass(frozen=True)
class Mission:
    job: str
    load: dict
    move: dict
    unload: dict
    release: int
    processing_gap: int

    @property
    def ident(self):
        return self.move['mission_id']

    @property
    def origin(self):
        return reference(loc('dock', self.move['origin_dock_id']))

    @property
    def destination(self):
        return reference(loc('dock', self.move['destination_dock_id']))


@dataclass(frozen=True)
class MissionInsertion:
    pattern: tuple
    mission_id: str
    source: int
    target: int


class MissionPatterns:
    """Propose search patterns, and rank them using an inexpensive surrogate.

    The ranking ignores shared resources, orientations, traffic and obstacles.
    Neither the ranks nor failure to sample a pattern are certificates.
    """

    def __init__(self, instance, actions):
        self.instance = instance
        self.unit = instance.time_unit.seconds_per_tick
        self.vehicles = tuple(sorted(instance.vehicles, key=lambda v: v.id))
        actions_by_operation = {(a['job_id'], a.get('operation_id'), a['type']): a for a in actions
                                if a['type'] != 'MOVE'}
        moves = {a['mission_id']: a for a in actions if a['type'] == 'MOVE'}
        self.chains = {}
        self.compatible = {}
        self.missions = {}
        for job in sorted(instance.jobs, key=lambda job: job.id):
            def action(operation, kind):
                return actions_by_operation[job.id, operation, kind]

            chain = []
            load = action(None, 'C_source')
            gap = 0
            for operation in [*job.operations, None]:
                unload = action(operation.id, 'D') if operation else action(None, 'D_sink')
                mission = Mission(job.id, load, moves[load['mission_id']], unload,
                                  ticks(job.release, self.unit), gap)
                chain.append(mission.ident)
                self.missions[mission.ident] = mission
                self.compatible[mission.ident] = tuple(
                    index for index, vehicle in enumerate(self.vehicles)
                    if job.load_class in vehicle.compatible_load_classes
                )
                if operation:
                    load = action(operation.id, 'C')
                    gap = sum(duration(action(operation.id, kind)) for kind in ('L', 'PROCESS', 'U'))
            self.chains[job.id] = tuple(chain)
        self.points = tuple(endpoint_positions(instance, vehicle) for vehicle in self.vehicles)
        self.initial = tuple(reference(initial(vehicle)) for vehicle in self.vehicles)
        self.availability = tuple(ticks(v.availability, self.unit) for v in self.vehicles)
        self.travel = {}

    def motion_ticks(self, index, origin, destination):
        key = index, origin, destination
        if key not in self.travel:
            points = self.points[index]
            self.travel[key] = travel_ticks(points[origin], points[destination],
                                            self.vehicles[index].profile.speed, self.unit)
        return self.travel[key]

    def mission_duration(self, index, mission):
        return (duration(mission.load) + self.motion_ticks(index, mission.origin, mission.destination)
                + duration(mission.unload))

    def from_plan(self, plan):
        by_vehicle = {s.vehicle_id: tuple(s.mission_ids) for s in plan.vehicle_sequences}
        return tuple(by_vehicle[v.id] for v in self.vehicles)

    @property
    def small_order_domain(self):
        return len(self.missions) <= 4 and len(self.vehicles) <= 2

    def small_orders(self):
        """Enumerate compatible carrier orders induced by piece precedence."""
        if not self.small_order_domain:
            raise ValueError('order enumeration requires at most four missions and two vehicles')
        chains = tuple(self.chains.values())
        cursors = [0] * len(chains)
        sequences = [[] for _ in self.vehicles]
        seen = set()

        def visit(remaining):
            if remaining == 0:
                pattern = tuple(map(tuple, sequences))
                if pattern not in seen:
                    seen.add(pattern)
                    yield pattern
                return
            for job, chain in enumerate(chains):
                cursor = cursors[job]
                if cursor == len(chain):
                    continue
                mission = chain[cursor]
                cursors[job] += 1
                for vehicle in self.compatible[mission]:
                    sequences[vehicle].append(mission)
                    yield from visit(remaining - 1)
                    sequences[vehicle].pop()
                cursors[job] -= 1

        yield from visit(len(self.missions))

    def greedy(self, policy):
        """Advance the next available piece against the next available vehicle."""
        sequences = [[] for _ in self.vehicles]
        availability, pose = list(self.availability), list(self.initial)
        active = {job: 0 for job in self.chains}
        completion = {}
        while active:
            next_options = []
            for job, ordinal in active.items():
                chain = self.chains[job]
                ident = chain[ordinal]
                mission = self.missions[ident]
                ready = mission.release if ordinal == 0 else completion[job] + mission.processing_gap
                for index in self.compatible[ident]:
                    empty = self.motion_ticks(index, pose[index], mission.origin)
                    start = max(ready, availability[index] + empty)
                    end = start + self.mission_duration(index, mission)
                    if policy == 'earliest_pickup':
                        score = start, end, empty
                    elif policy == 'long_processing_first':
                        tail = sum(self.missions[mid].processing_gap for mid in chain[ordinal + 1:])
                        score = start, -tail, end, empty
                    else:
                        score = end, start, empty
                    next_options.append((score, ordinal, ident, index, end))
            if not next_options:
                return None
            _, _, ident, index, end = min(next_options)
            mission = self.missions[ident]
            sequences[index].append(ident)
            availability[index], pose[index] = end, mission.destination
            completion[mission.job] = end
            ordinal = active[mission.job] + 1
            if ordinal == len(self.chains[mission.job]):
                del active[mission.job]
            else:
                active[mission.job] = ordinal
        return tuple(map(tuple, sequences))

    def estimate(self, pattern):
        """Retain only acyclic order proposals and estimate their primary score."""
        owner = {mid: i for i, chain in enumerate(pattern) for mid in chain}
        if any(mid not in owner or owner[mid] not in indexes for mid, indexes in self.compatible.items()):
            return None
        starts = dict.fromkeys(owner, 0)
        indegree = dict.fromkeys(owner, 0)
        successors = defaultdict(list)
        durations = {mid: self.mission_duration(i, self.missions[mid]) for mid, i in owner.items()}
        motion = sum(self.motion_ticks(i, self.missions[mid].origin, self.missions[mid].destination)
                     for mid, i in owner.items())

        def add(left, right, delay):
            successors[left].append((right, durations[left] + delay))
            indegree[right] += 1

        for chain in self.chains.values():
            starts[chain[0]] = self.missions[chain[0]].release
            for left, right in zip(chain, chain[1:]):
                add(left, right, self.missions[right].processing_gap)
        for index, chain in enumerate(pattern):
            if not chain:
                continue
            empty = self.motion_ticks(index, self.initial[index], self.missions[chain[0]].origin)
            motion += empty
            starts[chain[0]] = max(starts[chain[0]], self.availability[index] + empty)
            for left, right in zip(chain, chain[1:]):
                empty = self.motion_ticks(index, self.missions[left].destination, self.missions[right].origin)
                motion += empty
                add(left, right, empty)
            if self.vehicles[index].terminal_parking_id:
                parking = reference(loc('parking', self.vehicles[index].terminal_parking_id))
                motion += self.motion_ticks(index, self.missions[chain[-1]].destination, parking)
        ready = deque(mid for mid in owner if indegree[mid] == 0)
        scheduled = 0
        while ready:
            mid = ready.popleft()
            scheduled += 1
            for next_mid, delay in successors[mid]:
                starts[next_mid] = max(starts[next_mid], starts[mid] + delay)
                indegree[next_mid] -= 1
                if indegree[next_mid] == 0:
                    ready.append(next_mid)
        if scheduled != len(owner):
            return None
        makespan = max(starts[chain[-1]] + durations[chain[-1]] for chain in self.chains.values())
        return makespan, motion

    def insertions(self, pattern):
        """Relocate a mission or insert it between another vehicle's successors."""
        for source, chain in enumerate(pattern):
            for index, mid in enumerate(chain):
                removed = chain[:index] + chain[index + 1:]
                for target in self.compatible[mid]:
                    target_chain = removed if source == target else pattern[target]
                    for insertion in range(len(target_chain) + 1):
                        if source == target and insertion == index:
                            continue
                        next_pattern = list(pattern)
                        next_pattern[source] = removed
                        next_pattern[target] = target_chain[:insertion] + (mid,) + target_chain[insertion:]
                        yield MissionInsertion(tuple(next_pattern), mid, source, target)
