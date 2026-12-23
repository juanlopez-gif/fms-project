# Parallel planning and layout evaluation

## Mission assignment profile

`spatial-missions` treats each pickup, loaded trip, and delivery as one
vehicle reservation. After delivery completes, the vehicle can collect a
different part. The next pickup for the delivered part can use a different
compatible vehicle after the production and transfer precedences are met.
The CLI retains `spatial-parallel` as the previous profile and source of
cold incumbents.

```sh
python -m fms.cli solve --profile spatial-missions \
  --instance instances/tiny/mission_interleaving.json \
  --routing-seconds 8 --max-iterations 10 --out artifacts/mission_interleaving
```

For a restart, give `--warm-start` the plan or `incumbent.json` from an
earlier run for the exact same instance. The CLI writes `incumbent.json`
atomically after replay of each improvement. `--routing-seconds 0` with a
warm start replays and retains that plan without a new search.

The search ranks compatible orders, insertions and reassignments using a
timing surrogate. It rebuilds empty access, loaded routes, and any required
parking for the resulting sequence. A fixed-path CP model adjusts event times
against processing, arm and buffer capacity, continuous collision exclusions,
and stationary vehicles. It can sample an alternate route after a fixed-path
conflict and revisit paths against a validated schedule. Each proposed plan
must pass the full spatial validator and event replay before it can replace
the incumbent. The objective is the last delivery, then the combined ticks of
loaded and empty translation and turns, including parking returns.

For larger batches, the mission search first tries single-mission insertions
and transfers near the validated incumbent. It preserves the paths of
vehicles whose mission order stays the same and can reuse a path on a
changed vehicle whose endpoint, heading and load match. These proposals keep
the same idle fleet. They release the jobs served by changed vehicles and
the job with the last delivery for retiming. If the mission neighborhoods
have not shortened the makespan and about a minute remains in the budget,
the search also continues from the original compatible seed using the previous
profile's neighborhoods. This can run after a movement-only improvement.
Improvements from both parts pass the same replay gate and compete in the same
lexicographic order. With the mission CLI, `mission_incumbent.json` preserves the
best validated plan generated in the mission neighborhoods, including if the
previous-profile continuation wins overall. The attempted neighborhoods,
timings and winner's origin appear in plan metadata.

For up to four missions and two vehicles, order selection generates the
compatible per-vehicle sequences induced by precedence-respecting orders of
the pieces' missions. It deduplicates the sequences and uses the same ranking,
deadline and iteration limit to decide which to route. This broadens the
order search within a small case. Production modes, sampled paths and time
limits still restrict the scheduling attempts.

Production modes are fixed within each order neighborhood. The ranking
surrogate, a failed routing probe and the CP timing bound apply only within
their respective searches. The plan's bound is explicitly trivial. The CLI
can emit a separate makespan relaxation certificate with `--bound-seconds`.

## Previous parallel profile

The `spatial-parallel` profile builds a live incumbent and improves it with
space-time reservations. It compares validated incumbents by final-unload
makespan and then by movement ticks. The movement score includes loaded and
empty translation and turns. The instance horizon applies through each vehicle's
final pose, including the portion after the final unload.

```bash
python -m fms.cli solve --profile spatial-parallel \
  --instance instances/demo/cell.yaml --routing-seconds 60 --max-iterations 8 \
  --bound-seconds 5 --out artifacts/parallel-cell
python -m fms.cli verify --instance instances/demo/cell.yaml \
  --plan artifacts/parallel-cell/plan.json
```

Use `--retiming-only` to disable the event, assignment and route neighborhoods
for a paired measurement. The existing `spatial-decomposed` (LEGACY, historical serial baseline) and
`spatial-reference` profiles remain selectable. Selecting a profile in the CLI
does not change the instance, and `auto` uses its declared default (the demo
instances `cell` and `expanded` declare `spatial-portfolio`, the D-02 method).

The output includes the exported plan, a replay bundle, activity metrics and
trace-derived views. The makespan certificate reports the lower bound scope and
gap separately from the plan's feasibility status. The analytic lower bound is
available without running an additional solver. A positive `--bound-seconds`
requests a separate CP-SAT relaxation under the solver ledger. A bound for an
offset or local repair model applies to that neighborhood. Validation covers
the model's simulated geometry and custody contract.

## Layout comparisons

```bash
python -m fms.cli optimize-layout --config experiments/parallel_layout_uniform.yaml \
  --out artifacts/layout-uniform
python -m fms.cli optimize-layout --config experiments/parallel_layout_adaptive.yaml \
  --out artifacts/layout-adaptive
```

The design envelopes both allocate 45 seconds, including three uniform calls of
15 seconds or three base calls of 5 seconds and a single finalist call of
30 seconds. These are requested routing/search allowances. Compare actual
timings and solver charges as well. The held-out evaluator uses the same
declared budget in both configs and starts after the design selection is
frozen. The local example visits a bounded neighborhood and reports unvisited
candidates.

The adaptive policy retains a valid incumbent for each design scenario and uses
its best observed objective pair. A candidate remains eligible for more
budget after an inconclusive attempt. Strict primary domination requires a
lower bound for each design scenario and a feasible comparison incumbent. An
equal primary bound leaves the movement tie unresolved. Inspection files
include `design_attempts.json`, `search_history.json`, `selected_layout.json`,
and the held-out results. Use a new output directory for each experimental
comparison.

A disk cache hit revalidates the plan and trace. The ranking bound is recomputed
by the same analytic procedure on every lookup. A separately measured CP-SAT
relaxation belongs to its recorded run. Finite-set optimality based on solver
passes requires new exact evaluations, so use a fresh output directory for that
comparison.

The evidence links on a hit point to the preserved cache input. The lookup
reports its own replay and analytic bound. Its incumbent history is empty
because the lookup performed no search. Timing and solver declarations in
`original_execution` describe the input record with unverified provenance.
