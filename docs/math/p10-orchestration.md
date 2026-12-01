# P10 orchestration invariants

For task t and current source hash h, A(t,h) requires a successful execution on h,
all explicit and earlier-phase dependencies accepted, two independent clean A/B
rounds on h, immutable successful command/evidence receipts, and no open finding.
Any affected source/evidence change invalidates acceptance to a fixed point through
the dependency graph. Review sessions differ from author/planner/decider sessions.

Host accounting is H = sum of monotonic named session-turn counters. The supervisor
imports delta H once; total calls = prior charged invocations + imported H + new
provider invocations. Each invocation is charged before launch; interruptions do
not refund it. Per-call timeout is min(configured timeout, remaining global wall).
The original start and cumulative solver leases are never reset.

For every mandatory requirement r, E(r,h) requires the exact original row identity,
source/implementation/equation digests, each mapped test selector matched to an
actual passed JUnit node ID, ownership by a successful current-source receipt, and
all mapped integration/workflow predicates. Assertions in prose or booleans do not
replace receipts. Full suite coverage equals the actual collection node-ID set.

Project completion is the conjunction of A(t,h) for all tasks P0–P10, all E(r,h),
clean install, full suite and required commands, both exact nominal cell demos with
independent temporal/spatial replay, visual inspection, both experiment campaigns,
two-profile simulated portability, the real bounded correction/review/recovery
cycle, scientific report integrity, a new final auditor C, and preserved budgets.
P10 engineering rounds precede C; P10 acceptance follows C. Workflow predicates
are computed from live validated state rather than requiring completion in their
own input manifest. See ADR 0014 for the event ordering and failure semantics.
