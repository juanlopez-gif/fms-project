# P14 — CAMPAÑA CIENTÍFICA REPRODUCIBLE

> Plan de fase. Empieza cuando `P13-GATE` está DONE. Las reglas de `AGENTS.md` y del protocolo del núcleo
> mandan. Al cerrar `P14-GATE` el controlador continúa con P15 (instrucción del usuario del 4-dic-2026); la
> batería, el runner y la comprobación de comparabilidad de esta fase son la base de medida de P15–P20.
>
> **Decisiones técnicas delegadas en el Decisor** (mismas condiciones que en P12). Tareas SCIENTIFIC con
> `protocol` (hipótesis, configuración congelada, semillas, presupuesto, métrica). Resultados NEGATIVE o
> INCONCLUSIVE son válidos y se publican.

**Objetivo:** resultados que resistan revisión externa y que un tercero regenere con un comando.

---

## Diseño

**Métodos:** serial, voraz, paralelo, misiones, portfolio, reparación local (S2), replanificación completa (S3).

**Factores:** número de trabajos, AMR, máquinas, congestión de layout, intensidad de perturbación.

**Repeticiones:** ≥10 semillas; 20+ si el coste es razonable.

**Instancias:** propias, diminutas exactas (con óptimo conocido), de estrés, y al menos un benchmark externo compatible de la literatura (FJSP con transporte). No se afirma generalización solo con demos propias.

**Métricas:** makespan, cota inferior, gap, throughput, utilización de máquinas y de AMR, recorrido cargado y en vacío, esperas, tiempo de solver, tiempo de replanificación, número de replanificaciones, tasa de finalización.

---

## Tareas

**P14-T00 — Separación entre robots** (ADR + FEATURE / CRITICAL; antes de congelar la batería; el Decisor la
divide: regla y validador primero, instancias y líneas base después). Origen: instrucción del usuario del
11-dic-2026: los robots no pueden tocarse nunca.
- Regla: para cada pareja de brazos, la distancia entre sus bases es **mayor o igual que la suma de sus dos
  alcances más la tolerancia espacial**. Las zonas de trabajo circulares son disjuntas. Invariante ARM
  SEPARATION en `INVARIANTS.md`.
- Se aplica en `fms validate-instance` y en el validador independiente (sin reutilizar código de quien genera
  layouts). Test de mutación: acercar un brazo por debajo del límite se rechaza con mensaje.
- Estado medido el 11-dic-2026: las instancias de `instances/tiny/` y `demo/alvik_bottleneck.yaml` cumplen;
  **`demo/cell.yaml` (2 parejas) y `demo/expanded.yaml` (4 parejas) no cumplen** (distancia 4,0 y alcances
  4,0 + 4,0). El Decisor vuelve a medir todo `instances/` antes de decidir.
- Las demos que no cumplen se sustituyen por versiones que sí (mover brazos o reducir alcances, manteniendo
  que cada brazo alcance sus máquinas, buffers y muelles; mismo lote de trabajos). El ADR decide cómo se
  conservan las antiguas (p. ej. como instancias de regresión marcadas como anteriores a la regla): no se
  borran ni se sobrescriben en silencio.
- Las líneas base cambian: se vuelven a medir con el método canónico (D-02) y se registran con fecha y
  motivo. Los resultados anteriores (makespan 144 / 277 y los de P13) quedan como historia y **no se comparan
  ni se mezclan** con los nuevos en ninguna tabla. Los umbrales de pruebas que dependan de los valores
  antiguos se actualizan de forma explícita, uno a uno, con su justificación; nunca se relajan sin medir.
- La batería de esta fase se congela **después** de esta tarea y solo contiene instancias que cumplen
  la regla.

**P14-T01 — Runner.** `fms experiment run config.yaml` → `manifest.json`, `raw_runs.csv`, `summary.csv`, `tables/`, `figures/`, `logs/`.

**P14-T02 — Reproducción.** `fms experiment reproduce results/<run_id>/` regenera tablas y figuras sin volver a resolver.

**P14-T03 — Comparabilidad (P-17).** Presupuesto efectivo igual y medido entre métodos; comprobación automática en el análisis.

**P14-T04 — Instancias externas.** Conversor y validación de al menos un conjunto de la literatura.

**P14-T05 — Campaña.** Ejecución completa sobre un commit etiquetado de `main`.

**P14-T06 — Análisis.** Tamaños de efecto con intervalos; sin mezclar subconjuntos de instancias distintos sin declararlo.

**P14-T07 — Informe.** `EXPERIMENTS.md` con resultados negativos y amenazas a la validez.

---

## GATE P14 (tarea `P14-GATE`)
- Un tercero regenera todas las tablas y figuras con un comando desde un clon limpio.
- Toda comparación declara instancias, semillas y presupuesto efectivo.
- Las tablas distinguen `OPTIMAL` / `FEASIBLE` / `UNKNOWN` y publican el gap con su cota.
