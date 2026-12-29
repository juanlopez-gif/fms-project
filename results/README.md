# Resultados

Resultados experimentales versionados del proyecto; el total debe ser < 50 MB y los datos grandes van a `~/fms_archive`.
Todavía no se usa: se llenará en P12–P14 y, para las tablas legadas, en `results/legacy/` según el inventario.

- `p15_reference/`: campaña de `spatial-reference` (P15-T09b) copiada sin cambios, sus resúmenes y la comparación caso a caso con `p15_baseline/` (P15-T09c). Regeneración: `tools/p15_reference/README.md`.
- `p15_cores/`: reparto de núcleos a W = 30 s (P15-T11): tres brazos (`p1w4`, `p2w2`, `p4w1`) con su repetición de la semilla 0, `summary.json`/`summary.md` y la decisión de `docs/decisions/D-08-reparto-nucleos.md`. Regeneración: `tools/p15_cores/README.md`.
- `p15_final/`: campaña del motor final (`--profile auto --decision both`, P15-T12b) copiada sin cambios, sus resúmenes y el análisis emparejado frente a `p15_baseline/` con H15-1 y H15-2 (P15-T12c). Regeneración: `tools/p15_final/README.md`.
- `p17_policies/`: manifiesto de la campaña emparejada de políticas de operación (P17-T06b, 1344 filas) copiado sin cambios y su análisis (P17-T06c): `counts.csv`, `pairs.csv`, `effects.json`, `analysis.md` con los veredictos de H17-1..3. Regeneración: `tools/p17_policies/README.md`.
