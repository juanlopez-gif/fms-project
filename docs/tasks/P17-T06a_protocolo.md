# P17-T06a — Protocolo congelado, runner y piloto de la campaña de políticas de operación

Primera de las tres tareas de P17-T06 (como P15-T12): T06a congela el protocolo y el plan de análisis, escribe el
runner y mide un piloto que justifica el coste (AGENTS.md §13.1, §13.3); P17-T06b lanza la campaña; P17-T06c la
recoge y analiza. Aquí **no** se evalúa ninguna de las hipótesis H17-1..3.

- Protocolo: `experiments/p17_policies.yaml` (sha256 en el manifiesto del piloto).
- Runner: `tools/p17_policies/run.py` (uso, caché y reanudación en `tools/p17_policies/README.md`).
- Test: `tests/integration/test_p17_policies.py`.
- Piloto: `docs/tasks/P17-T06a_piloto/manifest.json` (32 filas, escrito por el runner sin editar).
- Base medida: main `c530d0a`; el piloto se midió con el árbol de `src/` `d8043487a896…` (el mismo de `c530d0a`;
  la rama solo añade el protocolo, el runner, el test y la documentación).

## Diseño congelado

Fijado por el Decisor en el contrato antes de medir, igual para todas las instancias.

| Elemento | Valor |
|---|---|
| Instancias | las 8 de `experiments/p15_baseline.yaml` (mismo orden y `content_hash`), incluida `instances/stress/two_alviks_high_load.yaml` |
| Realizaciones | `nominal` (sin retrasos; solo semilla 0) + `delay_low` y `delay_high` (config idéntico a `experiments/p14_campaign_simulation.yaml`, `realization_key: job_sequence`) × semillas 0..9 = 21 por instancia |
| Plan nominal | D-02: `fms solve --profile spatial-portfolio --portfolio-strategy portfolio`, presupuesto determinista por defecto, uno por instancia (sha256 en cada fila) |
| Configuraciones | `S1_oldest_nearest`, `S1_oldest_earliest`, `S1_blocking_nearest`, `S1_blocking_earliest` (S1 con recogida × vehículo), `S0`, `S2`, `S3_event` (event, umbral 3, decision_ticks 5), `S3_periodic` (periodic, periodo 25, decision_ticks 5) |
| Ejecuciones | 8 × 21 × 8 = **1344**; `max_events` 100000; tope de pared **1800 s** por ejecución (TIMEOUT tal cual) |
| Unidad emparejada | (instancia, perturbación, semilla): las 8 configuraciones sobre la misma realización y el mismo plan nominal |
| Tamaño de efecto | bootstrap pareado (percentil) de la mediana de la diferencia, confianza 0,95, 10000 remuestreos, semilla 17; un par solo entra si sus dos lados son executable; mínimo 10 pares |
| Hipótesis | H17-1 (machine_blocked, blocking_buffer_first − oldest_request en S1), H17-2 (makespan, earliest_completion − nearest_free en S1), H17-3 (makespan con perturbaciones, S3_event − S0): POSITIVE si el extremo superior del intervalo < 0; NEGATIVE si el inferior > 0; INCONCLUSIVE en otro caso o con menos de 10 pares |

Ejecución de cada unidad (en un subproceso con `PYTHONPATH=<árbol>/src`, sesión propia, matado por grupo al
superar el tope):

- S0/S2/S3: `fms.simulation.strategies.run_strategy(instance, plan, config, strategy, max_events=100000[, replan])`.
- S1: `fms.simulation.controller.run(instance, config, max_events=100000, work_budget=S1_WORK_BUDGET, pick_policy,
  vehicle_policy)` y `strategy`/`strategy_metrics` añadidos como hace `run_strategy`. El test
  `test_s1_default_unit_matches_run_strategy` comprueba que `S1_oldest_nearest` da el mismo estado, eventos y
  `strategy_metrics` que `run_strategy(..., 'S1')`.
- Juicio de cada fila sobre el recibo guardado: `verify_execution` del bundle (`verify_exit_code` 0/1/null),
  `executable` = FEASIBLE y verificación 0 (INV-007), `complete` con `tools/p13_evaluation/completeness.run_verdict`
  (regla D-04: FEASIBLE verificado o DEADLOCK con certificado aceptado), `operation_metrics` regla v1 desde la
  traza (plan `None` en S1), `run_digest` = sha256 canónico de `{status, executable, strategy_metrics, events}`.
  Los estados se copian tal cual (INV-011); el runner solo añade TIMEOUT, ERROR y NO_NOMINAL_PLAN.

## Comandos exactos

```sh
# desde la raíz del árbol en la rama de la tarea (src/, instances/ y tools/ del runner sin cambios sin commitear)
~/fms_venv/bin/python tools/p17_policies/run.py --pilot --processes 4 \
    --out artifacts/p17_pilot_logs/manifest_run1.json            # medición (1 h 06 min 51 s de pared)
# tras la última edición del protocolo (coste), mismo WORK: 32 guardadas, 0 pendientes; reescribe el manifiesto
~/fms_venv/bin/python tools/p17_policies/run.py --pilot --processes 4 --out docs/tasks/P17-T06a_piloto/manifest.json
# relanzado una vez más a otro fichero: byte a byte idéntico (cmp) -> reanudable y sin repetir unidades
~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P17-T06a/check_t06a.py "$PWD"   # ORACLE PASS (32 filas, 4 executable)
```

Campaña (P17-T06b), lanzamiento desacoplado y reanudable con el mismo `WORK`:

```sh
setsid nohup ~/fms_venv/bin/python tools/p17_policies/run.py --processes 4 \
    --instances instances/demo/alvik_bottleneck.yaml,instances/demo/cell_d05.yaml,instances/demo/expanded_d05.yaml,instances/tiny/p1_alternatives.yaml,instances/tiny/p2_competing.yaml,instances/perturbations/portable_cell_d05.json,instances/benchmarks/route_templates_d05.json \
    > LOG_others 2>&1 &          # tramo "others"
setsid nohup ~/fms_venv/bin/python tools/p17_policies/run.py --processes 4 \
    --instances instances/stress/two_alviks_high_load.yaml > LOG_high 2>&1 &     # tramo "high_load" (después)
~/fms_venv/bin/python tools/p17_policies/run.py --out results/p17_policies/manifest.json   # junta las 1344 (P17-T06c)
```

## Piloto (32 ejecuciones)

cell_d05 y two_alviks_high_load × (nominal, 0) y (delay_high, 0) × 8 configuraciones, 4 procesos. Planes nominales:
two_alviks_high_load FEASIBLE, makespan 1257, 62,9 s; cell_d05 FEASIBLE, makespan 150, 25,1 s.

Estado por configuración (filas: configuración; columnas: instancia/realización) y pared por ejecución (s):

| Configuración | cell nominal | cell delay_high | high_load nominal | high_load delay_high |
|---|---|---|---|---|
| S1_oldest_nearest | DEADLOCK* 21,4 | DEADLOCK* 25,4 | DEADLOCK* 260,9 | DEADLOCK* 318,5 |
| S1_oldest_earliest | DEADLOCK* 20,6 | DEADLOCK* 25,1 | DEADLOCK* 254,6 | DEADLOCK* 322,5 |
| S1_blocking_nearest | DEADLOCK* 21,3 | DEADLOCK* 24,8 | TIMEOUT 1800,2 | TIMEOUT 1800,2 |
| S1_blocking_earliest | DEADLOCK* 21,7 | DEADLOCK* 25,0 | TIMEOUT 1800,2 | TIMEOUT 1800,2 |
| S0 | FEASIBLE✓ 23,3 (150) | DEADLOCK* 13,0 | INVALID 76,3 | INVALID 102,5 |
| S2 | FEASIBLE✓ 24,5 (150) | DEADLOCK* 14,7 | INVALID 76,8 | INVALID 159,2 |
| S3_event | FEASIBLE✓ 25,7 (150) | DEADLOCK* 106,5 | INVALID 71,0 | TIMEOUT 1800,2 |
| S3_periodic | FEASIBLE✓ 45,2 (150) | DEADLOCK* 102,5 | INVALID 1665,3 | TIMEOUT 1800,2 |

✓ = executable (FEASIBLE y `verify_execution` acepta; makespan entre paréntesis). * = DEADLOCK complete (certificado
aceptado por el comprobador independiente: `verify_dock_deadlock` en S1, `verify_order_deadlock` en S0/S2/S3).
Recuento: 4 FEASIBLE executable, 16 DEADLOCK (todas complete), 6 INVALID (bundle rechazado por `verify_execution`,
`verify_exit_code` 1; diagnóstico `PERTURBATION_HISTORY: observation pose differs from continuous physical
history`), 6 TIMEOUT. Las filas S1 llevan `policies` con el nombre y la versión de su configuración; las S3, su
`replan_config`. Todas las filas con traza llevan `operation_metrics`.

Se publica tal cual: S1 termina en DEADLOCK en cell_d05 incluso en nominal (como en la sonda del Decisor), y en la
instancia de carga alta S0/S2/S3 salen INVALID incluso en nominal aunque `fms solve` declaró el plan executable
(hallazgo en el informe de implementación; no se toca `src/`). Esto anticipa pocos pares executable en las
comparaciones de S1 y en la instancia de carga alta; la regla de decisión escrita (mínimo 10 pares, si no
INCONCLUSIVE) lo cubre sin cambiar el diseño.

## Coste medido y extrapolado (1344 ejecuciones)

- Piloto: suma de pared de las 32 ejecuciones = 14649 s (cell_d05 540,6 s, media 33,8 s; two_alviks_high_load
  14108,8 s, media 881,8 s, con 6 TIMEOUT a 1800 s); pared total con 4 procesos = 4011 s (1 h 06 min 51 s,
  incluidos los 88 s de los dos planes nominales).
- Regla de extrapolación: la instancia de carga alta a su media del piloto; las otras 7 (no medidas) a 2 × la
  media de cell_d05 = 67,6 s (margen). Cada instancia: 21 × 8 = 168 ejecuciones.
- estimated_total_seconds = (168 × 881,8 + 7 × 168 × 67,6) / 4 + 238 s de planes nominales
  = (148143 + 79497) / 4 + 238 = 57148 → **57200 s ≈ 15,9 h** con 4 procesos.
- worst_case_seconds = todas en TIMEOUT: 1344 × 1800 / 4 + 8 × 600 s de planes nominales = **609600 s ≈ 7,1 días**.
- Memoria pico: 1342 MB (`ru_maxrss` del subproceso, S2 delay_high en carga alta); proceso padre 21 MB. Se
  declaran **2048 MB por proceso × 4 procesos = 8192 MB ≤ 10240 MB** (la máquina tiene 4 núcleos visibles y 15 GB).
  Las ejecuciones en TIMEOUT no informan `ru_maxrss`; observadas con `ps` a los 25 min estaban en 360–400 MB.

## Tramos (AGENTS.md §13.3)

Ningún tramo útil cabe en una sesión de 3 h, así que la campaña se lanza **desacoplada** (`setsid nohup`, PID en
`~/fms_agent_runs/tasks/<tarea>/`) y se recoge en una tarea posterior con precondición de espera, como piden las
notas del proyecto para procesos largos. Es reanudable: un tramo interrumpido se relanza con la misma orden y no
repite ninguna unidad guardada.

| Tramo | Instancias | Ejecuciones | Estimado (s) | Peor caso (s) |
|---|---|---|---|---|
| others | las 7 que no son de carga alta | 1176 | 20100 (~5,6 h) | 533400 |
| high_load | two_alviks_high_load | 168 | 37100 (~10,3 h) | 76200 |
| total | 8 | 1344 | 57200 | 609600 |

## Veredicto

H-T06a: POSITIVE — el protocolo queda congelado con las 8 configuraciones, instancias y perturbaciones de las
fuentes, plan de análisis y coste medido; el runner es reanudable (relanzado: 0 pendientes y manifiesto idéntico byte
a byte) y determinista (`test_unit_deterministic`), ejecuta las 8 configuraciones y el piloto de 32 filas registra
para cada una su estado tal cual, la verificación independiente, la completitud D-04 y las métricas de operación
(oráculo `check_t06a.py`: ORACLE PASS). Que 16 filas salgan DEADLOCK, 6 INVALID y 6 TIMEOUT no la hace NEGATIVE: se
publica tal cual.
