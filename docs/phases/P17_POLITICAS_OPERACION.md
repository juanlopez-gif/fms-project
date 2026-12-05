# P17 — POLÍTICAS DE OPERACIÓN

> Plan de fase. Empieza cuando `P16-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Origen: instrucción del usuario del 4-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Tipos habituales: FEATURE, SCIENTIFIC. Riesgo HIGH
> (simulación, resultados experimentales); CRITICAL si se toca el comprobador independiente.

**Objetivo:** saber, con cifras, si basta con operar mejor la célula actual antes de recomendar una
inversión física. Si una política de recogida elimina gran parte de una cola, eso es una alternativa
cuantificada a mover una máquina o instalar una cinta.

**Estado de partida:** ejecución simulada de planes, información realista con latencia, perturbaciones,
comprobador independiente y estrategias S0–S3 de P13; `simulation/policies.py`; comparación y editor de P16.

---

## Las tres decisiones

| Decisión | Políticas a comparar |
|---|---|
| **Qué recoger** | la petición más antigua · prioridad al buffer de salida cuya saturación bloquea una máquina |
| **Qué vehículo enviar** | el libre más cercano · el que antes completa la entrega (recorrido en vacío, reservas del pasillo, disponibilidad del muelle) |
| **Cuándo replanificar** | nunca (S0) · reparación local (S2) · reoptimización del trabajo pendiente (S3), con disparo por evento o periódico |

---

## Tareas (en orden)

**P17-T01 — Interfaz de política y puntos de decisión** (ADR + REFACTOR). Definir dónde actúa cada
decisión bajo cada estrategia S0–S3 y una interfaz única: una política decide **solo** con las
observaciones disponibles (P13-T03), es determinista y tiene nombre y versión. AC: las políticas actuales
pasan a la interfaz sin cambiar ningún resultado (equivalencia antes/después).

**P17-T02 — Políticas de recogida** (FEATURE / HIGH). Las dos de la tabla. AC: test sobre un escenario
construido en el que eligen piezas distintas; con latencia de observación la decisión usa lo observado, no
el estado del motor.

**P17-T03 — Políticas de envío** (FEATURE / HIGH). Las dos de la tabla. La estimación de «antes completa»
declara qué cuenta y qué ignora. AC: escenario construido donde el más cercano no es el que antes entrega.

**P17-T04 — Coste real de decidir** (FEATURE / HIGH). El tiempo de cálculo de una replanificación consume
tiempo simulado según una regla declarada: la decisión surte efecto después, no al instante. Disparadores
por evento (retraso por encima de un umbral) y periódico. AC: una replanificación lenta produce una
ejecución distinta de una instantánea; la regla y los umbrales se fijan antes de medir.

**P17-T05 — Métricas de operación** (FEATURE / HIGH). Espera por muelle, tiempo de máquina bloqueada por
buffer lleno, viajes en vacío, cambios de misión que sufre cada vehículo, tiempo de decisión. Las calcula
el comprobador independiente a partir de la traza, no el motor.

**P17-T06 — Campaña emparejada** (SCIENTIFIC). Combinaciones de políticas sobre las **mismas**
realizaciones, en nominal y con perturbaciones, en la batería y la instancia de carga alta. Protocolo
congelado antes de medir. Resultados en `results/p17_policies/`; tamaños de efecto con intervalos.

**P17-T07 — La política como intervención comparable** (FEATURE). `fms compare` y el editor aceptan
«mismo layout, otra política» como lado B, con las métricas de T05. El veredicto `PROVEN_*` solo se usa si
la cota de A cubre también la política comparada; si no, `BEST_KNOWN_*` o `NOT_COMPARABLE`, diciendo por qué.

**P17-T08 — Demo** (SCIENTIFIC). Sobre la instancia de carga alta: política de recogida base contra
prioridad al buffer que bloquea. `docs/demos/P17_DEMO.md`, con lo que salga.

---

## GATE P17 (tarea `P17-GATE`) — corrección de ingeniería
- Toda ejecución pasa el comprobador independiente; sin solapes ni colisiones; pasado inalterado.
- Comparaciones emparejadas (mismas realizaciones) y completas para todas las combinaciones declaradas.
- Las políticas solo usan observaciones (test con latencia 0 y mayor que 0).
- Resultados reproducibles: misma semilla → mismas decisiones y mismas métricas.
- Un tercero regenera tablas y figuras con un comando.

## HIPÓTESIS (no son parte de la GATE)
- **H17-1:** dar prioridad al buffer que bloquea reduce el tiempo de máquina bloqueada.
- **H17-2:** enviar el vehículo que antes completa da menor última entrega que enviar el más cercano.
- **H17-3:** con perturbaciones, replanificar por evento da mejor resultado que no replanificar, contando el
  tiempo de decisión.

**Prohibido:** políticas con previsión de lo que aún no se ha observado; afinar una política a una
instancia; cambiar batería, realizaciones o umbrales después de ver resultados; modificar S3 para que una
hipótesis se cumpla.
