# ADR 0012 — Real local control and paired experiment evidence

P8 starts only after P0–P7 acceptance on
`a644383169645f199d6e0204f1c718b32bd0cb918ef4a3e1f7375c8768fcf7a0`.
Implementation and development tests do not accept their own phase.

A selects a geometrically admissible candidate using mean Euclidean process-flow
distance on design cases, then executes a serial local dispatcher. The dispatcher
uses the oldest currently ready piece, nearest compatible currently feasible
reserved empty route, and stable IDs to break ties. It calls no CP solver.
It uses independent Engine intents and P6 continuous reservation routing,
retains stationary vehicles, and exports complete timelines through the horizon.
A stall or finite routing budget is UNKNOWN/TIMEOUT, never physical infeasibility.
B executes the identical frozen A layout through the declared P6 evaluator.
C selects using P7 operational design evaluation and executes with that evaluator.
C is not required to win. The local method has an explicitly trivial zero bound;
it cannot inherit a CP certificate merely because it matches a known optimum.

Four factors have explicit controls. Parking compares C_fixed_parking against C,
removing candidate parking moves while retaining machine/arm position domains.
Traffic design compares B against C with the same operational executor. Admission
compares local_advance against A: a destination IN slot is claimed before pickup
and binds the selected destination until physical deposit; A checks physical
capacity at deposit. Arm coordination compares local_coordinated_arms against A:
a budgeted optimized production relaxation chooses compatible arms and service
priorities; non-arm intent order and local vehicle dispatch remain unchanged.
The CP arm schedule is only a priority/assignment heuristic, not a spatial plan.
Both local variants still pass the same independent physical validation. These
are controlled comparisons against their respective reference, not all against C.

Discriminating tests use actual plans: two jobs change pickup/load order under
advance admission; an additional slower compatible source arm makes local and
coordinated arm choices differ; moving the initial parking changes real empty
motion; an incompatible idle vehicle physically blocks a machine dock so the
traffic-free design is infeasible while another candidate completes. Every pair
retains all resources, footprints, capabilities and demand. Removing the idle
vehicle is not a principal ablation or a reported gain.

Resources, realized demand, full instances, configurations and code have separate
hashes. Inventory signatures omit layout coordinates; realization hashes cover
jobs/releases/durations, calendars and availability; full instance hashes include
layout and effective solver configuration. Methods on each case/seed share the
inventory and realization. Resource levels vary only between declared scenario
strata. Solver replicates are not independent case clusters. Mixed time units
remain raw ticks in rows and are normalized to seconds by statistical analysis.

Design inputs are instantiated first. Distance and P7 selections are written and
hashed before parsing held-out instances; held-out inputs cannot affect selection.
Distinct identifiers alone do not permit identical design/evaluation declarations
or realized demand. Outputs preserve every attempted method/seed/case, including
errors and null costs. A new run requires a new directory so prior attempts cannot
be overwritten. Raw JSONL is appended after every attempt, with standalone receipt
and plan/bundle/metrics hashes. Design cache reuse is visible; held-out attempts
get distinct empty result-cache directories and clear the in-process routing graph
cache before each attempt. Within-attempt graph reuse is allowed. An author-found
missing graph-cache reset in the first development campaigns was corrected and
regressed; those historical warm runs are not cold-budget evidence. Graph warmth
can change both runtime and completion under finite limits, so fresh campaigns
are required rather than assuming unchanged outcomes. Partial design output
directories also cannot be overwritten by a new campaign.

See `docs/math/p8-experiments.md` and `p8-analysis.md` for equations, budgets and
uncertainty limits. No statement concerns actual robot execution or literature
novelty. Independent acceptance remains controlled by the supervisor.
