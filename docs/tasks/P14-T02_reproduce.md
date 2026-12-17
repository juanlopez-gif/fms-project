# P14-T02 — `fms experiment reproduce`

## Uso
`fms [--root ROOT] experiment reproduce DIR --out OUT`

DIR es el directorio de resultados de `fms experiment run`. Solo se leen `DIR/manifest.json` y
`DIR/raw_runs.csv` (no hacen falta `runs/`, `instances/` ni `logs/`). No se resuelve ni se verifica nada y
DIR no se modifica. OUT recibe `summary.csv`, `tables/summary.md`, `figures/makespan_median.png` y
`reproduce.json`, generados con las mismas funciones que el runner (`summarize`, `_write_csv`,
`_write_table`, `_write_figure` de `battery_runner.py`).

## reproduce.json
- `schema`: `p14-reproduce-v1`
- `source_manifest_sha256`, `raw_runs_sha256`: hashes de los ficheros de entrada.
- `artifacts`: `{ruta: {expected, actual, match}}` para las entradas de `manifest.artifacts` que son
  `summary.csv` o empiezan por `tables/` o `figures/` (`actual` es `null` si no se generó).
- `all_match`: todas las entradas coinciden.

## Códigos de salida
- 0: todo coincide byte a byte.
- 1: algún hash difiere (reproduce.json y los artefactos se escriben igualmente).
- 2: falta manifest.json o raw_runs.csv, esquema distinto de `p14-experiment-v1`, hash de raw_runs.csv
  distinto del manifest, u OUT existe y no está vacío (mensaje en stderr, nada se escribe en OUT).

## Evidencia
Oráculo: `ORACLE PASS (base_run and fresh_run reproduced byte-identical from manifest + raw_runs only; rejections ok)`

Suite completa (`run_suite.sh -p no:cacheprovider`): `1944 passed in 1486.67s (0:24:46)`

Invariantes: INV-012 (cada artefacto regenerado se liga al manifest y a raw_runs.csv), INV-011 (estados
copiados sin reinterpretar). `fms experiment run` no cambia.
