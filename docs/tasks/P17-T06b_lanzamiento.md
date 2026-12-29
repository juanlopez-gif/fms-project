# P17-T06b — Lanzamiento de la campaña de políticas de operación

Tarea OPERATIONS: solo lanza la campaña congelada en P17-T06a. No la espera, no la analiza (P17-T06c).

## Identidad de la campaña

- Clon: `/home/iselenovo/fms_project_p17_policies`, `HEAD` desacoplado en `a693548fd3269ef253290b774d6233efba386a33` (main, contiene P17-NF1 `cfd23a2`). Limpio, sin `state/`.
- Árbol de `src`: `43e4bd43750b61dd138909e92c89bf1ae5fd44bb`.
- Comando exacto (cwd en el clon):

```
cd /home/iselenovo/fms_project_p17_policies && setsid nohup /home/iselenovo/fms_venv/bin/python tools/p17_policies/run.py --protocol experiments/p17_policies.yaml --work /home/iselenovo/fms_agent_runs/tasks/P17-T06b/work --out /home/iselenovo/fms_agent_runs/tasks/P17-T06b/manifest.json > /home/iselenovo/fms_agent_runs/tasks/P17-T06b/campaign.log 2>&1 < /dev/null & echo $! > /home/iselenovo/fms_agent_runs/tasks/P17-T06b/campaign.pid
```

- PID: **772933**. `$!` devolvió 772932 (la subshell de fondo, padre de run.py); se corrigió `campaign.pid` con el PID real de run.py (`pgrep -f '[t]ools/p17_policies/run.py --protocol'`), con `/proc/772933/cwd` = el clon.
- Inicio: 2026-12-28T13:07:55Z.

## Planes nominales (tal cual del log)

| Instancia | exit | estado | pared |
|---|---|---|---|
| stress/two_alviks_high_load | 0 | FEASIBLE | 63,809 s |
| demo/alvik_bottleneck | 0 | FEASIBLE | 3,758 s |
| demo/cell_d05 | 0 | FEASIBLE | 22,318 s |
| demo/expanded_d05 | 0 | FEASIBLE | 71,926 s |
| tiny/p1_alternatives | 2 | None | 1,083 s |
| tiny/p2_competing | 0 | FEASIBLE | 1,801 s |
| perturbations/portable_cell_d05 | 0 | FEASIBLE | 1,343 s |
| benchmarks/route_templates_d05 | 0 | FEASIBLE | 1,647 s |

`tiny/p1_alternatives` no produjo plan nominal (exit 2, sin estado): el runner lo marca `NO_NOMINAL_PLAN`. Se anota tal cual; no se corrige.

Línea de lanzamiento: `[campaña] commit a693548fd326 src 43e4bd43750b: 0 guardadas, 1344 pendientes, 4 procesos`.

## Filas observadas en la verificación (sin analizar)

A las 13:15Z había 3 filas guardadas en `work/43e4bd43750b…/rows/`:
`two_alviks_high_load__nominal__0__S3_event` (FEASIBLE, makespan 1257, 74,3 s),
`…delay_low__0__S3_event` (FEASIBLE, 1444, 102,4 s), `…delay_low__1__S3_event` (FEASIBLE, 1442, 102,1 s).

## Coste declarado (AGENTS.md §13.3, de `experiments/p17_policies.yaml`)

- 1344 ejecuciones = 8 instancias × 21 realizaciones × 8 configuraciones.
- Tope de pared 1800 s por ejecución; 4 procesos simultáneos; 2048 MB por proceso (8192 MB simultáneos).
- Estimado 57200 s ≈ 15,9 h → fin estimado 2026-12-29T05:01Z.
- Peor caso 609600 s ≈ 7,1 días → 2027-01-04T14:27Z.

## Detener y reanudar

Detener: `P=$(cat /home/iselenovo/fms_agent_runs/tasks/P17-T06b/campaign.pid); C=$(pgrep -P "$P"); kill -KILL "$P"; for c in $C; do kill -KILL -- "-$c"; done`. Conservar `work/`. Relanzar el mismo comando reanuda (no repite filas guardadas).

## Amenazas a la validez

a. El protocolo registra `base_commit` c530d0a y el piloto se midió allí; la campaña se mide en `a693548`, que añade P17-NF1 (el comprobador compara el yaw módulo 2π; solo cambia el juicio de `verify_execution`, no la simulación) y documentación. El manifiesto registra commit y `src_tree`; P17-T06c debe declararlo.
b. La máquina tiene 4 CPU y la campaña usa 4 procesos: la CPU queda saturada. Verificación, documentación y la suite del controlador corren en paralelo y cargan CPU; el tope de 1800 s es de pared, así que la carga puede convertir en TIMEOUT ejecuciones cercanas al tope (en el piloto, `S1_blocking_*` y S3 `delay_high` en carga alta). Ventana de inicio: 2026-12-28 desde las 13:07Z (carga 4,05 a las 13:15Z).
c. Hallazgos conocidos del piloto que se publicarán tal cual: S1 en DEADLOCK incluso en nominal (P17-T06a-NF2), TIMEOUT de pared (NF3), solve nominal sin tope de pared (NF4).
d. La campaña no publica nada hasta P17-T06c.

## Oráculo

ORACLE PASS (campaign launched: pid 772933, commit a693548fd3269ef253290b774d6233efba386a33)

## Cierre de la campaña

Hora de fin (mtime del manifiesto): 2026-12-29T01:35:29Z. Inicio: 2026-12-28T13:07:55Z. Duración total: 44854 s (12 h 27 min 34 s), frente al estimado de 57200 s (sin valorarla).

Salida literal del oráculo de cierre:

ORACLE PASS (campaign finished: 1344 rows, manifest sha256 ff719d2d92c883bde791bea68eb22cf4096c54cd2454df67bfeedd26e0754467)
status counts: DEADLOCK=363, ERROR=91, FEASIBLE=580, NO_NOMINAL_PLAN=84, TIMEOUT=49, UNKNOWN=177

Recuento de estados tal cual (sin analizar): DEADLOCK 363, ERROR 91, FEASIBLE 580, NO_NOMINAL_PLAN 84, TIMEOUT 49, UNKNOWN 177. Planes nominales no utilizables ya anotados: tiny/p1_alternatives → NO_NOMINAL_PLAN.

Ventanas de carga ajena durante la campaña (amenaza a la validez (b)), según los mtime de `impl_c1.md`, `verify_c1.md`, `check_full.log`, `contract_defect.md` de P17-T06b y `contract.json` de P17-T06b2:
- Verificación de P17-T06b: ≈13:19–13:24Z del 28-dic.
- Suite completa del controlador: ≈13:24–14:24Z (cortada a los 3600 s; `check_full.log`).
- Sesión del Implementador del ciclo 2 y del Decisor: ≈14:24–14:28Z (`contract_defect.md` 14:25Z, `contract.json` de P17-T06b2 14:27Z; el contrato preveía hasta ≈14:45Z).

Las filas guardadas en esas ventanas (mtime de `work/43e4bd43750b61dd138909e92c89bf1ae5fd44bb/rows/*.json`) pueden tener TIMEOUT de pared inducidos por la carga. P17-T06c debe declararlo; aquí no se repite ni se corrige ninguna fila.

El cierre se hizo en P17-T06b2 porque P17-T06b no pudo cerrarse con la campaña viva (suite completa del controlador agotada por la CPU saturada).
