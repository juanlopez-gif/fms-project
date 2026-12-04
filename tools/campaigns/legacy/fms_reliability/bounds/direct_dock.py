"""Separate cross-kind contacts without introducing pairwise order variables."""
from collections import defaultdict
from itertools import combinations

from fms.routing.mission_bounds import MISSION_STAGE


def add_mixed_contact(model, pair, other, successor):
    kind, present, action = pair
    other_kind, other_present, other_action = other
    same_mission = action['mission_id'] == other_action['mission_id']
    if kind == 'load' and other_kind == 'unload' and same_mission:
        return 0
    arcs = (successor.get((action['mission_id'], other_action['mission_id']), ())
            if kind == 'unload' and other_kind == 'load' else ())
    model.add(action['end'] != other_action['start']).only_enforce_if(
        [present, other_present, *(arc.Not() for arc in arcs)]
    )
    return 1


def add_mixed_contacts(instance, built):
    """Reuse C1 half-open capacity and forbid physically impossible endpoint ties."""
    model = built.model
    if any(dock.capacity != 1 for dock in instance.docks):
        raise ValueError('direct mixed contacts require unit C1 dock capacities')
    visits = defaultdict(list)
    for present, action in built.exports:
        kind = MISSION_STAGE.get(action['type'])
        if kind in {'load', 'unload'}:
            dock = next(row['id'] for row in action['resources'] if row['kind'] == 'dock')
            visits[dock].append((kind, present, action))

    successor = defaultdict(list)
    for index, variable in enumerate(model.proto.variables):
        if variable.name.startswith('successor:'):
            _, _, before, after = variable.name.split(':')
            previous, following = built.missions[int(before)]['id'], built.missions[int(after)]['id']
            successor[previous, following].append(model.get_bool_var_from_proto_index(index))

    rows = 0
    for dock_visits in visits.values():
        for pair, other in combinations(dock_visits, 2):
            if pair[0] != other[0]:
                rows += add_mixed_contact(model, pair, other, successor)
                rows += add_mixed_contact(model, other, pair, successor)
    return rows
