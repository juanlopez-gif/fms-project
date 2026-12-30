# tools/p17_policies — campaña emparejada de políticas de operación (P17-T06)

`run.py` ejecuta el protocolo congelado `experiments/p17_policies.yaml` (P17-T06a). Informe, piloto y declaración
de coste: `docs/tasks/P17-T06a_protocolo.md` y `docs/tasks/P17-T06a_piloto/`. Lanza la campaña P17-T06b; la recoge
y analiza P17-T06c.

```sh
# desde la raíz del árbol (el fms usado es el de <árbol>/src; src/, instances/ y tools/ del runner sin cambios
# sin commitear)
python tools/p17_policies/run.py [--protocol experiments/p17_policies.yaml] [--work artifacts/p17_policies] \
    [--out MANIFIESTO] [--processes N] [--python PY] [--pilot] [--instances PATH,...]
```

- `--pilot`: solo las 32 unidades del piloto (cell_d05 y two_alviks_high_load × (nominal, 0) y (delay_high, 0) ×
  8 configuraciones). `--instances`: limita la campaña a esas instancias (tramos, ver abajo).
- `--processes`: subprocesos simultáneos (1..6); por defecto `cost.processes` del protocolo.
- `--out`: manifiesto; por defecto `WORK/<src>/manifest.json`.

## Diseño congelado

| Elemento | Valor |
|---|---|
| Instancias | las 8 de `experiments/p15_baseline.yaml` (mismo orden y `content_hash`), con `instances/stress/two_alviks_high_load.yaml` |
| Realizaciones | `nominal` (solo semilla 0) + `delay_low` y `delay_high` (config de `experiments/p14_campaign_simulation.yaml`) × semillas 0..9 = 21 |
| Plan nominal | D-02: `fms solve --profile spatial-portfolio --portfolio-strategy portfolio`, presupuesto determinista por defecto, uno por instancia |
| S1_oldest_nearest | S1, `oldest_request` + `nearest_free` (= `run_strategy(..., 'S1')`) |
| S1_oldest_earliest | S1, `oldest_request` + `earliest_completion` |
| S1_blocking_nearest | S1, `blocking_buffer_first` + `nearest_free` |
| S1_blocking_earliest | S1, `blocking_buffer_first` + `earliest_completion` |
| S0, S2 | `run_strategy` sin políticas ni replan |
| S3_event | S3, `replan = {trigger: event, threshold: 3, decision_ticks: 5}` |
| S3_periodic | S3, `replan = {trigger: periodic, period: 25, decision_ticks: 5}` |
| Ejecuciones | 8 × 21 × 8 = 1344; `max_events` 100000; tope de pared `timeout_seconds` por ejecución |

Ejecución: S0/S2/S3 con `fms.simulation.strategies.run_strategy(instance, plan, config, strategy,
max_events=100000[, replan])`; S1 con `fms.simulation.controller.run(instance, config, max_events=100000,
work_budget=S1_WORK_BUDGET, pick_policy, vehicle_policy)` y `strategy` / `strategy_metrics` añadidos como hace
`run_strategy` (S1 decide sin plan; el plan nominal solo es la referencia de `strategy_metrics`). `config` = el de
la perturbación con `seed` = semilla de realización.

## Filas

Cada fila: `instance`, `perturbation`, `realization_seed`, `configuration`, `strategy`, `config`, `status` (tal
cual del recibo; el runner solo añade `TIMEOUT`, `ERROR` y `NO_NOMINAL_PLAN`), `executable` (`FEASIBLE` y
`verify_execution` del bundle acepta), `verify_exit_code` (0 acepta, 1 rechaza, `null` sin bundle), `complete` y
`complete_reason` (regla D-04 de `tools/p13_evaluation/completeness.run_verdict`: FEASIBLE verificado o DEADLOCK con
certificado aceptado), `makespan` (entero si executable), `operation_metrics` (regla v1 de
`fms.validation.operation_metrics` desde la traza; plan `None` en S1; `null` si la traza no lo permite),
`policies`, `replan_config`, `strategy_metrics`, `wall_seconds`, `peak_rss_kib` (`ru_maxrss` del subproceso),
`run_digest` (sha256 canónico de `{status, executable, strategy_metrics, events}`), `plan_sha256`, `unit_key`,
`error`, `notes`.

Manifiesto (JSON con una fila por línea): `schema`, `protocol`, `protocol_sha256` (bytes del protocolo), `commit`,
`src_tree`, `runner_sha256`, `python`, `ortools`, `timeout_seconds`, `max_events`, `pilot`, `instances` (plan
nominal de cada una: estado, sha256, objetivo, pared del solve), `units`, `rows`.

## Caché y reanudación

- `WORK/<src>/` con `<src>` = id del árbol git de `src/` en HEAD (identidad del código medido).
- `nominal/<instancia>/`: plan nominal resuelto una vez (`nominal.json` guarda su sha256; si el fichero cambia, el
  runner aborta).
- `rows/<unidad>.json`: fila guardada de forma atómica. Al relanzar, una unidad cuya fila guardada tiene la misma
  `unit_key` (instancia, configuración, config, sha256 del plan, tope, `max_events`, sha256 del runner) no se
  repite, sea cual sea su estado (TIMEOUT y ERROR incluidos). Editar solo el coste del protocolo no repite nada;
  relanzar con todo guardado reescribe el mismo manifiesto (salvo `commit` si HEAD cambió).
- `receipts/<unidad>.json.gz`: recibo completo. Nada de esto va al repositorio (`artifacts/` está ignorado).

## Coste y tramos

Declarado en `cost` del protocolo y en `docs/tasks/P17-T06a_protocolo.md` (medido en el piloto). La campaña se
lanza por tramos que caben en una sesión con `--instances` (misma `WORK`): cada tramo escribe su manifiesto
parcial y el último, sin `--instances`, junta las 1344 filas sin repetir ninguna. Para un lanzamiento desacoplado:
`setsid nohup python tools/p17_policies/run.py ... > log 2>&1 &` y guardar el PID; cada ejecución tiene sesión
propia y se mata por grupo al superar el tope.

## Análisis (P17-T06c)

`analyze.py` (solo biblioteca estándar, no importa `fms`) calcula, desde el manifiesto de la campaña, los recuentos
por configuración, las comparaciones emparejadas de H17-1..3 y los intervalos bootstrap del plan congelado
(`experiments/p17_policies.yaml`, `analysis`). Salida determinista. Regeneración desde la raíz del árbol:

```sh
python tools/p17_policies/analyze.py --manifest results/p17_policies/manifest.json --out results/p17_policies
```

Escribe `counts.csv`, `pairs.csv`, `effects.json` y `analysis.md` en `--out` (`manifest.json` es la copia sin
cambios del manifiesto de la campaña P17-T06b).

## Diagnóstico P17-T09-NF3 (`diagnose_nf3.py`)

Comprueba si las variantes S1 llegan a decidir distinto (hallazgo P17-T06c-NF3): espía de `oldest_request` /
`nearest_free` que registra en cada llamada el orden de `blocking_buffer_first` / `earliest_completion` sobre la
misma vista, contrafactuales (una sola llamada cambiada) y trazas de A y B. Informe:
`docs/tasks/P17-T09-NF3_diagnostico.md`; resultado: `results/p17_policies/nf3_diagnosis.json`.

```sh
# desde la raíz del árbol, con PYTHONPATH=<árbol>/src
python tools/p17_policies/diagnose_nf3.py --out results/p17_policies/nf3_diagnosis.json [--processes 3] \
    [--instances PATH,...] [--realizations nominal:0,delay_high:0]
```

## Diagnóstico P17-T09b (`diagnose_t09b.py`)

Causa por firma de las ejecuciones UNKNOWN, TIMEOUT y NO_NOMINAL_PLAN del manifiesto (informe:
`docs/tasks/P17-T09b_diagnostico.md`; resultado: `results/p17_policies/t09b_diagnosis.json`).

```sh
# desde la raíz del árbol; RECIBOS = directorio receipts/ de la campaña P17-T06b
python3 -I tools/p17_policies/diagnose_t09b.py --receipts RECIBOS --out results/p17_policies/t09b_diagnosis.json
# reproducciones (fms del árbol, ≤ 3 procesos, tope de pared 900 s cada una; ~16 min)
PYTHONPATH=src python tools/p17_policies/diagnose_t09b.py --receipts RECIBOS --out JSON --reproduce [--processes N]
```

Sin `--reproduce` solo usa la biblioteca estándar y conserva las reproducciones del `--out` existente.
