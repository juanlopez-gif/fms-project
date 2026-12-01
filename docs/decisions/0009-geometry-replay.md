# ADR 0009 — P5 mobile geometry and trace-linked replay

P4 accepted on 563114393cfe08cd61ce8ada8ae5cee3a41dc5fc4a2565b59ddb687942d49dd5
before P5 began. The coordinator independently authors validation/spatial.py;
the executor authors routing and integration. This does not substitute A/B review.

Mobile footprint is the circumscribed disk radius + margin, in metres. Solid
machines, arms and buffers retain their declared circular bodies; obstacles are
closed axis-aligned rectangles. Docks and parking denote service locations, not
solids. Parking must contain the mobile disk. A disk's turning sweep equals its
stationary disk. Circular arm reach remains the temporal handling approximation;
P5 does not claim collision-free articulated-arm motion or hardware validation.
Existing handling profiles still reject obstacle layouts; independent routing
can inspect them, but cannot promote such a complete FMS plan.

A per-profile regular lattice uses exact line-of-sight segment checks, 4/8
neighbours, exact unsnapped initial/dock/parking endpoints with local connectors,
and free direct endpoint-to-endpoint edges. This is a computational discretization,
not physical roads. NO_PATH_IN_DISCRETIZATION is not continuous infeasibility.
Explicit max_nodes and wall time produce BUDGET_EXHAUSTED. ENDPOINT_BLOCKED and
INVALID_GEOMETRY remain distinct. Cache identity includes the complete instance,
profile, poses, units and discretization; cached data is copied for callers.

Differential vehicles move forward at constant yaw and turn in place. The finite
orientation states are exact incoming edge headings, initial yaw and terminal
service yaw: there is no angular snapping. turn_seconds means seconds per quarter
turn (90 degrees). Each edge and turn is rounded up separately in ticks.
Differential zero turn_seconds is rejected upon spatial use, preserving previous
temporal fixtures. Holonomic translation retains yaw; a requested orientation
change also requires a nonzero declared turn rate and an explicit TURN. Docks
and parking may declare yaw and yaw_tolerance. All action and pose links remain
checked independently. Closed body/border contacts are rejected conservatively
at max(1e-8, spatial_config.tolerance), not excused as numerical clearance.

The temporal plan and real event replay remain unchanged. Routes must fit their
original action intervals; extra time is explicit WAIT at the origin, and an
excess is TEMPORAL_ROUTE_MISMATCH. WAIT, SERVICE, TURN, loaded and empty moves
cover all vehicles through H, including unavailable, idle and finished vehicles.
SERVICE loading is unloaded during transfer; unloading remains loaded during
transfer, matching engine ownership. A loading transfer's piece is in the arm.
The complete plan can be promoted only after independent temporal, event-engine
and continuous mobile checks. A single free route is never executable FMS evidence.
P6 alone will coordinate interacting routes or repair a failed schedule.

Animation embeds exact trace and trajectories, never invented connecting motion.
HTML is local and self-contained; all arbitrary IDs are JSON-escaped before raw
script embedding and rendered with textContent. PNG uses a standard-library RGB
rasterizer with the same positions and trace states, avoiding a new dependency.
Gantt remains the event-derived P4 artifact with its explicit temporal scope.

Optional schema defaults have identical old semantics. Canonical content_hash
omits only newly introduced fields equal to defaults, preserving frozen P0–P4
instance identities. Any non-default yaw, tolerance or spatial setting changes
the hash. Graph cache keys independently include all defaults and settings.

Fixed solid bodies must themselves form a valid layout, even away from mobile
routes: circular bodies cannot overlap/touch one another, rectangles, or the
layout border. Obstacle rectangles cannot overlap/touch one another or extend
outside the layout, but may meet the layout border as walls. Docks and parking
remain non-solid service areas. Generator and independent checker both enforce
these fixed-geometry conditions.
