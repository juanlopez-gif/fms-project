# ADR 0013 — Explicit perturbed Engine context and authenticated residual policy

P9 began only after P8 acceptance on
85a091fa425c3b467a575790f537c7d33507f12e25e76505dc0a478627b64f91.
This implementation remains subject to independent gates; it does not accept itself.

The P9 contract permits heuristic repair and requires physical prefix continuity.
We reuse P8's genuine spatial serial dispatcher with a controller-owned Engine,
route cache, continuous poses and physical action history. Resume drains begun
work, then enumerates residual stage intents. It never substitutes an arbitrary
initial-state instance or resets jobs to source. A speculative multi-action
schedule and CP warm start are not necessary to this rolling serial policy.
The limitation is explicit: an input --plan is exact nominal replay, not an
arbitrary concurrent timetable accepted by the perturbation controller.

An explicit perturbation context permits only scenario-derived extra process and
handling durations. Default Engine/replay/checker semantics remain exact nominal.
Offline validation independently derives delays and checks full exported physical
chains and geometry. Fabricating a longer timestamp without scenario and event
history is invalid. Profile substitution regenerates graph/route/time data; no
brand conditionals, real robot API, network I/O or new dependency is introduced.

Vision frames carry capture and receive time. The controller authenticates their
history and records the subsequent event suffix that reconciles each frame to
current state. Actual acquisition remains interlocked with the physical Engine.
Nonpreemptive safe stop drains begun work and retains resulting custody; it does
not mean instant braking or releasing all resources. A checkpoint can be repaired
explicitly while its failed order remains terminal. Invalid initial geometry
cannot obtain a safe-stop certificate.

Rejected alternatives: globally relax exact durations (would invalidate P0–P8),
retime completed events (rewrites physical history), reset jobs (duplicates pieces),
and present an adapter dictionary as a physical safety proof (does not verify
resource/custody/continuous occupancy). Checkpoint digests are integrity links;
semantic replay, finite pose validation and independent geometry authenticate
supported states. CLI rejects resumption under a different source snapshot.

Independent A1/B1 counterexamples hardened recovery: controller stop/failure flags
are now derived from fault and repair lifecycle evidence; the shared completion
path executes a pending deterministic failure on both live and restored runs.
Retry records are required checkpoint data. Pre-start rejected identities also
participate in ID allocation. Prefix geometry now defers terminal obligations
explicitly while preserving continuous safety; completed-plan checking remains
strict. Malformed P9 CLI bundle/checkpoint/config roots are rejected before field
access and never become Python tracebacks or implicit default scenarios.
