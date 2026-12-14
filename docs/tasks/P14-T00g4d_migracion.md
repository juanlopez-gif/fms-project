# P14-T00g4d — Migración de `test_required_demo_pipeline` a las demos conformes con D-05

Tarea REFACTOR, riesgo CRITICAL. Lote P14-T00g4 (inventario de P14-T00h), fichero
`tests/integration/test_decomposed_pipeline.py`. Base: `main` 26d5457.

## Qué se cambió y por qué

`test_required_demo_pipeline` es la prueba de aceptación del método D-02 sobre las demos. Se
parametrizaba sobre `instances/demo/cell.yaml` y `expanded.yaml` (anteriores a la regla D-05) y
comparaba el makespan con los umbrales de D-02 (`docs/decisions/D-02-metodo-produccion.json`, 165/285),
que se midieron sobre esas demos. Con el parche de sonda de P14-T00h (modo bloqueante de D-05), sus
2 nodeids fallaban.

Se aplicó exactamente `reference_migration.diff` (3 sustituciones, +5/−3 líneas):

1. `D02_PATH = ROOT / 'docs/decisions/D-02-metodo-produccion.json'` pasa a un comentario de 2 líneas
   y `D05_MANIFEST = ROOT / 'results/p14_d05_baseline/manifest.json'`.
2. `@pytest.mark.parametrize('name',['cell','expanded'])` pasa a `['cell_d05','expanded_d05']`.
3. `threshold=json.loads(D05_MANIFEST.read_text())['guardrails'][name]['makespan_max']`.

**Ningún assert cambia** (método, executable, COMPLETED, cota > 0, gap, solapes > 0, verify y
plan_hash igual en las 2 ejecuciones siguen byte a byte), ni el docstring, ni
`test_baseline_decomposed_pipeline`, `test_exhausted_*` ni `test_differential_*` (siguen sobre
cell/expanded: no están en el inventario). No se escribe ningún umbral literal. El parche de sonda no
se commitea.

## Justificación del umbral nuevo

Los umbrales son los guardrails medidos en P14-T00d (`results/p14_d05_baseline/manifest.json`) con la
regla congelada antes de medir: `guardrail = ceil(1.10 * máx)` de 6 ejecuciones sobre la instancia del
árbol (sha256 comprobado). Máx 154 → 170 (cell_d05) y máx 281 → 310 (expanded_d05). Los umbrales de D-02
(165/285) son de las demos anteriores a la regla y no se comparan con estos: son instancias distintas.

Salida de `check_guardrails.py --root .`:

```
cell_d05 max 154 guardrail 170
expanded_d05 max 281 guardrail 310
GUARDRAIL ORACLE PASS (cell_d05 and expanded_d05: guardrail = ceil(1.10*max) of the measured instance)
```

## Ejecuciones del test (pytest -s, árbol de la rama, run_suite.sh)

```
cell_d05 1 makespan 150 lb 42 overlaps 5 plan_hash 19600b16508307e19a2cee703ac618ff3b2eced6abcfc2fd68ef4977968a4133
cell_d05 2 makespan 150 lb 42 overlaps 5 plan_hash 19600b16508307e19a2cee703ac618ff3b2eced6abcfc2fd68ef4977968a4133
expanded_d05 1 makespan 281 lb 50 overlaps 20 plan_hash 8985c8b07cd574a5d132a8d7ab48b448b74aec4e9d2e10891ee8ec8b58970411
expanded_d05 2 makespan 281 lb 50 overlaps 20 plan_hash 8985c8b07cd574a5d132a8d7ab48b448b74aec4e9d2e10891ee8ec8b58970411
```

Makespans 150 ≤ 170 y 281 ≤ 310; plan_hash idéntico entre las 2 ejecuciones de cada instancia.

## Modo bloqueante de sonda (check_patched.sh)

Con el parche de sonda de P14-T00h en una copia temporal se recuperan los **2 nodeids**:
`tests/integration/test_decomposed_pipeline.py::test_required_demo_pipeline[cell_d05]` y
`tests/integration/test_decomposed_pipeline.py::test_required_demo_pipeline[expanded_d05]`.

```
..                                                                       [100%]
PATCHED BATCH PASS
```

`check_patched.sh` de P14-T00g4c sigue pasando (`PATCHED BATCH PASS`).

## Oráculo de diff (check_diff.py)

```
DIFF ORACLE PASS (3 prescribed substitutions in 1 files)
```

## Suite completa sin parche

`run_suite.sh -p no:cacheprovider` en un worktree limpio de la rama: `1856 passed in 1312.59s`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed
