# P15-T04 — Decisión «D-04» de P15 (ADR D-07): dónde invertir

## Resumen

- ADR: `docs/decisions/D-07-p15-donde-invertir.md`. Es la decisión «D-04» del plan P15; se numera D-07
  porque D-04 ya es `docs/decisions/D-04-estrategias-replanificacion.md` (P13-T07b).
- Fuente: `results/p15_baseline/runs.jsonl` (72 ejecuciones, 24 casos, sha256
  `ed8761db94531839ba3280a5993a3633e03ad81aac86054209e8765ea6c33e21`), `main` en `3ecedf6`.
- Clasificación con la regla congelada del contrato (umbrales 0,10 / 0,50 / 0,05 / 0,20; prioridad
  A > C > B): dominante C en 13 casos, A en 2 (`expanded_d05` y `two_alviks_high_load` a 30 s, etapa
  dominante `validation`), B en 3, NONE en 3 (`p2_competing`), NO_DATA en 3 (`p1_alternatives`, ERROR).
- Decisión: se ejecutan **P15-T05, P15-T06, P15-T07 y P15-T08**; orden **P15-T07 → P15-T05 → P15-T08 →
  P15-T06**. Ninguna tarea queda sin justificar. La decisión no cambia con los umbrales ×0,5 ni ×2.
- Ninguna cifra es un óptimo; las brechas son contra la relajación
  `cp_sat_free_assignment_timing_relaxation` y no están demostradas.

## Oráculo

Comando (desde la raíz del árbol):

```
/home/iselenovo/fms_venv/bin/python -I /home/iselenovo/fms_agent_runs/tasks/P15-T04/check_t04.py
```

Salida literal (la comprobación del ADR; el oráculo completo comprueba además este informe):

```
ORACLE PASS (24 cases, justified ['P15-T05', 'P15-T06', 'P15-T07', 'P15-T08'], order ['P15-T07', 'P15-T05', 'P15-T08', 'P15-T06'])
```

## SHA-256 del ADR final

```
2da18a8e7b2e2ad64c8e9ebc190344bd45f0ad0d3d69578bb0f389eea82bdc7c  docs/decisions/D-07-p15-donde-invertir.md
```
