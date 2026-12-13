# P14-T00d — Línea base D-02 de las demos cell_d05 / expanded_d05 y guardrails propios

- **Motivo:** D-05: separación entre brazos (`docs/decisions/D-05-separacion-brazos.md`, sección Líneas base).
- **Fecha:** 2026-12-13. **Commit medido:** `29f8e71` (`29f8e71d320c35b31e3e1597347f7c099ed1f104`), que contiene el driver; `src/`, `instances/` y `pyproject.toml` idénticos a `5c89e73`.
- **Entorno:** ~/fms_venv, Python 3.12.3, OR-Tools 9.15.6755; fms importado de `<árbol>/src`.
- **Alcance:** estas cifras son de instancias distintas de las demos anteriores a la regla; no se comparan con las de D-02/P12/P13 (que siguen congeladas y sin tocar).

## Diseño y comando

Método D-02 por defecto (perfil `spatial-portfolio`, estrategia `portfolio`). Por instancia: semillas 0-4 con repeat=0 y semilla 0 con repeat=1 (12 ejecuciones, secuenciales). Semilla 0 = YAML versionado; s>0 = copia temporal con `solver_config.random_seed = s` y `seeds.solver = s`.

```
~/fms_venv/bin/python tools/p14_d05_baseline/run_baseline.py --python ~/fms_venv/bin/python
# por ejecución: python -m fms.cli solve --instance <yaml> --out <dir>   (sin más opciones)
#                python -m fms.cli verify --instance <yaml> --plan <dir>/plan.json
```

Resultado: `results/p14_d05_baseline/manifest.json` (esquema `p14-d05-baseline-v1`).

## Resultados por instancia (repeat=0, n=5; máx sobre las 6 ejecuciones)

Cota inferior: `lower_bound_ticks` del certificado de makespan (`makespan_certificate.json`), débil. gap = (Cmax − LB)/Cmax, calculado con el mejor makespan (mín).

| Instancia | mín | mediana | máx | cota (semilla 0) | gap (mín) |
|---|---|---|---|---|---|
| cell_d05 | 150 | 150 | 154 | 42 | 0,720 |
| expanded_d05 | 281 | 281 | 281 | 50 | 0,822 |

Las 12 ejecuciones: FEASIBLE, executable, traza COMPLETED, `fms verify` con salida 0. Semilla 0 repetida: mismo makespan y mismo `plan_hash` en ambas instancias.

## Guardrails

Regla congelada antes de medir: `makespan_max = ceil(1.10 × máximo makespan de las 6 ejecuciones)`, en aritmética entera `(11·máx+9)//10`; no se ajusta tras medir.

| Instancia | máx medido | guardrail `makespan_max` |
|---|---|---|
| cell_d05 | 154 | 170 |
| expanded_d05 | 281 | 310 |

Justificación: un 10 % de holgura sobre el peor caso medido absorbe variación de semilla sin dejar pasar regresiones grandes. El test `tests/integration/test_default_profile_d05.py` lee los guardrails del manifiesto (ningún literal) y los hace cumplir en el camino por defecto.

## Resultado de H-T00d: POSITIVE

Todas las ejecuciones válidas y semilla 0 determinista. No hay hipótesis de mejora.

## Coste real

12 ejecuciones secuenciales: ≈22 s (cell_d05) y ≈70 s (expanded_d05) por ejecución; ≈9 min de pared en total.
Nota de proceso: una primera pasada se descartó entera porque se crearon ficheros en el árbol durante la medición (el `code_snapshot` del plan cambió y el `plan_hash` de la repetición difería). Se repitió la campaña completa con el árbol quieto; es la publicada.

## Limitaciones

- Los planes son FEASIBLE, no OPTIMAL; no se afirma optimalidad.
- La cota inferior es débil (gap alto), solo sirve de referencia con nombre.
- Los guardrails dependen de OR-Tools 9.15.6755 y Python 3.12.3.

SUITE COMPLETA: 1840 passed
