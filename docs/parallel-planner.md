# Parallel planning and layout evaluation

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
for a paired measurement. The existing `spatial-decomposed` and
`spatial-reference` profiles remain selectable. Selecting a profile in the CLI
does not change the instance, and `auto` uses its declared default.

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
