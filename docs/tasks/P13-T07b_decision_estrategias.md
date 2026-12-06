# P13-T07b — Decisión de diseño de las estrategias S0–S3 (D-04)

Tipo DOCUMENTATION, riesgo HIGH. Invariantes afectados: INV-009 e INV-010 (solo su forma de cumplirlos;
el texto no cambia). Documento: `docs/decisions/D-04-estrategias-replanificacion.md`.

## Qué se decidió

- **S0** = sin replanificación con desplazamiento en el tiempo: conserva asignaciones, secuencias por
  recurso y rutas del plan nominal; una acción arranca cuando sus predecesoras de recurso y de pieza han
  terminado y pasa el interbloqueo espacial. Modo explícito `on_deviation='shift'` de `run_plan`; la parada
  actual sigue por defecto. Espera sin salida: `DEADLOCK` (certificado P13-T06) o `UNKNOWN`.
- **S1** = `controller.run` sin cambios. Su presupuesto es de pared: el determinismo solo se afirma en
  ejecuciones sin `TIMEOUT`.
- **S2** = reparación local de las acciones afectadas, con definición operativa del conjunto afectado
  (cierre transitivo por recurso, pieza y conflicto geométrico); `REPAIR_NOT_FOUND` sigue como S0.
- **S3** = CP-SAT sobre el residuo con el prefijo físico fijado. **Estado residual: modelo interno** (la
  instancia original con completadas como constantes y en curso como intervalos fijos), sin cambiar el
  esquema. Presupuesto determinista de P12-T03, un worker.
- Evaluación P13-T08 con `job_sequence`, métricas (incluida la estabilidad por clave física), tratamiento de
  P13-T07a-NF1 (tarea P13-T07c) y NF3 (resuelto por S0 de desplazamiento) y coste declarado.
- Siete tareas P13-T07c…P13-T07i, todas con ≤ 6 ficheros previstos.

## Qué se comprobó en el código y cómo

Lectura de los ficheros citados (`sed`, `grep`), entre otros:

- `grep -n "initial_load\|initial_jobs\|UNSUPPORTED_FEATURE" src/fms/domain/schemas.py`: líneas 125–126 y
  140–141 rechazan estado inicial de AMR y buffers.
- `grep -rn "FMSState\|fms_state" src --include=*.py`: fuera de `fms_state.py` no hay usos.
- `src/fms/simulation/plan_execution.py::run`: `PLAN_DEVIATION` → `_hold` (SAFE_STOP); no retemporiza.
- `src/fms/validation/perturbations.py::verify_execution`: exige que cada acción del plan coincida con su
  intervalo físico ("plan rewrites physical interval"), por eso todo S publica el plan reconstruido.
- `grep -n "deadline" src/fms/experiments/local.py`: el presupuesto de `dispatch` es `time.monotonic`.
- `src/fms/routing/work_budget.py`: reloj de trabajo determinista; `src/fms/scheduling/fleet_model.py`
  usa `max_time_in_seconds` y omite colisiones.
- `src/fms/cli.py` líneas 263–278: `--plan` → `run_plan`; `--replan` → `controller.run`; ambos juntos se
  rechazan.
- `tests/integration/test_plan_execution.py::test_deviation_holds_without_retiming` fija la parada actual;
  por eso S0 es un modo opcional y no cambia ese test.

Las siete comprobaciones mecánicas del contrato se ejecutaron sobre la rama con salida 0.

## Riesgos abiertos

- Los constructores CP-SAT (`fleet_model`, etapas del portafolio) no aceptan hoy intervalos fijados; si el
  portafolio no lo admite sin reescritura, P13-T07g usará la alternativa mínima declarada en D-04
  (`fleet_model` con prefijo fijado más enrutado con reservas).
- Las esperas espaciales de S0/S2 entre AMR no las cubre el certificado de P13-T06: quedarán en `UNKNOWN`.
- S1 puede dar `TIMEOUT` según la carga de la máquina (presupuesto de pared); P13-T08 lo registra.
- P13-T05-NF2 (reanudación con NEW_JOB) y P13-T05-NF5 (`KeyError('PROCESS')` en `mission_wait`) siguen
  abiertos y pueden aparecer en S1 durante P13-T08.
- El coste de cómputo de la evaluación es una cota superior que P13-T08 debe congelar antes de medir.
