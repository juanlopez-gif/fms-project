# ADR 0008 — P4 independent event engine and conservative local policy

P3 was accepted before begin(P4-independent-replay). The engine imports domain
and trace types only; it does not call the checker, scheduler or OR-Tools.
Replay accepts FLEET_TEMPORAL. P1/P2 retain solve/verify and receive an explicit
UNSUPPORTED_PROFILE for replay, rather than fabricated physical actions.

A physical piece has one location; arm transfers are locations distinct from
reservations. IN is reserved at D.start and released at L.end; OUT at U.start
and C.end. Machine ownership is L.start through U.end, including processing and
blocked waiting. Cargo and mission ownership are separate, so loading/unloading
cannot create a second physical piece. Home return is included in arm duration.

A timestamp transaction completes actions, resolves causal instantaneous moves,
then acquires positive starts. Failed batches roll back state and trace. Starts
are never silently delayed in replay. Calendar boundaries are events even without
action boundaries. Vehicle dock/parking capacity is checked from physical position,
including the terminal instant H. Travel is directed temporal data, not geometry.
The offline checker checks exported reservations/metadata; transitions independently
check stages, resource ownership, compatibility, capacity, duration and position.

The local policy uses only Instance and engine state. It dispatches serially by
oldest readiness, nearest compatible available carrier (directed empty duration),
then stable IDs. It is intentionally conservative and can stall on blocked docks
or buffers. It emits real intents without a solver result or invented solver
metadata. Release/availability/calendar waits are TEMPORARY_BLOCK; no admissible
intent without a future event is STALLED_ENGINE. Event budgets are
BUDGET_EXHAUSTED. DEADLOCK classification requires a supplied closed wait-for cycle
and alternatives exhausted; the local policy does not claim such a proof merely
because it stalls. P8 can extend dispatch; P9 perturbations are not implemented.

Trace v1 contains hashes, profile, seed, time unit, ordered START/END events,
initial state and snapshots per timestamp. Metrics integrate these snapshots;
Gantt uses executed events and physical/reservation intervals. Replay denominator
is H; policy denominator is its last simulated timestamp. Throughput is completed
pieces / max(1, denominator). Cmax is null for incomplete batches. Machine blocking
is time after PROCESS completion before U start; occupation includes L and U.
No artifact claims collision freedom, hardware execution or perturbation repair.

Integration regression COORD-P4-INITIAL-CAPACITY exposed an invalid initial
parking occupancy hidden by a t=0 departure. The initial instant is now checked
before any event: Instance rejects named dock/parking capacity violations; the
independent checker and engine also reject them if schema validation is bypassed.
A valid single occupant can still depart at zero. This is a temporal resource
capacity condition, not a spatial collision check. The offline checker is loaded
lazily inside replay so direct Engine use does not load it.

Review A2-P4-POLICY-CALENDAR-SKIP found that a policy wait could jump over an
unavailable machine window. Every Engine.advance now validates ownership across
the entire elapsed interval before applying end events, with a monotone clock
bounded by H. Release exactly at the window start remains valid. Local machine
admission checks whether load, process and withdrawal can fit; a failed future
wait is reported as STALLED_ENGINE and rolled back, never forced to completion.
Regressions compare policy actions with independent replay, direct time jumps,
clock reversal, horizon and half-open calendar boundary behavior.

Review B6-P4-EMPTY-RESOURCE found that direct EMPTY_MOVE intents could execute
with missing or phantom trace resources. The engine now requires exactly one
resource reference equal to the assigned vehicle before acquiring anything,
including zero-duration moves. Empty, duplicate, extra, phantom, missing and null
resource lists are rejected atomically with action, vehicle and timestamp.
Regression metrics retain 12 active ticks for v1 and cannot invent a resource row.
