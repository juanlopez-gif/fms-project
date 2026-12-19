# p14_analysis

`effects.py` calcula tamaños de efecto con intervalos (H1–H3 de la campaña P14) desde los CSV de
`results/p14_campaign/`. Solo biblioteca estándar; determinista.

    python tools/p14_analysis/effects.py [OUT_DIR]

Por defecto escribe `results/p14_campaign/analysis/effects.json` y `effects.md`.

`regenerate.py` regenera con un solo comando los 4 tramos (`fms experiment reproduce`) y el análisis
(`effects.py`) en `OUT_DIR` y los compara byte a byte con lo publicado (no solo con el manifiesto):

    python tools/p14_analysis/regenerate.py OUT_DIR [--campaign DIR]

`OUT_DIR` debe no existir o estar vacío (si no, exit 2). `--campaign` por defecto es
`results/p14_campaign`, que nunca se modifica. La última línea de stdout es un JSON con `all_match`,
`tramos` y `analysis` (con `mismatches`). Exit 0 si todo coincide, 1 si algo no.
