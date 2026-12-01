# ADR 0010 — Joint finite-space reference and reservation decomposition

P6 began after P0–P5 acceptance on 44ca95b09a46bc999e34d9b4bb23e517962dc3744912785a40c30c6f0e902c04.
This decision defines the implemented model; phase acceptance still requires the
independent A/B rounds. No hardware execution or physical certification occurs.

`FLEET_SPATIAL` is a distinct schema. Its MOVE and EMPTY_MOVE intervals refer to
actual paths and may include WAIT and TURN. They never substitute per-action
numbers into P3's directed travel table. P3 remains a strict temporal relaxation.
Spatial production uses the shared handling core with an explicit spatial flag;
no source obstacle is removed. Home-return arm handling remains approximate:
when obstacles exist, the entire circular reach workspace must be clear of each
obstacle rectangle. This conservative filter does not certify articulated arms.

The reference jointly chooses production alternatives, all action starts,
compatible arms and carriers, mission order, and physical vehicle transitions.
It is not a fixed production schedule routed by CP. Every vehicle has a state at
every tick through H; private transit states force completion of each rounded
multi-tick edge or turn. Service occupies the actual dock for its entire duration.
Continuous swept-disk conflicts are forbidden transition pairs, including initial,
service, idle and terminal positions. A logical circuit closure never teleports.

Orientation states are exact edge headings plus initial and required endpoint
yaws (holonomic vehicles retain yaw in translation). No angular lattice snapping
is used. The finite graph, finite orientation set, horizon and disk model delimit
an exact claim. The reference declares `idle_policy=unused_stay_initial`:
vehicles without a cargo mission remain physically at their initial pose through
H, even if a terminal parking is configured. Used vehicles return to required
parking or remain at their final unloading dock. These are explicit base policies,
not a claim of optimality over unrestricted continuous maneuvers.

Cmax ends at final sink unload. The second objective is MOVE + EMPTY_MOVE + TURN
ticks, excluding WAIT and SERVICE. Turns consume motion time; translation distance
and turn time are also reported separately. This resolves whether an in-place
turn is silently counted as waiting: it is an explicit maneuver with cost. Two
optimal CP passes are required for a lexicographic certificate. UNKNOWN secondary
retains a primary incumbent without claiming secondary optimality.

The scalable method first solves a handling relaxation to select a production
seed, probes actual routes with continuous space-time reservations, then records
conflicts and reconstructs a serial feasible schedule with route reservations.
All resources and jobs remain present, including unused vehicles. Additional
empty repositioning is represented explicitly in its timeline. Repairs are
heuristic, do not cut machine/carrier assignments from the exact problem and do
not turn a route timeout into an infeasibility proof. The final result cannot
inherit its seed's solver objective, bound or passes: FEASIBLE, trivial lower
bound zero, and seed CP consumption separately recorded. Failed and partial
candidates, reasons and before/after hashes remain in refinement history.

Plans remain executable=false as schemas. Only a bundle passing independent
handling/fleet checking, actual event replay and continuous geometry checking is
labelled SPATIOTEMPORAL_VALIDATED. CLI verification and visualization repeat that
checking; a saved positive boolean alone does not certify a bundle.

Instance default_solver_profile explicitly selects the CLI auto profile. Its
default processing value is omitted from canonical hashes to preserve legacy
fixture identities; a nondefault choice changes identity. Demo files declare
spatial-decomposed. Explicit CLI --profile overrides this setting; no path-based
or size-based dispatch is used.

Spatial movement metrics integrate linked physical MOVE, EMPTY_MOVE and TURN
segments, excluding WAIT and SERVICE even inside a movement action envelope.
Temporal profiles retain their declared action-duration metrics. Invalid spatial
bundles report unavailable movement, rather than a zero-cost observation. The
independent tiny enumerator also enforces arm-workspace obstacle clearance and
last-unload persistence when no terminal parking is configured.
