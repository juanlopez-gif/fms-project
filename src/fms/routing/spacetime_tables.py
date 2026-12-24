"""Shared pairwise collision tables for the joint space-time reference model.

For an ordered vehicle pair (a, b) with transition lists T_a and T_b, every
transition pair (i, j) gets the integer code i * |T_b| + j.  The forbidden
pairs (those for which ``spacetime_model.conflict`` holds) are stored once as
maximal runs of consecutive codes.  Each tick then needs only one key variable
k_t = tr_a[t] * |T_b| + tr_b[t] and one unit interval [k_t, k_t + 1) inside a
single cumulative constraint shared by all ticks (see
docs/math/p15-shared-collision-table.md).
"""


class CollisionTable:
    """Forbidden transition pairs of one ordered vehicle pair, as code runs."""

    def __init__(self, size_a, size_b, runs):
        self.size_a = size_a
        self.size_b = size_b
        # Sorted, disjoint, non-adjacent half-open runs [start, end) of codes.
        self.runs = tuple(runs)

    def __bool__(self):
        return bool(self.runs)

    def forbidden_pairs(self):
        """Decode the stored runs into (index_a, index_b) pairs, each once."""
        for start, end in self.runs:
            for code in range(start, end):
                yield divmod(code, self.size_b)

    def add_to_model(self, model, steps_a, steps_b, name):
        """Forbid every stored pair at every tick with one shared cumulative.

        Fixed run intervals have demand H and tick intervals demand 1 under
        capacity H: a tick key inside a run would raise the load to H + 1,
        whereas the H tick intervals alone never exceed H.
        """
        horizon = len(steps_a)
        if not self.runs or horizon == 0:
            return
        if len(steps_b) != horizon:
            raise ValueError('collision table needs equal step counts')
        top = self.size_a * self.size_b - 1
        intervals = []
        demands = []
        for start, end in self.runs:
            intervals.append(model.new_fixed_size_interval_var(start, end - start, f'{name}:run'))
            demands.append(horizon)
        for t in range(horizon):
            key = model.new_int_var(0, top, f'{name}:key:{t}')
            model.add(key == steps_a[t] * self.size_b + steps_b[t])
            intervals.append(model.new_fixed_size_interval_var(key, 1, f'{name}:tick:{t}'))
            demands.append(1)
        model.add_cumulative(intervals, demands, horizon)


def collision_table(transitions_a, transitions_b, radius, tolerance, check=None):
    """Table of pairs (i, j) with conflict(transitions_a[i], transitions_b[j])."""
    # Late lookup: same predicate object as spacetime_model.conflict at call time.
    from fms.routing import spacetime_model
    conflict = spacetime_model.conflict
    size_b = len(transitions_b)
    runs = []
    start = end = None
    for ai, a in enumerate(transitions_a):
        if check is not None:
            check()
        base = ai * size_b
        for bi, b in enumerate(transitions_b):
            if check is not None and bi % 32 == 0:
                check()
            if not conflict(a, b, radius, tolerance):
                continue
            code = base + bi
            if end == code:
                end = code + 1
            else:
                if start is not None:
                    runs.append((start, end))
                start, end = code, code + 1
    if start is not None:
        runs.append((start, end))
    return CollisionTable(len(transitions_a), size_b, runs)
