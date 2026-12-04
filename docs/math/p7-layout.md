# P7 finite layout design

Let C be the declared finite set of equipment-position vectors. For machine m,
its attached buffer/dock coordinate is p_b(c)=p_m(c)+(p_b(base)−p_m(base)). Other
resource properties are fixed. Source and sink positions/docks are constants.
Cartesian generation takes the product of finite coordinate domains with a
preallocation cap. Explicit candidate lists also represent coupled assembly
moves without requiring infeasible intermediate arm/machine configurations.

Let D and E be nonempty design and optional held-out scenario sets, D∩E=∅.
A candidate is eligible iff every ω∈D yields a plan passing temporal validation,
independent event replay and continuous swept-disk checking. Define
F(c)=(Σω Cmax(c,ω)/|D|, Σω movement(c,ω)/|D|), ordered lexicographically.
Cmax is the final sink unload; movement integrates physical loaded and empty
translations and turns, excluding service and waiting even inside MOVE envelopes.
Invalid/unknown/infeasible observations have no numeric objective. Thus a missing
scenario cannot make a candidate artificially better. Feasibility rates and
failure reasons accompany every evaluated candidate.

Enumeration evaluates all c∈C. A finite-set optimal certificate requires both
P6 optimization passes to be OPTIMAL for every feasible observation, and all
other observations to have finite-reference infeasibility or declared geometric
admissibility exclusions. Any remaining uncertainty yields only a best certified
incumbent. This is not a certificate for continuous equipment coordinates,
unrestricted trajectories, full arm kinematics or hardware execution.

Local search starts at the declared candidate (or a seed-selected candidate).
Distance is Euclidean over the concatenated machine, arm and parking coordinates,
with omitted coordinates filled from the first design base. Its k nearest other
candidates form a finite neighbourhood, ties broken by seeded randomness.
Evaluate unvisited neighbours up to the cap; move to the strict lexicographic
improvement with the smallest score. Stop on exhausted neighbourhood, no strict
improvement or cap. The returned best visited eligible layout is heuristic;
visited and transition history are exported. Complexity is bounded by at most
min(cap,|C|)×|D| operational calls plus |E| for the frozen selection.

Each operational call uses the same preset: two reference CP passes each bounded
by solver_seconds, or decomposed operation under routing_seconds and iterations.
Graph construction also has an explicit per-profile wall limit. The persistent
solver ledger can reduce actual allowances and is reported in pass receipts.
Cache identity hashes the full original instance and effective configuration (including original units,
releases, calendars, resources, profiles, seeds and discretization), evaluator
config/version and source snapshot. Cache evidence is replayed, not trusted.

Artifacts: manifest.json records config/input/source hashes and equal-budget
policy; candidates.jsonl and exclusions.json record coverage; design_results.csv
and oos_results.csv expose comparable observations; evaluation_receipts.json
links hashed plans/bundles/physical metrics; selected_layout.json is frozen
before held-out evaluation; search_history.json exposes local decisions. design_scores.svg plots eligible
mean makespans and explicitly labels ineligible candidates.
Tests include independent tiny CP versus exhaustive enumeration for nine fixture
pairs, centre selection, actual local improvement, attached offsets, cache reuse
and corruption, graph exhaustion, no eligible layouts and CLI exports.


A layout campaign requires a common positive `time_unit.seconds_per_tick` in
all declared design and held-out instances. The search checks this metadata
before evaluating a candidate. Every score and primary bound is expressed in
that common tick. Multiplying by the published seconds per tick converts
either to physical seconds and preserves both ordering and strict domination.
