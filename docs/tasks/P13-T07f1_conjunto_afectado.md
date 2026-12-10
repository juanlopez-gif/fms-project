# P13-T07f1 — S2: conjunto afectado (reglas 1 y 2)

**Tipo:** FEATURE · **Riesgo:** HIGH · **Depende de:** P13-T07e

## Qué se entrega

`src/fms/simulation/repair.py` con la función pura `affected_set(plan, trigger, *, started=())`, que
implementa la definición operativa de acción afectada de D-04 §S2 (reglas 1 y 2) con la semántica exacta
fijada en la sección **Enmienda P13-T07f1** de `docs/decisions/D-04-estrategias-replanificacion.md`:
semillas por disparo (`MACHINE_UNAVAILABLE`, `AMR_UNAVAILABLE`, `DEVIATION`, `JOB_CANCELLED`, `NEW_JOB`),
cierre transitivo en una pasada por el orden global `(start, end, id)` sobre las secuencias de cada recurso
y de cada pieza, con desigualdades estrictas, y `estimated_start` de cada acción afectada. Las acciones de
`started` nunca son semilla, afectadas ni propagan (base de INV-009/INV-010 para S2). `PATH_BLOCKED` da
`NotImplementedError` (regla 3, P13-T07f2); un tipo desconocido o una `DEVIATION` de una acción inexistente
o no iniciada, `ValueError`.

No cambia ninguna ruta existente: `run_strategy('S2')` sigue dando `NotImplementedError` hasta P13-T07f3.

## Evidencia

Oráculo del Decisor (`~/fms_agent_runs/tasks/P13-T07f1/check_affected.py`, sin copiar ni modificar),
sobre los planes `spatial-portfolio` de `instances/tiny/parallel_two_jobs.json` y
`instances/perturbations/portable_cell.json` y el plan sintético:

```text
325 triggers compared
ORACLE PASS
```

Test unitario `tests/unit/test_repair_affected.py`: 13 passed (ejemplos sintéticos del contrato, igualdad
estricta, cadena de pieza sin recurso común, máximo de varias predecesoras, `started` excluye, errores,
pureza e independencia del orden de `started`, ventana de máquina y `DEVIATION` sobre el plan real).

## Pendiente

- Regla 3 geométrica y `PATH_BLOCKED`: P13-T07f2.
- Ejecución de S2 con reparación local, `REPAIR_NOT_FOUND`, `run_strategy('S2')` y la decisión sobre el
  ciclo de docks (P13-T07d2-NF1): P13-T07f3.
