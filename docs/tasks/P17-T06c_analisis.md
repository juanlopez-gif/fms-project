# P17-T06c — Recogida y análisis emparejado de la campaña de políticas de operación (H17-1..3)

Tarea SCIENTIFIC (HIGH). Sin cómputo nuevo: copia el manifiesto de la campaña P17-T06b y lo analiza con las
reglas congeladas de `experiments/p17_policies.yaml` (`analysis`).

## Comandos ejecutados

```sh
cp /home/iselenovo/fms_agent_runs/tasks/P17-T06b/manifest.json results/p17_policies/manifest.json
sha256sum results/p17_policies/manifest.json   # ff719d2d92c883bde791bea68eb22cf4096c54cd2454df67bfeedd26e0754467
python tools/p17_policies/analyze.py --manifest results/p17_policies/manifest.json --out results/p17_policies
~/fms_prompts/fms/tools/run_suite.sh tests/integration/test_p17_policies_analysis.py -q
/home/iselenovo/fms_venv/bin/python -I /home/iselenovo/fms_agent_runs/tasks/P17-T06c/check_t06c.py
```

## Resultados

Campaña: commit `a693548fd3269ef253290b774d6233efba386a33`, `src_tree` 43e4bd43…, 1344 filas. 832 pares
(336 + 336 + 160).

| Hipótesis | Unidades | Pares executable | Tasa de pares perdidos | Métrica primaria | Mediana | IC95 | Veredicto |
|---|---|---|---|---|---|---|---|
| H17-1 | 336 | 90 | 0,7321 | machine_blocked | 0 | [0, 0] | INCONCLUSIVE |
| H17-2 | 336 | 90 | 0,7321 | makespan | 0 | [0, 0] | INCONCLUSIVE |
| H17-3 | 160 | 91 | 0,4313 | makespan | 0 | [0, 0] | INCONCLUSIVE |

Estados (tal cual): FEASIBLE 580, DEADLOCK 363, UNKNOWN 177, ERROR 91, TIMEOUT 49, NO_NOMINAL_PLAN 84. En H17-1 y
H17-2 `mission_changes` no existe en S1 (n = 0, sin mediana). En H17-3 solo `decision_time` tiene IC alto 15; el
resto de métricas da [0, 0]. Tablas completas: `results/p17_policies/analysis.md`, `counts.csv`, `pairs.csv`,
`effects.json`.

## Amenazas a la validez

- El piloto se midió en c530d0a y la campaña en a693548 (P17-NF1).
- Los TIMEOUT de pared (49, todos en `two_alviks_high_load`) pueden deberse a ventanas de carga ajena
  (`docs/tasks/P17-T06b_lanzamiento.md`); no se repiten.
- Los ERROR, UNKNOWN y NO_NOMINAL_PLAN se publican tal cual (INV-011).
- Los pares de S1 se pierden en su mayoría por DEADLOCK/UNKNOWN; las conclusiones valen para la submuestra executable
  (las diferencias son 0 en esa submuestra: no hay evidencia de efecto, pero tampoco una prueba de ausencia).

## Hallazgos nuevos (para el Documentador)

- P17-T06c-NF1 (MEDIUM): `tiny/p1_alternatives` da ERROR en 84 filas con «TypeError: can only concatenate str (not
  "NoneType") to str» (más NO_NOMINAL_PLAN en 84: el `fms solve` nominal falla con `KeyError`, exit 2).
- P17-T06c-NF2 (LOW): `demo/expanded_d05` da ERROR en 7 filas con «IndexError:
  absl::container_internal::raw_hash_map<>::at».
- P17-T06c-NF3 (LOW): en los pares executable de S1 todas las diferencias son 0; conviene investigar si las
  políticas llegan a decidir distinto (en este manifiesto no se observa).

## Salida del oráculo

ORACLE PASS (832 pairs, H17-1: INCONCLUSIVE, H17-2: INCONCLUSIVE, H17-3: INCONCLUSIVE)
