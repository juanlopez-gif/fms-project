# P13-T07c — Ordinal de `job_sequence` en el validador independiente

Resuelve **P13-T07a-NF1** (MEDIUM): ningún test distinguía un validador que calcula el ordinal de la
clave `job_sequence` de uno que usa siempre ordinal 0, porque el escenario de
`tests/unit/test_paired_realizations.py` (mission_interleaving) solo tiene trabajos de una operación.

## Test añadido

`tests/unit/test_paired_realizations.py::test_job_sequence_ordinal_multi_operation` (solo líneas añadidas;
`src/` intacto).

- Escenario: `instances/benchmarks/route_templates.json` copiado a `tmp_path` con `horizon=700`
  (J0 con una operación, J1 con dos operaciones en M0).
- Configuración: `seed=17`, `process` y `handling` uniformes 1..9, `realization_key='job_sequence'`.
- Ejecución: `fms.simulation.controller.run`; se exige `FEASIBLE`, `executable` y que
  `fms.validation.perturbations.verify_execution` acepte el bundle.
- Para cada PROCESS o servicio completado, el evento del sorteo se calcula en el test (helper
  `keyed_events`, orden de los START de la traza) y el retraso realizado (duración − nominal) debe ser
  igual a `formula()` (sha256 de `'<seed>:<categoría>:<evento>'`). Se exige al menos una acción con
  ordinal ≥ 1 y al menos una cuyo sorteo con su ordinal difiera del sorteo con ordinal 0 (caso
  discriminante comprobado por el propio test, no por casualidad).

## Acciones con ordinal ≥ 1 y sus sorteos

| acción | evento | retraso realizado | sorteo ordinal k | sorteo ordinal 0 |
|---|---|---|---|---|
| policy/33 | job/J1/D/1 | 3 | 3 | 7 |
| policy/34 | job/J1/L/1 | 1 | 1 | 7 |
| policy/35 | job/J1/PROCESS/1 | 9 | 9 | 1 |
| policy/36 | job/J1/U/1 | 3 | 3 | 8 |
| policy/37 | job/J1/C/1 | 8 | 8 | 7 |

Las cinco son discriminantes (sorteo con k ≠ sorteo con 0).

## Oráculo de mutaciones del Decisor

`~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T07c/check_ordinal_mutations.py "$PWD"` (sin copiarlo
ni modificarlo):

- M2: `history.py` `realization_event(action, k))` → `realization_event(action, 0))` (History._delay).
- M4: `validation/perturbations.py` `realization_event(a,counts[owner])` → `realization_event(a,0)`
  (realization_events).

Salida literal:

```
unmutated: pytest exit 0 (expected 0)
M2: pytest exit 1 (expected 1 = test fails, mutant killed)
M4: pytest exit 1 (expected 1 = test fails, mutant killed)
ORACLE PASS
```
