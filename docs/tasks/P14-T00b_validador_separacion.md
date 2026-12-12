# P14-T00b — Validador de separación entre brazos (D-05, INV-013) en `fms validate-instance`

Tipo FEATURE, riesgo CRITICAL. Base: `main` 475a25c. Regla: `docs/decisions/D-05-separacion-brazos.md`.

## Qué se implementó

- `src/fms/validation/arm_separation.py`: función pura `check_arm_separation(instance) -> list[dict]`.
  Recorre `itertools.combinations(instance.arms, 2)` en el orden de `instance.arms`, sin excepción por
  nombre ni por `serves_source`/`serves_sink` (R_source/R_sink cuentan). Para cada pareja,
  `d = math.dist(a.position, b.position)` y `m = a.reach + b.reach + spatial_config.tolerance`; incumple si
  `d < m`, sin épsilon añadido (el límite exacto `d == a.reach + b.reach` incumple). Cada violación lleva
  `code='ARM_SEPARATION'`, `arm_a`, `arm_b`, `distance`, `minimum` y
  `message='ARM_SEPARATION: {a}-{b} distance {d!r} < minimum {m!r}'`. Solo importa la biblioteca estándar
  (sin importaciones relativas ni de generadores).
- `is_pre_rule(instance)`: compara `instance.content_hash()` con los `content_hash` del registro; nunca por
  ruta ni nombre de fichero. El registro se lee con `importlib.resources` desde el paquete `fms.validation`.
- `src/fms/validation/arm_separation_pre_rule.json`: generado midiendo (no a mano) las 40 instancias
  cargables de `instances/`: 15 cumplen y 25 incumplen; las 25 entran con `path`, `content_hash`,
  `measured_on: 2026-12-12` y `adr: D-05`.
- `pyproject.toml`: solo se añade `[tool.setuptools.package-data] fms = ["validation/*.json"]`, para que el
  registro llegue al paquete instalado no editable (`run_suite.sh`).
- `src/fms/cli.py`, rama `validate-instance`: tras `load_instance` (sus errores salen igual que antes) se
  ejecuta la comprobación. Si hay violaciones, escribe en stderr una línea JSON
  `{"error": "ARM_SEPARATION", "detail": mensajes unidos por "; ", "violations": [...], "pre_rule": bool}` y
  sale con 2. Si cumple, la salida añade `"arm_separation": "PASS"` y `scope` pasa a
  `"schema; arm_separation (D-05); physical feasibility not certified"`. Sin flags nuevos.
- `pre_rule` solo informa: una instancia anterior a la regla sigue rechazada con exit 2.

## Tests nuevos

- `tests/unit/test_arm_separation.py`: p0.yaml intacta cumple; mutaciones de p0.yaml (por debajo del
  mínimo, límite exacto `r1=[6,6]` frente a `r_source=[1,6]`, brazo de muelle `r_sink` que invade a `r1`,
  y 5,5 que cumple); comprobación de code, pareja, distance, minimum y message; cell.yaml da exactamente
  R0-R1 y R0-R_source; AST sin importaciones de `fms.scheduling`, `fms.routing`, `fms.layout`,
  `fms.simulation`; el registro coincide con la medición independiente y con los `content_hash`; una copia
  editada de cell.yaml con el mismo nombre no es `pre_rule`.
- `tests/integration/test_validate_instance_arm_separation.py`: CLI por subproceso
  (`sys.executable -m fms.cli`, paquete instalado): cell.yaml → exit 2, ARM_SEPARATION, pre_rule true;
  p0.yaml → exit 0, arm_separation PASS; mutación de p0.yaml en `tmp_path` → exit 2, pre_rule false.

## Salida literal del oráculo

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T00b/check_t00b.py "$PWD"
measured: 40 loadable, 15 compliant, 25 non-compliant
ORACLE PASS
```

Repetido en P14-T00c con su copia del oráculo (y autotests: `good` exit 0; `epsilon`, `skip_dock`,
`no_pre_rule`, `path_registry` exit 1):

```
$ ~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P14-T00c/check_t00c.py "$PWD"
measured: 40 loadable, 15 compliant, 25 non-compliant
ORACLE PASS
```

## Suite completa

`~/fms_prompts/fms/tools/run_suite.sh` desde la raíz del árbol (commit ecd958f, tarea P14-T00c), 1171,51 s:

SUITE COMPLETA (run_suite.sh): 1830 passed, 0 failed, exit 0

Tests nuevos solos (`run_suite.sh tests/unit/test_arm_separation.py
tests/integration/test_validate_instance_arm_separation.py`): 12 passed.

## Desviaciones y efectos registrados

- **Validador de planes aplazado a P14-T00j.** D-05 asigna a P14-T00b un informe no bloqueante de la regla
  en el validador independiente de planes. Por decisión del Decisor (non_goals del contrato) ese informe se
  integra en P14-T00j junto con el modo bloqueante, en una sola tarea CRITICAL sobre ese validador. Aquí no
  se tocan `history.py`, `spatial.py`, `spacetime.py`, `handling.py` ni `executable`. INV-013 sigue en
  estado target hasta P14-T00j.
- **Scripts históricos de `tools/`.** `tools/audit/p11_t12/demo_baseline.py`, `tools/p12_selection/run_selection.py`
  y `tools/p12_seed/run_seed_ablation.py` llaman a `validate-instance`; sobre `instances/demo/cell.yaml` y
  `instances/demo/expanded.yaml` (anteriores a la regla) ahora obtendrían exit 2 con ARM_SEPARATION. No se
  modifican (fuera de alcance): documentan mediciones ya cerradas.
- `load_instance`, el esquema, las instancias y sus `content_hash`/`plan_hash` no cambian.

## Continuación como P14-T00c

La tarea se continuó como P14-T00c (adopt_from P14-T00b, commit ecd958f) por defecto de contrato de P14-T00b
(presupuesto de dependencias `max_new_dependencies=0` y una precondición que exigía que no existiera
`arm_separation.py`), sin cambio de regla ni de criterios. Las 2 líneas añadidas a `pyproject.toml`
(`[tool.setuptools.package-data]` y `fms = ["validation/*.json"]`) son package-data, no dependencias.
En P14-T00c solo cambia este informe; el código adoptado no se modifica.
