# Planificación y simulación de una célula flexible de fabricación

El FMS recibe una descripción de la fábrica y de los pedidos en JSON o YAML. Asigna operaciones a máquinas, programa los brazos y el transporte, y busca rutas compatibles con la geometría de la célula. Su objetivo primario en el modelo físico es terminar la última entrega lo antes posible. Los perfiles espaciales pueden reducir además el movimiento de los vehículos entre planes con el mismo tiempo de entrega. El plan incluye las acciones, sus recursos y sus intervalos en ticks.

| Decisión del usuario | Dónde se configura |
| --- | --- |
| Qué hay que fabricar | Trabajos, precedencias, alternativas de máquina y duraciones de cada operación en la instancia |
| Qué puede hacer la célula | Máquinas, calendarios, brazos, buffers, vehículos, muelles, aparcamientos, obstáculos y dimensiones |
| Cómo representar el tiempo y el espacio | Horizonte, segundos por tick, resolución, conectividad, orientaciones y tolerancias |
| Qué búsqueda ejecutar | Perfil, semilla, workers, segundos de solver y de rutas, estrategia del portfolio, límite de eventos y número de iteraciones |
| Qué diseño comparar | Conjunto de layouts y partición de escenarios de diseño y evaluación en la campaña |

### Elegir el perfil

- `processing` calcula un calendario de máquinas. El óptimo de ese modelo sirve como referencia para las restricciones adicionales.
- `handling` y `fleet` incorporan, por etapas, manipulación, ocupación de buffers y transporte temporal.
- `spatial-reference` resuelve el modelo discreto conjunto. La declaración de optimalidad se refiere al modelo y a la discretización indicados en su certificado.
- `spatial-decomposed`, `spatial-parallel`, `spatial-missions` y `spatial-portfolio` buscan planes coordinados con un presupuesto. Un plan factible validado puede tener margen de mejora. En el portfolio, `--portfolio-strategy missions_first` activa explícitamente la estrategia que empieza por misiones.
- `simulate --replan` ejecuta el controlador simulado y guarda el último prefijo verificado. `optimize-layout` compara los candidatos de un conjunto finito según la configuración de la campaña.

### Instalar y reproducir

La distribución de referencia usa CPython 3.12 en Linux x86-64. El wheel contiene una huella del código y el CLI identifica por separado los JSON/YAML de la raíz de datos y de las carpetas `instances/` y `experiments/`. Cada plan incluye además el hash de su instancia. El paquete de evidencia de esta fase incluye las dependencias con hashes, el wheel y los comandos de instalación sin red. Para desarrollar a partir de este árbol se puede construir el wheel con los siguientes comandos.

```bash
python3.12 -m venv .venv
unset PYTHONPATH
py="$PWD/.venv/bin/python"
"$py" -m pip install --require-hashes -r requirements.lock
"$py" -m pip wheel --no-build-isolation --no-deps . -w dist
"$py" -m pip install --no-deps --force-reinstall dist/fms_research-0.1.0-py3-none-any.whl
"$py" -m pip check
```

### Ejecutar un ejemplo

Desde la raíz de datos, este ejemplo resuelve primero la relajación de procesamiento y después un problema espacial pequeño. Cada intento espacial y cada simulación P9 requiere un directorio nuevo o vacío. Los presupuestos de este ejemplo se expresan en segundos de reloj. El límite de eventos cuenta los eventos emitidos.

```bash
fms="$PWD/.venv/bin/fms"
salida=$(mktemp -d)
"$fms" snapshot
"$fms" validate-instance --instance instances/tiny/p1_alternatives.yaml
"$fms" solve --profile processing --instance instances/tiny/p1_alternatives.yaml --out "$salida/procesamiento"
"$fms" verify --instance instances/tiny/p1_alternatives.yaml --plan "$salida/procesamiento/plan.json"
"$fms" solve --profile spatial-reference --instance instances/tiny/p6_joint.json --out "$salida/espacial"
"$fms" spatial-replay --instance instances/tiny/p6_joint.json --plan "$salida/espacial/plan.json" --out "$salida/replay"
"$fms" simulate --replan --instance instances/perturbations/portable_cell.json --routing-seconds 30 --max-events 100000 --out "$salida/control"
"$fms" simulate --replan --instance instances/perturbations/portable_cell.json --checkpoint "$salida/control/checkpoint.json" --routing-seconds 30 --out "$salida/reanudado"
```

El primer caso tiene óptimo 5 en el modelo de procesamiento. El caso espacial de referencia tiene óptimo 12 ticks hasta entrega y 4 de movimiento. El certificado espacial y la traza identifican la instancia, el plan y las verificaciones efectuadas. La reanudación usa el checkpoint del intento seleccionado. Para abrir un resultado, localice la animación y el Gantt en el directorio de su intento.

El CLI devuelve 0 al completar el comando con el resultado pedido, 2 ante una entrada o destino rechazados, 3 cuando la consulta de aceptación sigue abierta y 4 para los resultados operativos sin plan verificable, incluidos los agotamientos de presupuesto. `solve` devuelve 5 para `MODEL_INVALID`. El JSON distingue un límite de búsqueda, una imposibilidad demostrada y una violación física concreta.

### Evidencia y estado

La implementación se identifica con `fms snapshot`. El estado efectivo y la aceptación histórica de P0–P10 se consultan mediante `fms status` en el directorio del proyecto. La matriz de remediación, los recibos, las revisiones, la decisión de integración y el saldo de la fase se conservan junto a la auditoría. [Matriz de los 31 hallazgos](artifacts/implementacion_auditoria_2026-12-02/matriz.json) · [Backlog](docs/backlog.yaml) · [Contrato de aceptación](fms_agent_blueprint/ACCEPTANCE_CONTRACT.md)

## Cronología de desarrollo P0–P10

Los apartados siguientes conservan los procedimientos, resultados y presupuestos registrados en cada hito histórico.

### Entorno histórico

Python 3.12. El anfitrión tiene PYTHONPATH de ROS; eliminarlo en cada comando.

```bash
python3 -m venv .venv
env -u PYTHONPATH .venv/bin/python -m pip install -r requirements.lock
env -u PYTHONPATH .venv/bin/python -m pip install --no-build-isolation --no-deps -e .
env -u PYTHONPATH .venv/bin/python -m pytest -q
env -u PYTHONPATH .venv/bin/python -m fms.cli --help
```

El comando `python` del contrato se obtiene activando `.venv/bin/activate`.
No se requiere modificar el Python del sistema. La ausencia de Git se resuelve
con snapshots SHA-256; consultar ADR 0001. Las dependencias se fijan incluyendo
transitivas. Los logs de instalación y revisiones se conservan en artifacts/p0.

### Desarrollo y reanudación

Consultar `state/project_state.json`, `docs/backlog.yaml` y eventos antes de
repetir una acción cuyo resultado sea incierto. Ejecutar `fms.cli orchestrate
--config orchestration.yaml --resume` para reconciliar tareas persistidas.
La integración inicial usa sesiones reales del anfitrión; no constituye aún
la automatización invocable requerida para P10. Revisiones de replay solo
verifican la máquina de estados, jamás aprueban una fase real.

### Límites actuales

Los comandos operativos se incorporan secuencialmente; una interfaz no
implementada no se presenta como funcional. Aceptación global debe devolver
fallo mientras haya requisitos pendientes. No hay validación sobre robots reales.

P0 implementa `validate-instance`, `status`, `snapshot`, `export-schemas`,
`orchestrate` (inicialización/reconciliación) y `acceptance` (fallo explícito hasta
la auditoría global). Errores de contrato retornan 2; aceptación incompleta
retorna 3. P1 añade los comandos de scheduling descritos debajo; P4 añade simulación temporal independiente.

### Referencia P1 de procesamiento

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --instance instances/tiny/p1_alternatives.yaml --out artifacts/p1/example
env -u PYTHONPATH .venv/bin/python -m fms.cli verify --instance instances/tiny/p1_alternatives.yaml --plan artifacts/p1/example/plan.json
```

Con el perfil `processing`, `solve` y `verify` implementan `PROCESSING_ONLY`: máquinas alternativas,
releases, precedencias, calendarios y makespan de procesamiento. El plan se exporta
como `TEMPORAL_RELAXATION`, con las restricciones físicas todavía omitidas
identificadas explícitamente. Su objetivo acaba al finalizar el último proceso;
no representa la descarga final en salida ni certifica ejecución o colisiones.
El checker verifica factibilidad de este perfil, no la prueba de optimalidad del
solver. Un resultado sin incumbente no contiene acciones ni objetivo/gap.

Los calendarios están expresados en ticks y se interpretan como unión de
indisponibilidades; duraciones y releases en segundos se redondean hacia arriba.
`instances/tiny/p1_expected.json` documenta cuatro óptimos manuales. El enumerador
independiente de `fms.validation.enumeration` recorre asignaciones e inicios
enteros con límite explícito de nodos; un presupuesto agotado devuelve
`BUDGET_EXHAUSTED` y `exhaustive=false`, nunca una prueba de infactibilidad.

Códigos: 0 solución/check correcto, 2 error de entrada, 3 aceptación global
incompleta, 4 solve sin incumbente o plan inválido, 5 modelo CP-SAT inválido.
Los estados estructurados distinguen `INFEASIBLE`, `UNKNOWN` y `MODEL_INVALID`.
Los perfiles espaciales P6, layout P7 y experimentos P8 se describen debajo.

### P2: manipulación y buffers con transporte abstracto

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --profile handling --instance instances/tiny/p2_single.yaml --out artifacts/p2/example
env -u PYTHONPATH .venv/bin/python -m fms.cli verify --instance instances/tiny/p2_single.yaml --plan artifacts/p2/example/plan.json
```

`--profile processing` conserva P1. El modo predeterminado auto usa el campo
`default_solver_profile` de la instancia, cuyo valor por defecto es processing.
`handling` exige referencias explícitas `layout.source_dock_id/sink_dock_id`
y `handling_transport.travel_times`, lista dirigida de origen/destino de dock y
`duration` en segundos. No se deduce simetría ni se crean docks invisibles.
El ejemplo P2 de una pieza termina descargada en salida en 15 ticks, calculables
como 1+2+1+1+3+1+1+4+1. La formulación reserva IN, OUT y máquina durante toda su
ocupación; brazos vuelven a home dentro de la duración declarada. Los docks
incluyen carga, espera hasta partir, espera después de llegar y descarga.

El perfil exportado es `HANDLING_ABSTRACT_TRANSPORT` / `TEMPORAL_RELAXATION`.
Cada misión usa un portador abstracto propio; no se asignan vehículos de la flota
ni se certifica capacidad agregada, viajes vacíos, continuidad de posiciones,
cinemática de vehículos o colisiones. El alcance circular del brazo es aproximado; obstáculos se rechazan
explícitamente en este perfil hasta implementar geometría. El checker reconstruye
estados de pieza y distingue las reservas de una pieza físicamente en transferencia.
Esto no sustituye el simulador de eventos de P4 ni valida robots reales.

Leases persistentes en `state/solver_budget.json` limitan las llamadas FMS a CP-SAT
antes de ejecutarlas. Saldo agotado produce UNKNOWN sin invocar solver; checks
sin solver siguen disponibles. El consumo medido, reservas inciertas y cargo
conservador histórico se informan por separado; véase ADR 0006.

### P3: flota temporal

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --profile fleet --instance instances/tiny/p3_single.yaml --out artifacts/p3/example
env -u PYTHONPATH .venv/bin/python -m fms.cli verify --instance instances/tiny/p3_single.yaml --plan artifacts/p3/example/plan.json
```

`fleet` exige `fleet_transport.travel_times`: vehículo, modo loaded/empty,
extremos `{kind: dock|parking|initial, id: ...}` y duración en segundos.
`load_class` y `compatible_load_classes` predeterminan general; capacidad uno
no sustituye compatibilidad. `initial_location_ref` es obligatorio cuando posición
inicial coincide con dock/parking; `terminal_parking_id` opcional exige un viaje
vacío físico al terminar. Sin él, el vehículo permanece en último dock hasta H.

El fixture tiene óptimo manual 19 ticks y movimiento 8, coincidente con enumeración
independiente acotada. Se exportan `vehicle_timeline` completo desde 0 hasta H,
`vehicle_sequences`, reservas y estados terminales de todos los vehículos,
incluidos ociosos. Servicios C/D comparten vehículo, brazo y dock. Cada viaje
vacío está exportado; el cierre de circuito lógico no es un viaje gratuito.

`FLEET_TEMPORAL` sigue siendo `TEMPORAL_RELAXATION`, executable=false: tiempos
mínimos dirigidos no demuestran ausencia de colisiones ni rutas ejecutables.
Se conservan estados/cotas de ambas pasadas y solo dos OPTIMAL certifican
lexicografía. El checker valida factibilidad temporal, no demuestra optimalidad.
Véanse ADR 0007 y docs/math/p3_fleet.md; replay y geometría se añaden en P4/P5 debajo.

### P4: independent temporal replay and local dispatch

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli simulate --instance instances/tiny/p3_single.yaml --plan instances/regression/p4_fleet_plan.json --out artifacts/p4/replay
env -u PYTHONPATH .venv/bin/python -m fms.cli simulate --mode policy --instance instances/tiny/p3_single.yaml --out artifacts/p4/policy
```

Both commands export `trace.json`, `replay_report.json`, `metrics.json` and
`gantt.svg`. Replay preserves exact plan times; a failed precondition returns
INVALID_PLAN and exit 4. P1/P2 replay returns UNSUPPORTED_PROFILE; their solve and
verify commands remain supported. Policy dispatches longest-waiting pieces with
nearest compatible available vehicles without invoking a solver. It can report
STALLED_ENGINE; `--max-events 0` demonstrates BUDGET_EXHAUSTED. Future release or
availability produces a recorded TEMPORARY_BLOCK. A stall is not called deadlock
without a closed wait cycle and exhausted alternatives.

Trace snapshots expose physical pieces separately from buffer reservations,
machine ownership, cargo and active actions. Metrics/Gantt derive from this trace.
Temporal completion does not certify geometry, collisions, hardware or P9 delays.
The included plan fixture was exported by a real P3 solve; its independently
contrasted values are Cmax 19, loaded movement 5, empty movement 3, processing 3,
machine occupation 5, machine blocking 0, arm r1 service 4 and mission occupation 9.

### P5: geometry and spatial replay

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli spatial-replay --instance instances/tiny/p5_spatial.yaml --plan instances/regression/p5_spatial_plan.json --out artifacts/p5/demo
env -u PYTHONPATH .venv/bin/python -m fms.cli visualize --trace artifacts/p5/demo/trace.json --out artifacts/p5/view.html
env -u PYTHONPATH .venv/bin/python -m fms.cli route --instance instances/tiny/p5_spatial.yaml --vehicle v1 --origin initial:v1 --destination dock:source_dock --out artifacts/p5/route.json
```

`spatial-replay` preserves every temporal action and exports trace, trajectories,
report, metrics, a reusable bundle, `animation.html`, `snapshot.png` and `gantt.svg`.
Open HTML directly: play/pause, clock, tick/event stepping, slider, speed and piece
inspection work offline. No browser server or network dependency is required.
The differential counterpart is `p5_differential.yaml` / `p5_differential_plan.json`.
Both fixtures were generated with actual budgeted P3 solves; their initial
positions are physically inside the cell. The older temporal-only p3 fixture at
(0,0) intentionally fails spatial checking.

The mobile model is a conservative disk, radius + margin, with solid machines,
arms, buffers and rectangle obstacles. Angles are radians; differential
`turn_seconds` is seconds per 90-degree turn and must be positive for spatial use.
`spatial_config` sets resolution, 4/8 connectivity, tolerance and route budgets.
Docks/parking may require yaw. See ADR 0009 and docs/math/p5-spatial.md.

A full simulated plan receives `SPATIOTEMPORAL_VALIDATED` only after temporal
checking, event replay and independent continuous mobile checking all pass.
A route alone stays executable=false. Failed routes, time mismatches and detected
collisions return exit 4 and visible warnings; the scheduler is never silently
retimed. `NO_PATH_IN_DISCRETIZATION` is not continuous infeasibility, and timeouts
are `BUDGET_EXHAUSTED`. Multi-vehicle coordination/refinement remains P6; articulated
arm collision geometry and hardware certification are outside this disk model.

### P6: joint scheduling and coordinated routes

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --profile spatial-reference --instance instances/tiny/p6_joint.json --out artifacts/p6/reference
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --profile spatial-decomposed --instance instances/demo/cell.yaml --routing-seconds 30 --max-iterations 3 --out artifacts/p6/cell
env -u PYTHONPATH .venv/bin/python -m fms.cli solve --profile spatial-decomposed --instance instances/demo/expanded.yaml --routing-seconds 30 --max-iterations 3 --out artifacts/p6/expanded
env -u PYTHONPATH .venv/bin/python -m fms.cli verify --instance instances/demo/cell.yaml --plan artifacts/p6/cell/plan.json
env -u PYTHONPATH .venv/bin/python -m fms.cli visualize --trace artifacts/p6/cell/trace.json --out artifacts/p6/cell/view.html
```

The reference jointly optimizes production, handling, carrier assignment and
finite-graph paths. It has no fixed seed schedule. Its exactness is limited to
the supplied graph, horizon, finite orientations, disk footprint and explicit
idle/terminal policies. The tiny instance has independently enumerated Cmax12
and movement4. `--graphs` optionally supplies a JSON vehicle-ID-to-P5-graph mapping;
`--routing-seconds` bounds reference graph/model construction. Solver calls also
remain subject to instance limits and the persistent global ledger.

The decomposition selects a handling seed, routes with continuous space-time
reservations, then records conflicts and reconstructs schedules. It is a feasible
heuristic with an explicitly trivial zero bound, without a global optimality
claim. Its routing wall budget and iteration count are finite. Failed heuristic
routing and exhausted budgets never become a physical infeasibility certificate.

Both export `FLEET_SPATIAL`, using actual route-linked durations instead of P3
travel-table times. MOVE/EMPTY_MOVE can include WAIT and TURN. The secondary
objective counts translation and turn ticks, excluding waits and service.
Required demos retain all4/8 AMRs,3/6 machines and6/12 jobs; the expanded jobs
have3 stages. Spatial solve exports the plan, exact trajectories, event trace,
metrics, recheckable bundle, HTML animation, PNG and Gantt. Only a passing
independent event replay plus temporal and continuous geometry checks promotes
the bundle to executable simulated evidence. `spatial-replay` consumes these
supplied trajectories without silently rerouting them. See ADR0010 and
[the P6 formulation](docs/math/p6-spacetime.md).

`solve` defaults to `--profile auto`: it reads the explicit instance field
`default_solver_profile`, defaulting to processing for legacy instances. Both
demo files declare spatial-decomposed, so the contract command
`solve --instance instances/demo/cell.yaml --out artifacts/demo` performs the
full coordinated pipeline. An explicit `--profile` overrides the instance field;
no filename or example size controls profile selection.

`certify-missions` uses the ordered mission bound by default. Use
`--bound-profile closed-docks` to also enforce one tick of separation between
successive loads or successive unloads at the same dock.

```bash
fms certify-missions --instance instances/tiny/p6_joint.json --plan artifacts/p6/reference/plan.json --bound-profile closed-docks --solver-seconds 2 --out artifacts/p6/reference/dock-certificate.json
```

The additional bound concerns makespan in the exact ordered-mission scope with
exact service endpoint poses and strictly separated closed vehicle disks.
Comparison replays the plan and verifies these conditions in rational arithmetic.
A plan that passes replay but fails the exact witness receives `scope_unverified`
without a gap. The bound keeps vehicle orders, modes and routes free and leaves
the released plan and nominal layout evaluation unchanged.

### P7: finite layout optimization

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli optimize-layout --config experiments/layout.yaml --out artifacts/layout
```

The strict configuration declares scenarios and disjoint design/held-out IDs,
a finite candidate list, a common evaluator preset, and enumeration or bounded
local search. Instance paths resolve against `--root` (the project directory by
default). Candidate machine moves translate attached buffers/docks; arms and
parkings have explicit positions. Initial vehicle poses attached to moved
resources follow them. Resource IDs, capacities, profiles, jobs and fixed
source/sink remain unchanged. Temporal travel tables are rejected so obsolete
geometry-dependent times cannot leak into P6 evaluation.

Every eligible candidate completes every design scenario with independent
temporal, event and spatial certificates. Selection minimizes mean final-unload
makespan and then physical motion ticks. Invalid geometry, finite-reference
INFEASIBLE, UNKNOWN/timeouts and certified feasible results remain distinct;
missing costs are null. The included three-position tiny example selects the
centre (design Cmax12); its frozen selection evaluates held-out longer and
fractional processing cases separately. Exact enumeration claims only the best
layout in the declared finite set when all relevant inner solves are certified.
Local descent uses seeded nearest candidate neighbours, visited memory and a
finite evaluation cap; it is always labelled heuristic.

Outputs include `manifest.json`, `candidates.jsonl`, `exclusions.json`,
`selected_layout.json`, `design_results.csv`, `oos_results.csv`,
`search_history.json`, `design_scores.svg`, `evaluation_receipts.json` and hashed plan/bundle/metric
files. The selection is written before held-out evaluation and its hash links
all held-out rows. A run without an eligible candidate exits4; schema errors
exit2. Other successful layout runs exit0, without claiming global optimality.
Positive cache entries bind full inputs/configuration/seed/discretization and
the code snapshot; every hit repeats the independent replay and physical metric
calculation. Actual and original cached computation are reported separately.
See [the layout formulation](docs/math/p7-layout.md) and ADR0011 for conservative
admissibility, budget and optimality scope. P7 implementation is subject to the
same independent acceptance gates; this command does not approve its own phase.

### P8: paired baselines, real ablative controls and reproducible analysis

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli benchmark --config experiments/comparison_tiny.yaml --out artifacts/benchmark-tiny
env -u PYTHONPATH .venv/bin/python -m fms.cli benchmark --config experiments/comparison.yaml --out artifacts/benchmarks
env -u PYTHONPATH .venv/bin/python -m fms.cli analyze-benchmark --rows artifacts/benchmarks/raw_runs.jsonl --out artifacts/benchmarks-reanalysis --bootstrap-seed 2026 --bootstrap-samples 1000
```

A is distance-selected layout plus real longest-wait/nearest-feasible local
spatial dispatch, with no CP invocation. B uses exactly that layout with P6;
C selects a layout using P7 design operation and then freezes it before held-out
execution. Every executable run passes the same temporal/event/continuous checks.
`comparison.yaml` predeclares 108 finite attempts across six held-out strata and
three paired solver seeds. Failures/timeouts retain null metrics and diagnostics.
Use a new output directory for each campaign; existing attempts are never erased.

Four functional controls compare fixed/optimized parking (against C), distance/
traffic-aware design (B/C), local/advance IN admission (against A), and local/
CP-coordinated arm choices (against A). Inventory and realized demand stay equal
within every comparison. Source rows, frozen selection, exact instance/resource/
realization hashes, budgets, cache state, true runtimes and evidence are saved.
Per-factor analyses use their proper reference; changing resource counts occurs
only between labeled scenario strata. Scientific PNG/SVG plots are headless and
regenerate from raw data without solver work. C need not win for a valid campaign.

The larger `experiments/comparison_demo.yaml` preserves all resources and jobs of
both demos and uses bounded decomposition; it is separate from CI smoke. See
[experiment formulation](docs/math/p8-experiments.md),
[statistical interpretation](docs/math/p8-analysis.md) and ADR0012 for model scope,
finite budgets, scenario generation, failure coverage and uncertainty limits.
These experiments are simulations and do not validate physical robots.

### P9: seeded disturbances, state recovery and simulated portability

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli simulate --instance instances/perturbations/portable_cell.json --perturbations instances/perturbations/delays.json --replan --out artifacts/p9/demo
env -u PYTHONPATH .venv/bin/python -m fms.cli verify-perturbation --bundle artifacts/p9/demo/perturbation_bundle.json
env -u PYTHONPATH .venv/bin/python -m fms.cli visualize --trace artifacts/p9/demo/actual_trace.json --out artifacts/p9/demo/review.html
env -u PYTHONPATH .venv/bin/python -m fms.cli portability --config experiments/portability.json --out artifacts/p9/portability
```

The explicit `--replan` policy generates spatial intents from reconciled observed
state, preserves every begun action, and repairs the residual work with the same
serial spatial dispatcher. It does not consume `--plan`; that option retains exact
nominal replay. Seeded process/handling delays extend real Engine occupancy,
while delayed vision frames preserve capture/receive times. Lost acknowledgements
and duplicate submissions use one physical action ID and produce one effect.
All outcomes are simulations, with no physical robot commands.

Outputs include nominal comparison, actual trace, observations, commands,
acknowledgements, retries, replans, safe stops, JSON checkpoints, independently
recheckable bundle, metrics, Gantt, animation and PNG. `--checkpoint FILE --replan`
restores a saved physical prefix; add `--repair` to resume an explicitly stopped
simulated controller. CLI requires an unchanged source snapshot. Begun moves
complete their reserved route, and loaded carriers/buffers/machines keep custody.
Timeouts retain state and do not claim infeasibility. Invalid initial geometry
can produce SAFE_STOP_FAILED because no safe physical initial pose exists.

The portability campaign uses two hypothetical profiles with different footprint,
speed and nonzero turn time, three seeds and compatible/narrow/blocked entrances.
Graphs and actual route times are regenerated. No brand-specific algorithm or
hardware validation is claimed. See [the physical contract](docs/math/p9-perturbations.md),
[adapter semantics](docs/math/p9-adapters.md) and ADR0013. Independent P9 acceptance
and global completion remain supervisor decisions.

### P10: bounded runtime and final acceptance

`CodexBackend` invokes the installed Codex CLI using the existing ChatGPT login,
with fresh isolated sessions, actual command events and usage, process-group
cancellation and durable invocation identities. No API-key fallback is configured.
Host session telemetry and actual CLI invocations share the cumulative152-call
budget; the original108000-second wall clock and3600-second solver allowance
remain persistent. `orchestration.yaml` is an initialization preset and cannot
reset an existing run's budget or clock.

Run the authorized fixture proof directly, outside `Supervisor.run_check`:

```bash
env -u PYTHONPATH .venv/bin/python -m fms.cli orchestrate --config orchestration.yaml --runtime-cycle artifacts/p10/runtime --interrupt-after-review
env -u PYTHONPATH .venv/bin/python -m fms.cli orchestrate --config orchestration.yaml --runtime-cycle artifacts/p10/runtime --resume
```

The first command deliberately terminates its runner with SIGKILL after two real
calls and durable review evidence. Resume performs correction and new review,
using fresh correction/review pairs (at most eight total calls). Existing output requires explicit `--resume`; uncertainty
never triggers an automatic repeated mutation. This is a declared fault-injected
fixture experiment, separate from the full project's independent reviews.

The final pipeline supplies real receipts, JUnit shards and integration artifacts
to `python -m fms.orchestration.acceptance --config CONFIG --out MANIFEST`.
`Supervisor.register_final_evidence` validates the source-bound manifest. After
P0–P9 acceptance and P10's two clean engineering rounds, a new final auditor C is
registered, then P10 can be accepted. `fms acceptance --out artifacts/acceptance`
recomputes the conjunction and returns3 while incomplete,0 only when verified.
No manually set completion flag is accepted. Source changes, missing/tampered
artifacts, failed/skipped tests, stale reviews and missing real runtime evidence
prevent completion. All physical demonstrations remain simulations.

Runtime reviews may return additional genuine findings. Every observation is
persisted, all findings reach the next executor, and fresh correction/review
pairs continue up to eight actual calls. Exhaustion or a blocked provider returns
exit4 and cannot verify the cycle. The fixed regression includes undeclared
list/dictionary statuses; prior review artifacts are never overwritten.
