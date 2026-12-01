# P8 experiment and control formulation

For candidate layout L and job j, let x_k be the dock of a compatible machine at
stage k. The distance design criterion is

    D(L) = mean_design sum_j min_(x_1,...,x_n)
           [distance(source,x_1) + sum_k distance(x_k,x_(k+1))
            + distance(x_n,sink)].

The layered minimum is computed by dynamic programming over alternatives. It
ignores processing, motion rounding, congestion, parked vehicles and waiting.
Geometric admissibility is nevertheless mandatory. P7's operational criterion
uses mean independently verified final-unload makespan, then actual loaded and
empty motion including turns. Missing costs are not zero. Exact finite-set claims
require the P7/P6 certificates; reference bounds are preserved in run receipts.

Local dispatch is a constructive serial policy. At each decision, order jobs by
their current stage's ready timestamp and then ID. Enumerate feasible compatible
vehicles by actual reserved empty-route duration; take the nearest feasible one,
then ID. Enumerate local arm choices by ID. Try admissible intents through an
independent transactional event engine. A failed resource acquisition rolls back.
Moves are not Euclidean teleportation: the router checks against every other
vehicle's current stationary occupancy through H. A parked vehicle can force a
detour or prevent progress. Completed/idle vehicles never disappear. Final bundle
promotion requires temporal constraints, event replay and continuous geometry.
Serial local control intentionally gives up concurrency; it is not a claim about
best possible decentralized control. The P6 decomposition also has conservative
serial repair, so coordinated superiority is neither assumed nor required.

Advance admission keeps a virtual reservation R_j for an IN buffer before loading
onto a vehicle. Pickup requires physical occupancy plus virtual claims < capacity.
The ensuing loaded move is bound to that destination. At deposit, R_j is replaced
by the physical reservation [D.start,L.end). Local admission has no R_j and checks
physical capacity at D.start. Neither may overfill the buffer. Arm coordination
solves the production relaxation with the persistent ledger and uses selected arm
IDs and start-time priorities only among competing arm intents. A route or service
is still independently tested; the relaxation does not certify spatial feasibility.

| Factor | Reference | Variant | Held constant |
|---|---|---|---|
| parking positions | C | C_fixed_parking | P6 executor, machine/arm candidate domains, all inventory |
| traffic in design | B | C | P6 executor and inventory; distance vs operational selection |
| IN admission | A | local_advance | distance layout, local vehicles and local arms |
| shared arm service | A | local_coordinated_arms | distance layout, local vehicles and local IN admission |

Generation clones declared route templates with arbitrary positive job count,
route-template mix, process-duration scale, IN/OUT capacity, release/duration
jitter and scenario seed. Fleet counts are not capped by demo sizes: extra
vehicles clone profiles into available declared parking slots; insufficient
physical parking raises an error instead of inventing space. Ratios are varied by
scaling processing while fixed geometry/mobile speed keeps transport comparable.
Larger geometry/inventory is supplied by the normal Instance schema. Replicate
solver seeds are paired across methods; each realized case is generated once.

The configuration declares design/evaluation lists and rejects overlap, aliases,
duplicate seeds and accidental identical realized design demand. The selection
file is frozen before evaluation parsing. Complete instances differ by layout;
inventory and realization signatures must agree within each pair. Rows carry raw
tick Cmax/movement plus time_unit_seconds. Analysis normalizes seconds, counts
failures/timeouts and reports scenario-cluster descriptive uncertainty, not proof
of general factory superiority. See the separate analysis formulation.

## Finite presets and computational scope

`comparison_tiny.yaml`: one tiny design, two held-out cases, A/B/C, one deterministic
seed. Its reference uses 2 s per CP pass, 2 s graph/model/routing budgets. It supplies
real finite-model status/bound/gap and validates all plans; repeated local matches
to known optimum do not make the local algorithm exact.

`comparison.yaml`: one design case, six declared held-out strata (processing-heavy,
transport-heavy, two jobs, two vehicles, larger buffers and mixed/revisited routes),
three paired solver seeds, six methods: 108 attempts. Each reference CP pass is
limited to 1 s, routing/build to 2 s; two reference passes per successful call.
At most 54 evaluation reference calls, 18 arm-coordination calls and six design
reference calls imply at most 138 requested solver seconds before ledger reductions.
Routing, graph construction, replay and plotting are additional measured wall time.
The common preset limits components, not identical end-to-end wall duration across
different algorithms; actual wall/solver time and effective pass/seed allowances
are reported separately.
Timeouts and invalid/unsuccessful outcomes remain observations. These deliberately
small presets are smoke evidence, not a statistically powered industrial study.

`comparison_demo.yaml`: existing cell (4 vehicles, 3 machines, 6 jobs) and expanded
(8 vehicles, 6 machines, 12 jobs) instances remain intact for evaluation. Design uses
three cell jobs and a fixed declared candidate. A/B/C each receive three seeds,
3 s CP and 30 s routing budgets. This demonstrates larger execution and negative
outcomes, not an optimized large-domain layout search. Users may extend candidate
sets and seeds within their configured ledger; increasing resources is a separate
sensitivity study, not an ablation gain.

Complexity is deliberately exposed: local dispatch repeatedly enumerates ready
jobs, compatible arms/carriers and finite space-time routes until completion,
stall, event limit or wall budget. P7 visits each declared design candidate in this
runner. Reference model size grows with vehicles × horizon × graph states plus
production choices and transition conflict pairs. Every row records actual wall
runtime, solver runtime, status, budget/pass metadata, cache state and linked
metrics (waiting, machine blocking and resource utilization). No asymptotic or
empirical scalability claim is inferred merely from accepting a larger schema.

## Artifacts and limitations

`resolved_config.json`, `selected_layouts.json`, design artifacts, append-only
`raw_runs.jsonl`, raw JSON, per-attempt receipt/plan/bundle/metrics, analysis source
JSON/CSV, coverage and paired/scenario tables, uncertainty JSON and PNG/SVG plots
are linked by manifest byte hashes. `ablations/*` use the references in the table.
`analyze-benchmark` regenerates tables/plots without invoking a solver. Each held-out attempt starts with an empty in-process routing graph cache and
a separate positive-result cache directory; within-attempt graph reuse is allowed.
Graph warmth can affect both timing and outcomes under finite budgets. Operational
reruns may differ in runtime or incumbent when time limited; byte-identical timing
is not a reproducibility requirement. Independent replay is the feasibility test.

Threats include small finite scenario sets, shared template geometry, conservative
serial local execution, finite spatial discretization, capped CP solves, outcome
selection conditional on joint success and unmodeled articulated-arm kinematics.
A local stall is not a deadlock proof. A reference infeasibility is scoped to its
finite model, initial/terminal policies and horizon. Every negative or equal case
is retained. Engineering acceptance concerns honest reproducible execution, not
requiring any particular method to outperform another.
