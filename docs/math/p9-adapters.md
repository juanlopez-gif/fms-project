# P9 simulated adapter contracts

Requirements: MASTER-026, PHASE-065 and the interface/idempotency portion of
PHASE-067. MATH-136 motivates separate capture and delivery timestamps. Physical
conservation, continuous occupancy, active-action preservation and two-profile
portability require controller/Engine integration and its independent checker;
the ledger tests alone do not establish those properties.

`HardwareAdapter` and `VisionAdapter` are runtime-checkable Python protocols.
`SimulatedHardware` and `SimulatedVision` are actual in-process implementations.
No network, device driver, robot brand, wall-clock sleep, or hardware operation is
used. All records have `schema_version="1"` and `simulated=true`. Physical vision
and hardware providers remain interfaces only, not implemented certifications.
The ledgers have one controller owner in a single-threaded simulation event loop;
they do not implement a concurrent or distributed message broker.

## Time and serialization

Every time is a nonnegative integer simulation tick in the controller's instance
time unit. Booleans and fractional times are rejected. Hardware control time and
vision receipt time are separately monotone; same-tick batches are allowed.
Observation capture order may differ from receipt order, but capture cannot be
later than receipt. The controller coordinates both clocks and physical time.

Pydantic records expose `model_dump(mode="json")`. `commands()` and `history()`
return JSON-compatible copied dictionaries. Inputs and outputs are deep copies;
frozen outer models alone would not protect mutable nested payloads, so every
adapter boundary revalidates and copies even constructed or modified models.
Nonstring dictionary keys, tuples, arbitrary objects, NaN and infinity are
rejected instead of coerced. `AdapterError` subclasses `ValueError` and exposes
`code` and `detail`; schema failures are Pydantic `ValidationError`/`ValueError`.

## Orders and acknowledgements

`HardwareCommand` contains `order_id`, `action_id`, unique `resource_ids`, `kind`,
`issued_at` and a JSON-object `payload`. The controller uses physical Engine action
data as payload and resource labels such as `vehicle:v1`; payload interpretation
and resource feasibility belong to the controller, not the transport ledger.

`submit(command, now=t)` rejects issue times greater than t. For each order ID o,
the first accepted canonical command content C(o) is immutable:

- identical C(o) submitted again returns the **current** acknowledgement, without
  another accepted/start/completion event;
- different C(o) under the same o is an `ORDER_CONFLICT`;
- a different order for an already-owned physical action is an `ACTION_CONFLICT`.

The sole reissue exception is an explicitly cancelled, not-started order. A new
order may then own that same action with a revised future payload. Old orders
remain cancelled forever. A completed or failed action cannot silently retry with
a new order. Thus for each physical action there is at most one non-cancelled
accepted order; actual at-most-once physical effects additionally require the
controller to apply Engine transitions exactly once after a valid transaction.

Lifecycle: accepted -> started -> completed; accepted -> cancelled;
accepted/started -> failed. Start, complete, cancel and fail take explicit `now`.
Repeating the current lifecycle state is idempotent; illegal backward transitions
are rejected. Failed acknowledgements require an immutable structured error.
`fail(..., error="text")` uses code `SIMULATED_FAILURE`; a `{code,message}` object
or `AdapterFailure` is also accepted. Repeating failure with a different reason
cannot overwrite its history.

Cancellation after start is forbidden. Marking a started command failed does not
undo a piece transfer, release occupancy, or stop a real device. The controller's
safe-stop policy must retain physical custody and finish nonpreemptive active
work as specified. The ledger is deliberately not a collision/safety certificate.

## Observations

`Observation` contains `observation_id`, `captured_at`, `received_at` and copied
full `state`. `ingest` returns an `ObservationReceipt`; `latest` returns the newest
accepted capture or None. New captures replace latest only if newer. Older
captures are retained in delivery history with status `stale` and never overwrite
latest or historical state.

Observation identity is (capture tick, state), excluding delivery tick. A
retransmission must supply its actual, monotone new `received_at`; it receives
status `duplicate` and does not refresh the latest capture or its original receipt.
Equal state at an equal capture tick under another ID is also duplicate. Different
states at the same capture tick are rejected as `CAPTURE_CONFLICT`: this interface
is a full-state single-source observation contract, not multi-sensor fusion.
Conflicting reuse of any observation ID, including stale ones, is rejected.

Vision only delivers observations. It does not select actions, change the Engine,
or decide whether an observed state permits execution. The controller must account
for observation latency and already-started work before replanning.

## Verification boundary

`tests/unit/test_adapters.py` exercises lost acknowledgements, retransmission,
conflicting identities, cancellation/reissue, terminal failure, clock regression,
copied history, strict JSON input, stale observations and ambiguous capture data.
Controller integration must separately demonstrate preservation of pieces,
onboard cargo, active actions, geometric occupancy and safe simulated failure.

The standalone adapters expose JSON logs, not a general process-checkpoint API.
In particular, a retransmission may advance the hardware clock without appending
another lifecycle event. The P9 controller reconstructs its own ledgers through
public transitions and authenticates them against its physical execution prefix;
duplicate-submit injection occurs at start, while lost-ack injection resubmits
after the physical start at the action midpoint. Restoring lifecycle events alone
does not reconstruct the adapter clock advanced by that latter retry. The resumed
controller's authenticated Engine timestamp supplies the temporal floor: its
transactional preflight rejects any earlier action before submitting an order,
and already-started work drains before new dispatch. Persistence claims are
limited to that explicitly tested controller protocol, not arbitrary external
adapter call sequences or real device restart.
