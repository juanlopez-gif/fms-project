# ADR 0011 — Finite outer layout search and frozen held-out evaluation

P7 operates above the accepted P6 pipeline. A strict candidate changes only
machine, arm and parking positions. IN/OUT buffers and a machine's unique dock
translate by their original offsets; exact rational arithmetic avoids introducing a
spurious extra travel tick at decimal boundaries. Source/sink and their docks
stay fixed. A vehicle explicitly attached to a moved initial dock/parking moves
with it. IDs, capacities, radii, profiles, jobs, calendars and policies remain
identical within each scenario comparison. Inputs containing temporal travel
tables are rejected: retaining geometry-dependent old travel times is unsafe.

P5 disk geometry and the P6 circular, clear-workspace arm approximation define
admissibility. Every required operation must have a fully serviceable machine
alternative. Every dock/parking must be accessible from each vehicle's initial
pose in its finite graph. This conservative design policy may exclude a layout
that could operate using only a subset of equipment; such exclusions are not
claims of continuous physical infeasibility. Graph construction exhaustion is
UNKNOWN, separately from geometric invalidity. Parking areas must contain each
mobile profile's footprint. Orientation/time feasibility remains P6's concern.

Exact Cartesian generation and explicit coupled candidate lists are supported.
Enumeration visits every declared candidate; its budget must cover the list.
The local method uses a seeded nearest-neighbour graph over equipment positions,
permits coupled machine/arm moves, evaluates unvisited neighbours, takes strict
score improvements and stops at a local minimum or finite evaluation cap. It
records visited candidates and moves. It never claims a continuous/global layout
optimum, even if it happens to visit all candidates.

All design scenarios must produce independently certified operational plans for
a candidate to be eligible. Rank mean final-unload makespan, then mean physical
loaded+empty+turn ticks. Failures have null costs, never zero or omitted samples.
FINITE_SET_OPTIMAL additionally requires exhaustive candidate coverage and exact
lexicographic P6 results for every eligible observation, or a finite-model
infeasibility/admissibility exclusion. UNKNOWN and operational INVALID prevent
that certificate. Otherwise report best certified incumbent or local heuristic.
The certificate is scoped to the finite candidate set, finite graphs, horizon,
orientations, conservative geometry and the declared scenario aggregation.

A single evaluator preset fixes both CP pass limits, build/routing limits,
workers, seed and iteration cap for all pairs. Global ledger reductions remain
visible in optimization passes. Requested limits are equal; measured runtimes
need not be equal. Hits report original execution separately from current replay
cost. The complete instance, config, evaluator version and code snapshot form
the cache identity. Positive entries contain content hashes and linked plans,
traces and trajectories; every hit reconstructs the independent certificate and
physical metrics. Negative entries are not reused. Saved booleans never suffice.

Design/held-out ID lists must be disjoint, unique and cover the scenario list;
aliased file paths are rejected. Input byte hashes are recorded before search.
Only design inputs enter candidate ranking. The selected layout and design
receipt hash are written before any held-out instance is parsed/evaluated.
Held-out observations include that immutable selection hash and cannot trigger
search. A run with no eligible design layout does not evaluate held-out cases.
No independent review or phase acceptance is asserted by these development files.
