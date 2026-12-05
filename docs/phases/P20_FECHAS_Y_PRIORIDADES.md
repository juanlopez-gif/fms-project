# P20 — FECHAS DE ENTREGA Y PRIORIDADES DE PEDIDO

> Plan de fase. Empieza cuando `P19-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Al cerrar `P20-GATE` el controlador **se detiene** (`stop_after_phase: P20`). P21 o un cambio
> de objetivo requieren una nueva instrucción del usuario. Origen: instrucción del usuario del 4-dic-2026.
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

---

## GATE P20 (tarea `P20-GATE`)
- Instancias sin fechas: mismos planes y hashes que antes de la fase.
- Las métricas de entrega publicadas las calcula el validador independiente.
- El método canónico alcanza los óptimos del oráculo para el objetivo declarado.
- Toda tabla nombra el objetivo y distingue `OPTIMAL` / `FEASIBLE` / `UNKNOWN` respecto a él.
- Ningún veredicto `PROVEN_*` sobre una magnitud sin cota certificada.

## HIPÓTESIS (no es parte de la GATE)
- **H20-1:** optimizar el objetivo con fechas reduce los pedidos urgentes tarde frente a optimizar solo la
  última entrega, con un aumento acotado de esta.

**Prohibido:** dos definiciones de retraso en el mismo informe; fechas generadas después de ver los planes;
mezclar en una tabla resultados de objetivos distintos sin declararlo.
