# P20 — FECHAS DE ENTREGA Y PRIORIDADES DE PEDIDO

> Plan de fase. Empieza cuando `P19-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Al cerrar `P20-GATE` el controlador **se detiene** (`stop_after_phase: P20`). P21 o un cambio
> de objetivo requieren una nueva instrucción del usuario. Origen: instrucción del usuario del 4-dic-2026.
> P20-T10 (pedido nuevo durante la ejecución): instrucción del usuario del 11-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Riesgo CRITICAL para el esquema, la definición del
> objetivo, el validador, los oráculos y las cotas.

**Objetivo:** que el FMS distinga entre dos soluciones que terminan el lote a la misma hora cuando una de
ellas entrega a tiempo todos los pedidos urgentes.

**Estado de partida:** el único objetivo es la última entrega (makespan). Los trabajos no tienen fecha ni
prioridad.

**Fuera de esta fase:** tiempos de cambio de referencia y tamaño de lote. Necesitan una instrucción nueva.

---

## Tareas (en orden; el validador va antes que quien produce planes)

**P20-T01 — Decisión y esquema** (ADR + FEATURE / CRITICAL). Campos opcionales por trabajo: fecha de
entrega (ticks) y prioridad; agrupación en pedidos. El ADR fija **una** definición del objetivo (por
defecto, lexicográfico: primero el retraso ponderado por prioridad, después la última entrega) y los
nombres de las métricas (retraso, pedidos tarde, pedidos urgentes a tiempo). AC: toda instancia existente
sigue siendo válida y da el mismo `plan_hash`; sin fechas, el objetivo es el de antes.

**P20-T02 — Validador independiente de entregas** (FEATURE / CRITICAL). Calcula por su cuenta, desde el
plan o la traza, la entrega de cada trabajo, su retraso y las métricas del ADR. AC: test de mutación (un
plan con una entrega retrasada un tick cambia la métrica y el validador lo detecta si el plan declara otra).

**P20-T03 — Oráculo** (FEATURE / CRITICAL). Instancias diminutas con enumeración exhaustiva para el
objetivo nuevo, incluida una donde el plan de menor makespan no es el de menor retraso.

**P20-T04 — Objetivo en el método canónico** (FEATURE / HIGH). AC: alcanza los óptimos del oráculo; sin
fechas, mismo `plan_hash` que antes; el estado (`OPTIMAL`, `FEASIBLE`…) se refiere al objetivo declarado y
la salida lo nombra.

**P20-T05 — Línea base por fecha** (FEATURE). Despacho por fecha de entrega más temprana, como BASELINE
para el objetivo nuevo.

**P20-T06 — Cotas para el objetivo nuevo** (FEATURE / CRITICAL). Una cota inferior del retraso con
certificado, o `UNSUPPORTED` explícito. Mientras no haya cota del retraso, el veredicto de comparación
sobre retraso solo puede ser `BEST_KNOWN_*`; `PROVEN_*` queda reservado a la magnitud que tenga cota.

**P20-T07 — Políticas con prioridad** (FEATURE / HIGH). Las políticas de recogida y envío de P17 con
variante que atiende a prioridad y fecha; la replanificación (P13) conserva el objetivo declarado.

**P20-T08 — Comparación, editor y diseño** (FEATURE). `fms compare`, el editor y el informe de inversión
muestran pedidos a tiempo y retraso junto a la última entrega; el diseño (P19) puede agregar por el
objetivo nuevo.

**P20-T09 — Experimento y demo** (SCIENTIFIC). Dos layouts con la misma última entrega y distinto
cumplimiento de pedidos urgentes; batería con fechas generadas por una regla declarada y sembrada.
`docs/demos/P20_DEMO.md`.

**P20-T10 — Pedido nuevo durante la ejecución** (ADR + FEATURE / CRITICAL; el Decisor la divide: decisión,
oráculo y validador antes que la implementación). Hoy `NEW_JOB` solo lo atiende el despachador voraz (S1);
D-04 lo rechaza sobre un plan dado (S0, S2) y S3 no lo recibe como disparo. Objetivo: que un pedido que
llega en un tick intermedio (p. ej. uno urgente en el tick 100) entre en el plan optimizado.
- Enmienda de D-04: S3 acepta `NEW_JOB` como disparo. El trabajo llega con su fecha y su prioridad (T01),
  se añade al modelo residual y se reoptimiza con el objetivo declarado. Pasado congelado; lo que está en
  curso se preserva y no se interrumpe (pieza en máquina o a bordo incluida). S0 y S2 siguen rechazándolo de
  forma explícita, salvo que la enmienda decida y justifique otra cosa.
- AC1 (oráculo): instancias diminutas con enumeración exhaustiva del problema residual tras la llegada; S3
  alcanza su óptimo para el objetivo declarado. Incluye un caso donde atender al urgente empeora la última
  entrega.
- AC2 (causalidad): hasta el tick de llegada más la latencia de observación, la ejecución es idéntica a la
  de la misma semilla sin el pedido. Ninguna decisión usa el pedido antes de observarlo.
- AC3 (validación): la ejecución pasa el comprobador independiente de P13 y las métricas de entrega las
  calcula el validador de T02, también para el trabajo nuevo.
- AC4 (compatibilidad): sin `NEW_JOB`, mismos planes, trazas y hashes que antes de la tarea.
- AC5: `INFEASIBLE` / `UNKNOWN` explícitos; en ese caso se conserva el plan anterior y el pedido queda
  registrado como no atendido.
- AC6 (comparación y demo): S3 frente a S1 con prioridad (T07) sobre las mismas realizaciones y las mismas
  llegadas, generadas por una regla declarada y sembrada antes de ver los planes. Sección propia en
  `docs/demos/P20_DEMO.md`.

---

## GATE P20 (tarea `P20-GATE`)
- Instancias sin fechas: mismos planes y hashes que antes de la fase.
- Las métricas de entrega publicadas las calcula el validador independiente.
- El método canónico alcanza los óptimos del oráculo para el objetivo declarado.
- Toda tabla nombra el objetivo y distingue `OPTIMAL` / `FEASIBLE` / `UNKNOWN` respecto a él.
- Ningún veredicto `PROVEN_*` sobre una magnitud sin cota certificada.
- Con `NEW_JOB` durante la ejecución (T10): ejecución idéntica a la de referencia hasta la observación del
  pedido, replay válido con el comprobador independiente y métricas calculadas por el validador de entregas.

## HIPÓTESIS (no es parte de la GATE)
- **H20-1:** optimizar el objetivo con fechas reduce los pedidos urgentes tarde frente a optimizar solo la
  última entrega, con un aumento acotado de esta.
- **H20-2:** ante un pedido urgente que llega durante la ejecución, S3 lo entrega con menos retraso que S1 con
  prioridad en la mayoría de las realizaciones. Se publica el resultado que salga; prohibido modificar S3
  con el objetivo de que se cumpla.

**Prohibido:** dos definiciones de retraso en el mismo informe; fechas generadas después de ver los planes;
mezclar en una tabla resultados de objetivos distintos sin declararlo.
