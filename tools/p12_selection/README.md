# tools/p12_selection

Driver de la medición de selección de P12-T01 (`run_selection.py`). Solo stdlib + pyyaml.

```bash
# desde la raíz de un árbol SIN state/, con el driver commiteado
~/fms_venv/bin/python tools/p12_selection/run_selection.py --python ~/fms_venv/bin/python --out DIR
# una sola ejecución (repetible): INSTANCIA:PERFIL:SEMILLA
... --out DIR --only cell:spatial-decomposed:0   # spatial-decomposed es LEGACY (línea base histórica)
```

Escribe `DIR/manifest.json` (esquema `p12-selection-v1`). Se niega a correr si existe `./state/` o si
`src`, `instances` o `tools/p12_selection` tienen cambios sin commitear. Las salidas de `fms` van a un
directorio temporal fuera del repo; las variantes de instancia (semilla) también.
Diseño: 2 instancias × 4 perfiles × 5 semillas (+ semilla 0 repetida) = 48 ejecuciones,
presupuesto de pared común (60 s de routing, 8 iteraciones, 10 s de cota en los concurrentes).
