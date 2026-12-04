# P11-T15 — Esquema de vehículos (P-12)

Tipo BUGFIX, riesgo CRITICAL (regla del proyecto: esquema/validadores). Rama `task/P11-T15-esquema-vehiculos`.

## Defecto

`Instance.references` (src/fms/domain/schemas.py) solo comprobaba `compatible_load_classes` duplicadas
dentro de `if self.fleet_transport is not None:`. Una instancia sin flota (p. ej. `instances/demo/cell.yaml`,
`fleet_transport: null`) con un vehículo de clases repetidas se aceptaba (`validate-instance` rc=0).
Las comprobaciones de `terminal_parking_id` e `initial_location_ref` desconocidos ya estaban fuera de la
rama de flota desde el merge G1 (P11-T12b).

## Caja negra (`bash bb_check.sh <raíz>`)

En `main` (e0be326, evidencia del Decisor): `BB mut nope rc=2`, `BB mut badref rc=2`, **`BB mut dup rc=0`**,
`BB_RESULT FAIL` (exit 1).

En la rama:

```
BB demo cell rc=0
BB demo expanded rc=0
BB demo alvik_bottleneck rc=0
BB control rc=0
BB mut nope rc=2
BB mut badref rc=2
BB mut dup rc=2
BB corpus same
BB keep amb rc=0
BB keep cap rc=0
BB_RESULT PASS
```

## Cambio

- Movida fuera de la rama de flota (se aplica a todos los vehículos siempre): clases de carga duplicadas.
  Mensaje: `<vehicle_id>: duplicate load class`.
- Quedan **solo bajo `fleet_transport`** (semántica de flota), porque sacarlas rompe tests o instancias
  existentes que modelan esos casos sin flota:
  - `initial_location_ref required at dock/parking`: invalidaría `instances/tiny/p2_*.yaml`.
  - `ambiguous coincident initial resources`: `tests/integration/test_experiments.py::test_parking_fixed_versus_optimized_changes_real_initial_movement`
    y `::test_traffic_feedback_rejects_blocked_distance_design`.
  - `INITIAL_CAPACITY`: `tests/unit/test_ordered_mission_bounds.py::test_exact_disk_sweep_detects_collision_between_integer_ticks`.

## Pruebas

- Nuevo `tests/unit/test_vehicle_schema_p12.py` (6 funciones; 9 casos con parametrización). En `main`
  falla (3 fallos: dos de duplicado sin flota aceptado, uno porque el mensaje con flota no nombra el vehículo).
- Suite completa en la rama: `1300 passed`.

## Estado de P-12

Corregido y verificado en la rama (PASS ciclo 1, commit a3edef8). Residual: las tres comprobaciones con semántica de flota
siguen condicionadas a `fleet_transport` por diseño; el Documentador decide su registro en `docs/BACKLOG.md`.
