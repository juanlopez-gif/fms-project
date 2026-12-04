# D-02 — Método de producción (spatial-portfolio) y umbrales de no regresión congelados

- **Estado:** decidido y congelado (P12-T02). Fecha: 2026-12-04.
- **Alcance:** decisión documental. No cambia código, YAML ni `default_solver_profile` (eso es P12-T08) ni
  ejecuta mediciones nuevas.
- **Entradas:** `results/p12_selection/manifest.json` (sha256 `40f4f9601ea4f6d9cefdbd811248a6d23b1020d336c5ddf6b63e19f03545707f`),
  `docs/tasks/P12-T01_seleccion.md`, `AGENTS.md` §9 y el plan de P12.
- **Versión legible por máquina:** `D-02-metodo-produccion.json` (misma carpeta), generada por cálculo desde
  `manifest.json[“runs”]`, no copiada a mano.

## 1. Contexto

P12-T01 midió los perfiles concurrentes `spatial-parallel`, `spatial-missions` y `spatial-portfolio`, y la
línea base `spatial-decomposed`, sobre las instancias `cell` y `expanded`: 5 semillas (0–4) y 2 repeticiones
(48 ejecuciones). Las medianas y mín/máx usan la repetición 1; el máximo sobre todas las repeticiones se
registra aparte.

- **Presupuesto:** de pared (`wall_clock`, no determinista): `bound_seconds` 10, `max_iterations` 8,
  `routing_seconds` 60, `per_run_timeout_seconds` 900.
- **OR-Tools:** 9.15.6755. **Commit medido:** `2c8280f2b9acc6318739176ae072861ca9b88a9f`.
- Todas las ejecuciones son `FEASIBLE` y verificadas por el validador independiente; no hay ningún `OPTIMAL`.

## 2. Resultados (makespan en ticks, repetición 1, n = 5)

| Instancia | Perfil | mediana | mín | máx | máx (todas las rep.) |
|---|---|---|---|---|---|
| cell | spatial-portfolio | **144** | 144 | 144 | 144 |
| cell | spatial-parallel | 148 | 148 | 148 | 148 |
| cell | spatial-missions | 150 | 150 | 150 | 150 |
| cell | spatial-decomposed | 483 | 483 | 483 | 483 |
| expanded | spatial-portfolio | **270** | 267 | 275 | 275 |
| expanded | spatial-parallel | 277 | 277 | 279 | 279 |
| expanded | spatial-missions | 285 | 285 | 285 | 285 |
| expanded | spatial-decomposed | 1163 | 1163 | 1163 | 1163 |

## 3. Decisión

**PRODUCTION RESEARCH METHOD = `spatial-portfolio` con `portfolio_strategy=portfolio`.**

1. Mejor mediana y mejor máximo de los tres perfiles concurrentes en ambas instancias (cell 144 vs 148/150;
   expanded 270 vs 277/285; máximo 275 vs 279/285).
2. La variabilidad de `spatial-portfolio` en expanded (267–275 entre semillas; 267/270 entre repeticiones)
   procede del presupuesto de pared; se ataca en P12-T03 (presupuestos deterministas) y no justifica elegir
   un método peor.
3. `spatial-parallel` y `spatial-missions` pasan a ABLATION; `spatial-decomposed` sigue como BASELINE;
   `spatial-reference` como REFERENCE.

## 4. Umbrales congelados

| Instancia | makespan máximo | cota inferior (ticks) |
|---|---|---|
| cell | **≤ 165** | 51 |
| expanded | **≤ 285** | 74 |

**Justificación.** La medición no contradice los valores provisionales del plan: todas las ejecuciones de
`spatial-portfolio` quedan por debajo (máx. 144 y 275). Se mantienen 165 y 285 para no ajustar umbrales a los
datos; el margen frente al peor observado es de 21 ticks (cell) y 10 ticks (expanded), y absorbe el cambio a
presupuestos deterministas (P12-T03) sin convertir el umbral en objetivo.

**Regla.** Son guardrails de no regresión: superar el umbral es FAIL; mejorarlo es un efecto, no un criterio.
Los umbrales **no se modifican** después de D-02 (lo prohíbe el plan de P12); solo cambiarían con autorización
explícita del usuario.

## 5. Brecha (gap)

Una sola definición de cota: `cp_sat_free_assignment_timing_relaxation` (51 en cell, 74 en expanded), y
`gap = (Cmax − LB) / Cmax`. Con `spatial-portfolio`: cell (144−51)/144 ≈ 0,646; expanded con la mediana
(270−74)/270 ≈ 0,726 y con el peor caso (275−74)/275 ≈ 0,731. La cota es una relajación débil: la brecha no
indica distancia al óptimo y ningún resultado es `OPTIMAL`.

## 6. Clasificación de planificadores (AGENTS.md §9)

| Clase | Perfil |
|---|---|
| REFERENCE | `spatial-reference` |
| BASELINE | `spatial-decomposed` |
| PRODUCTION RESEARCH METHOD | `spatial-portfolio` (`portfolio_strategy=portfolio`) |
| ABLATION | `spatial-parallel`, `spatial-missions` |

## 7. Consecuencias

- **P12-T03 (determinismo):** sustituir el presupuesto de pared por presupuestos deterministas; la variabilidad
  observada en expanded debe desaparecer o quedar acotada, sin tocar los umbrales.
- **P12-T08 (perfil por defecto):** `spatial-portfolio` con `portfolio_strategy=portfolio` pasa a ser el perfil
  por defecto; D-02 no lo cambia.
- **P12-T09 (test de demos):** el test de las demos usa 165 (cell) y 285 (expanded) como techos de no
  regresión.

## 8. Limitaciones

- n = 5 semillas por celda; solo dos instancias.
- Una sola máquina; los tiempos de pared y el resultado pueden depender de la carga.
- Presupuesto de pared, no determinista: repetir la medición puede dar otros valores.
- Ningún resultado `OPTIMAL`; la cota inferior es una relajación débil.
- La evidencia es la de `results/p12_selection/manifest.json`; no se han añadido mediciones.
