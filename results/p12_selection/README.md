# results/p12_selection — medición de selección (P12-T01)

`manifest.json` (esquema `p12-selection-v1`): 48 ejecuciones trazables de los perfiles concurrentes
`spatial-parallel`, `spatial-missions`, `spatial-portfolio` y la línea base `spatial-decomposed` sobre
`cell` y `expanded`, semillas 0–4 (+ semilla 0 repetida). Presupuesto de pared común:
`--routing-seconds 60 --max-iterations 8` (+ `--bound-seconds 10` en los concurrentes), timeout 900 s.
Estados tal cual los devuelve `fms solve`; solo cuentan como `executable` los planes con `fms verify` válido.

## Resumen (repeat = 1, executable)

| instancia | perfil | n_executable | min | mediana | máx |
|---|---|---|---|---|---|
| cell | spatial-parallel | 5/5 | 148 | 148 | 148 |
| cell | spatial-missions | 5/5 | 150 | 150 | 150 |
| cell | spatial-portfolio | 5/5 | 144 | 144 | 144 |
| cell | spatial-decomposed | 5/5 | 483 | 483 | 483 |
| expanded | spatial-parallel | 5/5 | 277 | 277 | 279 |
| expanded | spatial-missions | 5/5 | 285 | 285 | 285 |
| expanded | spatial-portfolio | 5/5 | 267 | 270 | 275 |
| expanded | spatial-decomposed | 5/5 | 1163 | 1163 | 1163 |

## Reproducir

```bash
# árbol sin state/, con el driver commiteado
~/fms_venv/bin/python tools/p12_selection/run_selection.py --python ~/fms_venv/bin/python --out results/p12_selection
```

El presupuesto es de pared (no determinista); ver `docs/tasks/P12-T01_seleccion.md`.
