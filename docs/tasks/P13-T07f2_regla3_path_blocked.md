# P13-T07f2 — S2: disparo PATH_BLOCKED y regla 3 geométrica

**Tipo:** FEATURE · **Riesgo:** HIGH · **Depende de:** P13-T07f1

## Qué se entrega

`fms.simulation.repair.affected_set(plan, trigger, *, started=(), instance=None)` completa la definición
operativa de acción afectada de D-04 §S2: el disparo `PATH_BLOCKED` (regla 1) y la regla 3 geométrica, con
la semántica exacta de la sección **Enmienda P13-T07f2** de
`docs/decisions/D-04-estrategias-replanificacion.md`:

- `PATH_BLOCKED {center, radius, start, end}`: semillas = movimientos (`MOVE`/`EMPTY_MOVE`) no iniciados con
  `start < end` (estricto) y algún segmento propio a distancia `<= radius + 1e-9` del centro (criterio de
  `perturbations.blocking`); `bound = end`; luego la regla 2.
- Regla 3 (solo con `instance`, una pasada tras la regla 2): los segmentos de las afectadas con
  `estimated_start > start` se desplazan; un movimiento no iniciado y no afectado de **otro** vehículo cuyo
  segmento se acerca a uno desplazado a `<= r_a + r_b + tol` en el intervalo cerrado común (criterio
  `VEHICLE_COLLISION` del validador espacial) se añade con `estimated_start = start`. No es semilla, no
  propaga y no se desplaza: la reparación la decide P13-T07f3.
- Sin `instance`, el resultado es idéntico al de P13-T07f1 salvo que `PATH_BLOCKED` ya se calcula.

No cambia ninguna otra ruta: `run_strategy('S2')` sigue dando `NotImplementedError` hasta P13-T07f3.

## Evidencia

Oráculo del Decisor `~/fms_agent_runs/tasks/P13-T07f2/check_geometric.py` sobre la rama:

```text
selftest: rule 3 fires in 21 triggers {'two': 19, 'synthetic': 2}; mutations detected: ['no_rule3', 'pb_le', 'pb_no_radius', 'r3_same_vehicle', 'r3_unshifted']
1051 triggers compared
ORACLE PASS
```

La comprobación `NotImplementedError` de `PATH_BLOCKED` del oráculo de P13-T07f1 queda sustituida por esta
tarea (la compatibilidad de las reglas 1-2 sin `instance` la comprueba este oráculo, apartado (a)).

Tests: `tests/unit/test_repair_geometric.py` (nuevo: siembra por radio, fin estricto, solo movimientos,
propagación por la regla 2, ejemplos sintéticos con y sin `instance`, contacto en un instante, mismo
vehículo excluido, `started` excluido, pureza y determinismo, y un caso sobre el plan spatial-portfolio de
`instances/tiny/parallel_two_jobs.json` con la instancia cargada y comprobación independiente por muestreo)
y `tests/unit/test_repair_affected.py` (la expectativa `NotImplementedError` de `PATH_BLOCKED` pasa a un
caso que se calcula).

Invariantes: INV-009/INV-010 (las acciones de `started` nunca son semilla ni afectadas); INV-006 (la
regla 3 es la base para que la reparación de P13-T07f3 no introduzca colisiones; esta tarea no ejecuta ni
valida nada).
