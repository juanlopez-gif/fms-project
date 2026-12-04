# P13 — REPLANIFICACIÓN DINÁMICA REAL

> Plan de fase: **ejecución simulada y replanificación**. Empieza cuando `P12-GATE` está DONE. Las reglas de
> `AGENTS.md` y del protocolo del núcleo mandan.
>
> **Decisiones técnicas delegadas en el Decisor** (mismas condiciones que en P12). La GATE es de
> ingeniería (`ENGINEERING_VERDICT`); la hipótesis H1 es un resultado científico (`SCIENTIFIC_RESULT`:
> POSITIVE, NEGATIVE o INCONCLUSIVE) que se registra tal cual y no bloquea el cierre.

**Definición.** Replanificar es:

```text
plan optimizado existente + estado de ejecución observado + perturbación
→ congelar el pasado, preservar lo que está en curso, optimizar el futuro
→ nuevo plan validado
```

Un despachador voraz **no** se llama replanificación del scheduler.

**Estado de partida (auditoría §8.2, P-06, P-18, P-26):** `simulate --perturbations --replan` no ejecuta planes CP-SAT (`--plan` rechazado), usa un voraz serial que conoce el retraso antes de empezar la acción; las observaciones no influyen en decisiones; el viaje nunca se perturba; el comprobador reutiliza el motor que produjo la ejecución; el estado `DEADLOCK` es inalcanzable; `scheduling/replan.py::replan()` no tiene llamador.

---

## Tareas (en orden; el Decisor las divide si superan 8 ficheros)

**P13-T01 — `FMSState`.** Estado dinámico explícito: tiempo actual, estados de trabajos y operaciones, operaciones en curso, máquinas, posición y carga de AMR, buffers, transportes activos, reservas, disponibilidad. Serializable y validado.

**P13-T02 — Ejecución de un plan nominal.** El controlador ejecuta un plan espacial del método canónico (P12); `--plan` permitido en modo perturbado.

**P13-T03 — Información realista.** Duraciones reveladas al completar (no antes); decisiones tomadas desde las observaciones con latencia, no desde el estado del motor. Test: latencia 0 y latencia 8 producen decisiones distintas.

**P13-T04 — Perturbaciones** (todas simuladas, deterministas por semilla): `PROCESS_DELAY`, `TRANSPORT_DELAY`, `MACHINE_UNAVAILABLE`, `AMR_UNAVAILABLE`, `PATH_BLOCKED`, `NEW_JOB`, `JOB_CANCELLED`.

**P13-T05 — Comprobador independiente (P-18).** Verificación de ejecuciones perturbadas sin reutilizar el `Engine` que las produjo.

**P13-T06 — Interbloqueo (P-26).** Grafo de esperas y estado `DEADLOCK` alcanzable y probado.

**P13-T07 — Estrategias.** S0 sin replanificación; S1 voraz (el actual); S2 reparación local; S3 reoptimización CP-SAT del trabajo residual con pasado congelado.

**P13-T08 — Evaluación.** Mismas realizaciones de perturbación para S0–S3; métricas: makespan, retraso, tiempo de solver, número de replanificaciones, estabilidad (cambios respecto al plan anterior).

---

## GATE P13 (tarea `P13-GATE`) — corrección de ingeniería

Para cada escenario y estrategia S0–S3:
- S0–S3 se ejecutan sobre **las mismas realizaciones** de perturbación (comparación emparejada) y producen resultados completos;
- pasado inalterado; estado en curso preservado (pieza a bordo incluida);
- sin solapes de recursos ni colisiones; replay válido con el comprobador independiente;
- `INFEASIBLE` explícito si no hay solución;
- resultados reproducibles (misma semilla → mismos planes y mismas métricas).

## HIPÓTESIS DE INVESTIGACIÓN (no es parte de la GATE)

**H1:** S3 (reoptimización residual) obtiene menor makespan que S1 (voraz) en la mayoría de las realizaciones de las demos con retrasos sembrados.

- Se mide y se publica en `EXPERIMENTS.md` con el resultado que salga.
- **Si H1 no se cumple, P13 se cierra igual**: el software puede ser correcto aunque la hipótesis sea falsa. Un resultado negativo es un resultado.
- **Prohibido** abrir tareas para modificar S3 con el objetivo de que H1 se cumpla. Mejoras del algoritmo solo con justificación técnica propia, aprobadas por el usuario, y evaluadas después contra la misma batería congelada.
