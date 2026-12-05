# P13-T02b — Ejecución de un plan espacial por el controlador simulado

Tipo FEATURE, riesgo HIGH. Rediseño de P13-T02 con el oráculo corregido (los EMPTY_MOVE físicos llevan el id
de su fila de `vehicle_timeline`, sin prefijo).

## Qué cambia

- `fms simulate --instance I --plan P --perturbations C --out O` (sin `--replan`) ejecuta el plan `P` con el
  controlador simulado bajo el escenario `C`. Sin flags nuevos.
- Se rechazan con salida 2 (ValueError antes de escribir resultados): `--plan` con `--replan`, `--plan` con
  `--checkpoint`, planes cuyo `model_profile` no es `FLEET_SPATIAL`, escenarios con `fail_action_type` y planes
  que el validador existente (`spacetime_replay.verify_bundle`) no da por ejecutables (p. ej. una acción con
  `end+1`).
- El modo residual (`--replan` sin `--plan`) y el replay nominal (`--plan` sin `--perturbations`) no cambian.

Código: módulo nuevo `src/fms/simulation/plan_execution.py` y una rama en `src/fms/cli.py`.
`controller.py`, el motor, los validadores y los planificadores no se tocan.

## Semántica

1. **Acciones físicas**: `plan['actions']` y cada fila EMPTY_MOVE de `plan['vehicle_timeline']` con el mismo id
   que la fila y `resources=[{kind: vehicle, id: <vehicle_id>}]` (convención de `verify_execution` y
   `check_prefix_geometry`; no la de `simulation/replay.py`). Sus segmentos son los de `plan['trajectories']`
   con `action_id` = id de la acción (o `timeline/<id de fila>` para EMPTY_MOVE).
2. **Bucle por instantes**: el siguiente instante es el mínimo entre el próximo `start` planificado, los fines
   reales de las acciones activas y sus fines planificados. En cada instante el motor completa lo que termina y
   arranca en un solo lote todas las acciones cuyo `start` planificado es ese instante (simultaneidad real).
   La duración real es la planificada más el retraso sembrado (`Controller.prepare`).
3. **Adaptador y observaciones**: cada acción recibe una orden en `SimulatedHardware` (`submit` → `start` →
   `complete`); `duplicate_submit` y `lost_ack` se reconcilian sin un segundo arranque físico. Se captura una
   observación por instante (latencia sembrada de `SimulatedVision`), con poses calculadas a partir de los
   segmentos terminados y de los de todos los movimientos activos. Las observaciones no cambian decisiones.
4. **Desviación**: si en el `end` planificado de una acción esta sigue en curso, desde ese instante no arranca
   nada; las acciones empezadas terminan en su fin real (no apropiativo, pieza a bordo incluida). Se registra en
   `safe_stops` un registro `PLAN_DEVIATION: action <id> ...` con `timestamp`, `state`, `poses`,
   `nonpreemptive=true`, `drained_at` y `retained_state`. El estado retenido se autentica con `verify_hold`
   (`replay_report.json`), la traza termina en `SAFE_STOP` y la CLI sale 4. Un rechazo inesperado del motor
   (`Violation`) se trata igual con el motivo `PLAN_EXECUTION_REJECTED`.
5. **Checkpoint final** (`checkpoint.json`): solo se toma al final (plan completado en el horizonte, o tras el
   drenado), sin acciones activas; `paths` = segmentos del plan de las acciones terminadas (un servicio con
   retraso prolonga su último segmento estacionario hasta su fin real), `timelines` = una fila por acción de
   vehículo terminada con el formato de `Controller.finish_active`, `positions/yaws` = fin del último segmento
   terminado. `stopped` sigue siendo `false` (coherente con `check_fault_lifecycle`).
6. **Plan completado**: `Controller.bundle` publica `perturbation_bundle.json` con el plan de entrada intacto
   (mismo `plan_digest`) y `verify_execution` lo da por ejecutable; el checkpoint final incluye `terminal_plan`.

## Decisiones

- El motor del controlador usa el `code_snapshot` del plan, porque `verify_execution` exige que la traza y el
  plan tengan la misma identidad de código; `trace.plan_hash` se fija al `plan_digest` del plan desde el inicio.
- No se toman checkpoints intermedios (son opcionales): con varias acciones de movimiento simultáneas
  `check_prefix_geometry` no puede asignar los `pending_segments`, y el final basta para autenticar.
- No se genera la comparación nominal (`out/nominal`) del modo residual: la referencia nominal es el propio plan.

## Limitaciones

- Sin replanificación ni reprogramación: cualquier desviación termina en SAFE_STOP (las estrategias llegan con
  P13-T07; las observaciones influirán en decisiones con P13-T03).
- Los fallos de adaptador sobre un plan (`fail_action_type`) se rechazan (P13-T04/T07).
- Solo retrasos de duración (proceso y manipulación); los movimientos no tienen retraso en `PerturbationConfig`.
- Durante el drenado de una desviación, un vehículo con un servicio retrasado permanece en su dock más de lo
  planificado; la seguridad geométrica de ese tramo la comprueba `verify_checkpoint`/`verify_hold`, no se
  garantiza por construcción.

## Comandos de aceptación (rama `task/P13-T02b-plan-execution`)

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T02b/check_plan_execution.py "$PWD"
PASS solve spatial-portfolio cell (rc=0)
PASS plan FLEET_SPATIAL
PASS el plan tiene filas EMPTY_MOVE con ids propios
PASS el plan tiene acciones simultáneas (la ejecución no puede ser serial)
PASS [a1] / [a2] simulate --plan --perturbations (nominal) sale 0
PASS [A] verify_execution independiente: executable ([]) ... (todas las comprobaciones [A])
PASS [A] verify_checkpoint independiente válido
PASS [b1] / [b2] simulate --plan con retrasos de proceso sale 4
PASS [B] safe_stops.jsonl registra PLAN_DEVIATION con el id de la acción desviada
PASS [B] verify_hold independiente válido; replay_report.json válido
PASS [B] ninguna acción reprogramada; la traza no se declara COMPLETED; ficheros idénticos
PASS [C] rechazos con 2 (--replan, no FLEET_SPATIAL, plan alterado, --checkpoint, fail_action_type)
ORACLE PASS

$ env PYTHONPATH="$PWD/src" ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_plan_execution.py
4 passed

$ ~/fms_prompts/fms/tools/run_suite.sh
1453 passed in 604.34s (0:10:04)
```

Con el plan canónico de `instances/demo/cell.yaml` (102 acciones, 10 EMPTY_MOVE) y el escenario de retrasos
`seed=17, process∈[1,3]`, la desviación ocurre en t=22 y el drenado termina en t=27.
