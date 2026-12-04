# P12 — SCHEDULER CANÓNICO Y CALIDAD DEFENDIBLE

> Plan de fase. Empieza cuando `P11-GATE` está DONE (lo determina el controlador). Las reglas de `AGENTS.md`
> y del protocolo del núcleo mandan.
>
> **Decisiones técnicas delegadas en el Decisor.** Hay tiempo y recursos: prioriza corrección, calidad,
> evidencia y reproducibilidad; puede diseñar comparaciones amplias (más semillas, más instancias), con
> presupuestos experimentales comunes y registrados, criterios congelados antes de medir y controles de
> progreso. Reintentos sin avance terminan en diagnóstico y rediseño. Tipos habituales: PERFORMANCE
> (con `protocol`), FEATURE, REFACTOR (con equivalencia antes/después), BUGFIX.

**Objetivo:** que el comando de demo ejecute el mejor método, que su calidad esté acotada y que el resultado sea reproducible.

**Estado de partida:** las demos usan `spatial-decomposed` (serial, primera solución factible, cota 0): 483 / 1163 con OR-Tools 9.14. Los perfiles `spatial-parallel`, `spatial-missions` y `spatial-portfolio` daban ≈150–158 / ≈270, medidos con scripts sin versionar y OR-Tools 9.14. La línea base con 9.15 se registró en P11-T12.

---

## Tareas (en orden; una tarea = un contrato)

**P12-T00 — Retirar la raíz heredada** (CLEANUP / CRITICAL). Borrar `~/fms_project_legacy_2026-12-02`.
Precondiciones (AGENTS.md §11): `P11-GATE` con `"status": "DONE"` en `~/fms_agent_runs/tasks/P11-GATE/state.json`;
`start_fms.sh backup status --label salvage` y `--label archive` = VERIFIED. Nunca tocar `~/fms_salvage_*`,
`~/fms_archive` ni el NAS.

**P12-T01 — Medición de selección.** En `main`, con OR-Tools fijado: los tres perfiles concurrentes sobre `cell` y `expanded`, presupuesto igual, ≥5 semillas. Driver versionado en `tools/`, resultados en `results/p12_selection/` con manifiesto (AGENTS.md §14). Sin cambiar código del planificador.

**Sobre los umbrales (leer antes de cualquier tarea):** los umbrales de makespan **no son objetivos a perseguir** por el Implementador. Son **guardrails de no regresión** derivados de una medición congelada (T01) del método elegido tal como existe. Ninguna tarea se abre para "bajar hasta 165/285"; si una tarea empeora el makespan por encima del umbral, eso es regresión (FAIL); si lo mejora, es un efecto, no un criterio.

**P12-T02 — Decisión D-02.** El Decisor elige el PRODUCTION RESEARCH METHOD con los datos de T01 y **congela los umbrales** de calidad: provisionalmente célula ≤ 165 y ampliada ≤ 285; si la medición da otra cosa, se fijan a partir de ella y **no se tocan después**.

**P12-T03 — Presupuestos deterministas (P-13).** Límites por recuento de nodos o iteraciones en vez de reloj de pared en los caminos del método elegido. AC: dos ejecuciones idénticas dan el mismo plan.

**P12-T04 — Hash lógico sin tiempos (P-13).** Sacar `plan.runtime`, timestamps y rutas absolutas del contenido hasheado. AC: `plan_hash` y `trace_hash` iguales en dos ejecuciones.

**P12-T05 — Etiquetas coherentes (P-15).** Campo `winning_stage`; la CLI imprime la cota del certificado (no `0.0`); `plan.json` promocionado tras validar; `solver_invoked` real. AC: `plan.json`, `spatial_report.json`, `metrics.json` y certificado no se contradicen.

**P12-T06 — Topes silenciosos (P-25).** `--bound-seconds` y `--max-iterations` se respetan o se rechazan con mensaje.

**P12-T07 — Asignación de máquinas en la semilla.** Resolver hasta límite (determinista), no primera solución.

**P12-T08 — Perfil por defecto (P-05).** `default_solver_profile` de `cell.yaml` y `expanded.yaml` = método de D-02.

**P12-T09 — Test de demos.** Reescribir `test_required_demo_pipeline` (decisión del Decisor, es test de aceptación): exige solapes entre trabajos > 0, cota > 0, makespan ≤ umbral de D-02, `executable: true`.

**P12-T10 — Oráculo ampliado.** Enumeración exhaustiva conjunta para 2 trabajos / 2 vehículos.

**P12-T11 — Clasificación de planificadores** en `ARCHITECTURE.md` según AGENTS.md §16.

---

## GATE P12 (tarea `P12-GATE`)
- Demos por defecto ≤ umbrales de D-02, deterministas (mismo `plan_hash` en dos ejecuciones).
- Concurrencia real y cota > 0 en ambas demos, gap publicado con una sola definición de cota.
- Replay válido; salidas coherentes.
- Tests de regresión de calidad en CI.

**Prohibido:** lógica por nombre de instancia, constantes afinadas a las demos, ajustar umbrales después de D-02.
