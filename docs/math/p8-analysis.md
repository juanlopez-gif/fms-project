# Paired experiment analysis

`fms.experiments.analysis` consumes held-out evaluation attempts, not design
scores. Each `(scenario_id, replicate_seed, method)` is unique. A successful row
is FEASIBLE or OPTIMAL and independently executable; failed/unknown/timeout rows
retain their status and have null objective and movement. A verified incumbent
at a solver time limit remains FEASIBLE with a separate termination reason.

Raw objective and movement are ticks. Every row declares positive finite
`time_unit_seconds`; all aggregation below uses seconds. Matched methods must
agree on resource signature, realized demand hash, time unit and supplied common
budget. Resource signatures exclude layout coordinates but include physical
capabilities; full instance hashes remain in the raw rows. Method configuration
hashes may differ, while the source snapshot must agree. Inputs with design rows,
nonfinite metrics, duplicate keys or inconsistent paired identities are rejected.

For method m, baseline b, scenario s and repeated paired seed r, let
`d[s,r] = (C[m,s,r] - C[b,s,r]) * seconds_per_tick[s,r]`. Include d only when
both results are executable successes. Compute `d[s] = mean_r(d[s,r])` and then
`estimate = mean_s(d[s])`. Thus three repeated seeds in one scenario do not give
it three times the weight of a scenario with one seed. Negative differences mean
less time. Movement is analyzed identically. Original failures, missing baseline
rows, missing method rows and present-but-incomplete pairs remain explicitly
counted and exported. Conditional successful-run means are never substitutes for
feasibility coverage; differing success rates can introduce selection bias.

Resample complete scenario clusters with replacement, never individual
operations or repeated seeds. Each bootstrap replicate is the equally weighted
mean of the sampled scenario means. A private seeded RNG and canonical row order
make resampling reproducible without altering global random state. The 2.5th and
97.5th percentiles use linear interpolation at `p*(B-1)` in sorted B replicates.
The configured replicate budget defaults to2000 (valid range2..100000).
With fewer than two eligible scenarios, the interval is null with a reason;
with no complete pair the estimate is also null. A degenerate interval from
identical scenario differences is legitimate and is accompanied by counts.

Version 3 uses one sampling unit per fixed plant and realized workload. The
plant records the workspace, source, sink, obstacles and the positions and radii
of fixed equipment. The workload records each release, the ordered operation
sequence and alternative processing durations, merged machine outage intervals
in physical seconds and vehicle availabilities. Both keys use multisets for
unordered inputs. A repeated workload under different starting headings,
routing settings, equipment names or parking treatments stays in the same
sampling unit. This conservative choice can combine physically different
configurations and estimates variation across the sampled plants and workloads.
Configurations, individual attempts, physical input hashes and full model
identities remain available for comparisons within each unit.

Selection freezes the design data first. Every generated evaluation unit is
compared with the design units before the first held-out attempt. The report
repeats this comparison from the source inputs. Directed transport tables are
keyed by their endpoints and, for fleets, vehicle and load mode. Free headings
and angular tolerances that cover the entire circle admit the same approaches.
Versions 1 and 2 retain their original resampling calculations for archived
reports. Standalone legacy rows can use their supplied physical realization
hash or the declared inventory, demand and unit tuple when plant inputs are
unavailable.

These intervals describe resampling variation over the supplied benchmark
scenarios under a scenario-cluster independence assumption. They do not establish
calibrated population uncertainty for all factories, nor a hardware guarantee.
Record seeds as repeats of the same scenario ID rather than inventing independent
case IDs for each repetition.

`runtime_seconds` measures actual work for each recorded attempt, including
verification on a cache hit. The original cache execution remains raw provenance
and is not added again to current run cost. Missing runtime observations produce
an unknown total rather than zero. Cache-hit counts are reported separately.

Exports preserve source rows JSON/CSV, method coverage, paired differences,
per-scenario differences and full summary. Headless pinned Matplotlib produces
standalone PNG/SVG coverage and paired-difference plots, showing absent intervals
explicitly rather than inventing error bars or zero costs. A manifest records
source/configuration and exact file byte hashes; stable SVG hash salt and omitted
render dates support reproducibility. Figures must be visually inspected on the
final run, in addition to numeric and hash checks.
