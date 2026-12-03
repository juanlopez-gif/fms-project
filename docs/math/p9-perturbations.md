# P9 seeded execution and residual planning

Scope: deterministic software disturbances on the P8 serial spatial dispatcher.
The implementation does not optimize an arbitrary previously supplied timetable.
`simulate --replan` selects this explicit policy; nominal `--plan` replay remains
strict. No CP solve is needed by residual repair, and no optimality claim follows.
Resource counts, jobs and process alternatives remain instance data.

For category c, seed s and immutable action/event ID a, define

    U(c,s,a) = integer(SHA256(utf8(s + ':' + c + ':' + a))).
    delay(c,s,a) = lower_c + U(c,s,a) mod (upper_c-lower_c+1).
    actual_duration(a) = nominal_duration(a) + delay(c,s,a).

Constant distributions require equal integer bounds. Uniform distributions use
inclusive nonnegative integer bounds. These are bounded synthetic disturbances,
not calibrated industrial failure distributions. Processing and handling use
separate categories; motion durations still come from physical route translation
and turn times. No global RNG or enumeration-order RNG state controls a draw.
Counter IDs survive recovery, including the active action's ID. Scenario hashes
bind checkpoints, traces and export. Offline checking independently recomputes
hash-to-integer delays instead of using the controller's draw routine.

The optional Engine perturbation context is explicit. Without it, PROCESS and
handling retain exact nominal duration checks. With it, the real active interval
ends at nominal+delay. Machine, arm, buffer, dock and carrier occupancy therefore
persist physically during the delay. The instance and nominal parameters are
unchanged. Retiming an exported action without the matching physical history,
scenario and command evidence fails the independent checker.

## Actual state, observations and repair

The physical world is Engine State. Vision captures a copied full physical state
and continuous mobile poses at tick tc; receipt is tr=tc+observation_delay. A late
observation cannot rewrite the Engine or replace a newer capture. Captures at the
same tick are not fabricated as contradictory frames: the serial controller takes
at most one frame per tick. Delivered and pending frames are both exported.
The adapter's stale/duplicate policy is documented in p9-adapters.md.

Each decision records its latest received observation (or the declared initial
state before any frame arrives), and the exact subsequent authorized event suffix
that reconciles that observation to the current state. Physical acquisition still
uses the actual-state interlock: a stale frame cannot start an incompatible action.
The reconciliation checks the observation against immutable history; it never
copies observed cargo over actual cargo. This is simulated command/observation
reconciliation with a trustworthy physical simulator, not an assumption that real
vision has zero uncertainty. Capture/receive timestamps expose the state age.

The rolling policy reserves one action/route at a time. It does not publish a
speculative future timetable that survives a disturbance. At a checkpoint t:

    E_future starts >= end of every already-begun nonpreemptive action;
    prefix events are byte-equivalent JSON records after recovery;
    begun action identity, start, end, custody and reservations are unchanged.

The dispatcher re-enumerates residual actions from the reconciled stage, carrier,
machine and buffer state. It does not construct an all-jobs-at-source instance.
A started movement completes its entire reserved route to its selected endpoint;
mid-route pose is linear interpolation on its translation segment or angular
interpolation on its TURN. No pose snaps to a dock at the checkpoint. Every other
vehicle remains a stationary obstacle until its own future dispatch. New routes
are checked against these retained footprints, and all future intents undergo
transactional Engine preflight plus independent continuous prefix geometry.

Exports retain the first checkpoint per begun action class and the latest, while
keeping every physical event, frame and reconciliation record. Checkpoints are
JSON and schema-versioned, with physical state, event/snapshot
prefix, completed trajectories, begun route, observed frames, command lifecycle,
reservation ownership and digest. A digest is an integrity link, not a cryptographic
signature against a hostile author. Authentication here means reconstructing the
entire supported prefix and checking it against nominal instance semantics,
seeded scenario, physical geometry and adapter lifecycle. Arbitrary external
initial buffer/cargo states remain rejected by Instance. The runtime can resume
a fresh Controller from JSON at C_source, D, L, PROCESS, U, C or loaded MOVE.
CLI additionally requires the current source snapshot to match the checkpoint;
implicit code migration is rejected. Library tests may use a declared synthetic
code hash but must retain it consistently across plan/trace/trajectory output.

## Commands, failure and simulated safe stop

Physical intent and transport retry use distinct identities. An order contains
the actual action payload, stable action ID and simultaneous resource IDs.
Preflight occurs before submitting it. Duplicate submission replays the accepted
order. Lost acknowledgement injection discards the START response after the
physical action has begun, then resubmits the identical command at its midpoint;
the current started/completed status reconciles uncertainty without a new effect.
A replayed order never invokes another physical start. Restart rebuilds the
adapter through its public transitions and crosschecks every physical start/end.

An injected error before start produces a failed order and no physical effect.
An error after start fails the command but drains the nonpreemptive action to its
already-reserved completion. It then inhibits new starts. The error record keeps
both the fault-time active state and drained retained state: a processed piece
still owns its machine, a deposited piece still reserves its buffer, a loaded
carrier retains cargo/mission. No failure frees the piece or resets its stage.
`recover=true` is an explicitly configured simulated repair before the next
residual action; a stopped exported checkpoint also supports `--repair` on resume.
A failed command remains terminal; repair creates only subsequent action IDs.

A wall/event timeout inhibits new starts at a serial action boundary and exports
custody. It is TIMEOUT, not INFEASIBLE or DEADLOCK. The independent prefix checker
validates stationary retained footprints through the full horizon. If the initial
layout itself cannot hold the vehicle, SAFE_STOP_FAILED honestly refuses to claim
a safe stop; it does not execute a route from that invalid pose. Simulator faults
and immutable physical calendars can similarly prevent a safety certificate.
This is a nonpreemptive simulated stop, not emergency braking or hardware safety.

## Independent evidence and portability

`validation/perturbations.py` checks scenario linkage, copied command payloads,
ordered lifecycle, full event/snapshot replay, observation timing and poses,
checkpoint prefixes and controller reconciliation logs. The existing independent
handling/fleet checker reconstructs piece chains, reservations, precedence and
capacities with explicit seeded durations. The independent spatial checker checks
continuous motion and links each route/service to the actual interval. Exported
plan intervals must exactly equal physical intervals; final piece state must be
sink-unloaded. A caller-supplied `executable=true` is never the oracle.

Serialized type checks precede physical reconstruction. Trace, plan, trajectory
and saved checkpoint code identities must agree; trace units and scenario seed,
and trajectory instance identity and horizon, must match the instance. The API
can use a consistent synthetic SHA256 identity in tests; the CLI binds execution
and restoration to the actual source snapshot and rejects unsupported migration.
Command kind, targets and issue tick are bound to the payload and physical start.
Both execution and checkpoint validation authenticate reconciliation and stop
logs. A decision uses the latest accepted observation delivered by its timestamp
and contained in its physical event prefix. This prefix matters at equal ticks:
a restored decision can precede a subsequent start and immediate capture at the
same tick. Future captures cannot justify an earlier decision. Retained state,
active actions, continuous poses and nonpreemptive drain times are checked against
the reconstructed history, including when a checkpoint is validated on its own.

Profiles are data in `experiments/portability.json`: compact holonomic disk
(radius .10, margin .01, speed 1, turn seconds 1) and wider differential disk
(radius .22, margin .01, speed .5, turn seconds 2). Units are hypothetical metres,
seconds and seconds per quarter turn. Both share the same interfaces and controller.
The complete instance/profile enters every graph key. Each comparison explicitly
regenerates geometry with no cache hit and clears the process graph cache before
each seeded execution (within-execution reuse is allowed), then routes and times actual motion with
profile-sensitive turn and translation formulas. Dock yaw is supplied to routing;
an initially mismatched pickup pose requires an actual in-place empty maneuver.

The compatible fixture has nonzero dock orientation. `narrow_access.json` places
the source at .18 metres from the boundary: compact fits, wider does not.
`blocked_access.json` reduces that clearance to .08, rejecting both profiles.
These are physical entrance-clearance counterexamples, not claims about an entire
factory's continuous route infeasibility. Outcomes and null failed costs remain
in the report. Three paired seeds per profile preserve all negative cases.

Finite presets: CI uses a tiny cell, 10 seconds routing/control wall allowance,
100000 event cap, no solver calls. The portability campaign is 2 profiles ×
3 seeds × 3 geometry cases; each attempt has that same allowance. Larger demos
use the existing full instances and a separately recorded finite wall allowance.
Verification/export time is measured by the host and is additional to dispatch
search time; no real-time deadline guarantee is asserted.

## Interrupted fault lifecycle and unfinished terminal obligations

Recovery replays the pending controller transition as well as the Engine state.
The first command of the configured failure type fails at its start (pre-start
mode) or its deterministic midpoint (after-start mode). A checkpoint taken just
before that midpoint failure remains valid but carries a pending obligation:
resumption applies the same failed acknowledgement at the same tick, drains the
same begun action and then stops or applies the configured repair. It cannot
silently complete the command as successful. Persisted retries survive JSON
recovery alongside the command lifecycle and physical prefix.

`failure_used` and `stopped` are checked against the failed acknowledgement and
its linked fault/drain/repair records. Rehashing a changed boolean cannot enable
new starts. Explicit repair occurs after drain, identifies the failed order and
is not a standing authorization for later faults. A pre-start rejected command
remains terminal; retrying the physical intention after repair uses a fresh action
and order ID. ID allocation includes every recorded command, even one with no
physical START, so restoration cannot accidentally reuse the rejected ID.

The independent geometric checker distinguishes unfinished prefixes from finished
plans. Prefix checks retain coverage, kinematics, obstacles and all stationary
vehicle footprints through H, while deferring eventual terminal parking/yaw/fit
obligations. Complete bundle checks use strict terminal policy by default; only
the prefix call explicitly opts out. The controller still executes the actual
final parking leg before claiming a completed valid plan. An intermediate dock
hold therefore does not require a premature teleport to terminal parking.

The dispatcher assigns a policy ID to an intent when it submits a command.
Rejected commands consume their IDs. Alternative actions discarded before
submission leave the counter unchanged. A checkpoint counter must equal the
largest policy ID in its submitted command history. Earlier released checkpoints
that omit the counter reconstruct it from those same commands.

The offline checker requires a midpoint reconciliation for every completed action
of positive duration. A checkpoint taken at that midpoint precedes its own
reconciliation. For a retained checkpoint, the next decision must refer to the
exact saved digest. Compacted checkpoints retain the reconciled physical event
prefix, state, pose and decision time. A repaired rejection of the terminal
parking command submits a fresh order and completes the outstanding parking leg.
