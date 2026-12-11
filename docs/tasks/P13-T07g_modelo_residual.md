# P13-T07g — Modelo residual CP-SAT con prefijo fijado (D-04 §S3)

**Tipo:** FEATURE · **Riesgo:** HIGH · **Depende de:** P13-T07e

## Qué se entrega

- `src/fms/scheduling/residual.py` (nuevo): `solve_residual(instance, plan, events, tick, *,
  max_deterministic_time=10.0, seed=0)`, función pura que devuelve `{'status', 'plan', 'scope', 'budget',
  'fixed', 'diagnostics', ...}`. Ningún fichero existente de `src/` cambia.
- `tests/integration/test_residual_model.py` (nuevo): corte de una ejecución S0 con retrasos de proceso en
  `parallel_two_jobs` (conserva completadas, en curso y trayectorias comprometidas; pasa los validadores),
  corte sin perturbación (makespan ≤ plan dado), determinismo y argumentos intactos, `ValueError` ante una
  acción desconocida y ante `JOB_CANCELLED`, `INFEASIBLE` cuando el residuo no cabe antes del horizonte
  (`plan None`) y `UNKNOWN` con presupuesto agotado (`plan None`).
- Semántica exacta: sección **Enmienda P13-T07g** de `docs/decisions/D-04-estrategias-replanificacion.md`.

## Formulación

Prefijo de `events` (`timestamp <= tick`): completadas = START y END → constantes `[START, END]`; en curso =
START sin END → intervalo fijo `[START, max(START + duración del plan dado, tick + 1)]`; sus segmentos son los
del plan dado desplazados `START − start planificado`. Lo no iniciado (acciones y filas EMPTY_MOVE) tiene una
variable entera de inicio `>= tick` con duración nominal. Restricciones CP-SAT: cadenas de pieza y de AMR,
no solapamiento de brazos, máquinas, docks y parkings (servicios y esperas), capacidad de buffers,
calendarios, liberación y disponibilidad, y separación geométrica exacta entre rutas trasladadas y esperas
de AMR distintos (diferencias de inicio prohibidas por distancia barrida, y disyunciones de contacto con las
esperas), frente a lo comprometido y entre sí. Objetivo: makespan y, a igualdad, suma de inicios. Pista: el
plan dado desplazado a la derecha. Presupuesto determinista: `max_deterministic_time`, 1 worker, semilla
fija; sin reloj de pared ni aleatoriedad. El plan resultante se ensambla con `routing.spatial_export.assemble`
y se valida con `validation.fleet.verify(spatial=True)` y `validation.spatial.verify`; si no pasa, `UNKNOWN`
con diagnóstico.

## Oráculo del Decisor

`~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T07g/check_residual.py <árbol>` (exit 0):

```text
selftest: PASS (12 cuts)
two_nominal_t9: OPTIMAL completed=7 running=2 makespan=38 (given 38)
two_nominal_t30: OPTIMAL completed=13 running=2 makespan=38 (given 38)
two_seed1_t16: OPTIMAL completed=7 running=2 makespan=45 (given 38)
two_seed1_t40: OPTIMAL completed=13 running=2 makespan=48 (given 38)
two_seed2_t14: OPTIMAL completed=7 running=2 makespan=43 (given 38)
two_seed2_t42: OPTIMAL completed=13 running=2 makespan=50 (given 38)
portable_nominal_t4: OPTIMAL completed=4 running=1 makespan=12 (given 12)
portable_nominal_t8: OPTIMAL completed=7 running=1 makespan=12 (given 12)
portable_seed1_t7: OPTIMAL completed=4 running=1 makespan=15 (given 12)
portable_seed1_t15: OPTIMAL completed=7 running=1 makespan=19 (given 12)
portable_seed2_t8: OPTIMAL completed=4 running=1 makespan=16 (given 12)
portable_seed2_t18: OPTIMAL completed=7 running=1 makespan=22 (given 12)
ORACLE PASS
```

`OPTIMAL` aquí es el estado de CP-SAT dentro del alcance del modelo residual (asignación y rutas fijas,
duraciones nominales del residuo); no es optimalidad del problema completo ni una cifra de resultado.

## Limitaciones

- Alternativa mínima de D-04 §S3: no reasigna máquina ni AMR, no cambia el orden de misiones ni reencamina;
  solo retemporiza lo no iniciado con rutas trasladadas rígidas.
- El plan devuelto se registra como incumbente heurístico del método del plan dado (cota trivial,
  `solver_invoked = False`, exigido por el esquema); el estado de CP-SAT va en la salida y en
  `metadata.residual.cp_sat_status`.
- Un movimiento comprometido con retraso de transporte se completa con una espera final en su última pose
  (no con la espera inicial de `realize_movement`); los cortes del oráculo no tienen retraso de transporte.
- Eventos `JOB_CANCELLED`/`NEW_JOB`, de otro tipo o de acciones ajenas al plan → `ValueError` (P13-T07h).
