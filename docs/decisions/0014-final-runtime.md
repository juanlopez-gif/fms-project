# ADR 0014 — Real bounded runtime and computed final contract

The existing ChatGPT login is the only configured provider authentication. The
host budget channel remains `host`; the actual invocable adapter identifies itself
as `codex` and records the real CLI thread, tool events and token usage. API-key
variables are removed and `forced_login_method=chatgpt` prevents paid API fallback.
Replay and manual host handoffs cannot establish the real runtime-cycle predicate.

Each CLI call uses a fresh isolated workspace and context. Executors can write the
fixture helper; reviewers run under the CLI read-only sandbox. Both assessed root
and fixture hashes are checked after execution. Actual command-completion events,
not command strings in model JSON, establish provider-owned check evidence. No
model-returned command is executed by the supervisor. Timeout kills the process
group; the call remains charged. Invocation identity and request digest are stored
before launch. A durable completed result is reconciled on repeat; uncertain work
is never automatically repeated.

The bounded correction/review experiment executes a real helper, explicitly injects a documented
wrong final-unload endpoint into a separate copy, obtains an actual failing review,
kills the orchestrating process after the durable review, resumes without repeating
the invocation, corrects in another copy, and obtains a new independent review.
It proves fixture automation and recovery, not independent approval of the project.

Command checks hold a durable exclusive lease, releasing the state lock during
the subprocess. This permits child `orchestrate --resume` and `acceptance` commands
to access the supervisor without deadlock. A concurrent check is refused. Recovery
marks orphaned checks uncertain; a live owner is identified by PID and process
start time. Historical receipts remain unchanged. Host telemetry imports only
monotonic per-session deltas; CLI calls are additional separately charged events.
The original start clock and solver ledger are preserved.

Final evidence is external to the source snapshot. The source matrix preserves all
229 canonical blueprint lines and eight original P0 rows; fixed document digests
prevent a coordinated rewrite from weakening the contract. Row evidence binds
source files, actual passed JUnit cases and command receipts; every collected test
must run, with no skipped mandatory cases. Required integrations are independently
rechecked. Historical findings retain their original reports and require current
matching regression cases. Source or artifact changes invalidate their evidence.

The final-order circularity is resolved explicitly: P0–P9 are reaccepted on the
frozen current source, P10 has its engineering execution and two clean A/B rounds,
and engineering evidence is registered. A new C audits this state while P10 remains
`review`. C is registered with its own successful current-source check receipts.
Only then can P10 be accepted. `acceptance()` computes the complete conjunction and
is the only path to project `completed`. The final acceptance CLI receipt is output
evidence after this computation, never a prerequisite to itself. The scientific
report describes measured results without claiming this future acceptance.


The command startup barrier uses a trusted Python guard blocked on a pipe. Only
its read descriptor is inherited. The parent persists the child PID and process
start identity under the supervisor lock, releases that lock, and then sends the
release byte. The guard replaces itself with the exact declared command using
`execvpe`, preserving PID and process group. Thus a nested supervisor command
cannot race the parent's process-start journal write. Parent death before release
causes EOF and exit125 without executing the command. Timeout includes startup
and journal duration; cancellation kills the whole group and all pipe descriptors
are closed. The receipt records declared argv plus the launch-barrier version;
no command is interpreted from agent output. Orphan reconciliation and exclusive
command leases remain mandatory.
