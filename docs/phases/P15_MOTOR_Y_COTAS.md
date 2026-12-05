# P15 — MOTOR: MEJORES PLANES Y MEJORES COTAS

> Plan de fase. Empieza cuando `P14-GATE` está DONE (lo determina el controlador). Mandan las reglas de
> `AGENTS.md` (en especial §13, reglas comunes de P15–P20) y el protocolo del núcleo.
> Origen: instrucción del usuario del 4-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Tipos habituales: SCIENTIFIC y PERFORMANCE (con
> `protocol`), FEATURE, REFACTOR (con equivalencia antes/después). Riesgo CRITICAL para todo lo que toque
> cotas, certificados, oráculos o el modelo REFERENCE.

**Objetivo:** mejorar el motor por dos vías que se miden **por separado**: encontrar mejores planes y
demostrar su calidad. El usuario indica cuánto tiempo puede esperar y qué quiere saber; la elección del
algoritmo es interna.

Tres magnitudes, nunca mezcladas en una sola cifra:

| Magnitud | Qué mide |
|---|---|
| Tiempo hasta el primer plan válido | cuánto tarda en haber algo ejecutable |
| Mejor plan a presupuesto fijo | makespan (última entrega) del mejor plan validado |
| Cota inferior y brecha | cuánto se sabe de lo lejos que está ese plan del óptimo |

**Estado de partida (se vuelve a medir en T03; estas cifras no se citan como resultado):**
- Batería, runner y comprobación de comparabilidad: los de P14.
- En una demo fuera de `main` (8 máquinas, 2 vehículos simulados, 24 piezas, 104 transportes) se documentó
  el intervalo [830, 960] ticks. Ni la instancia, ni la representación compacta del modelo de referencia,
  ni el certificado de cota están en `main` ni han pasado por este proceso. El material está en
  `~/fms_agent_runs/inbox/p15_alvik/` y es **entrada no verificada** (AGENTS.md §13.6).
- Máquina: 8 núcleos, 13 GB de RAM. OR-Tools incluye CP-SAT, SCIP y HiGHS; no hace falta otra dependencia
  para probar un segundo solver.

---

## Tareas (en orden; una tarea = un contrato; el Decisor las divide si superan 8 ficheros)

**P15-T01 — Instancia de carga alta en `main`** (FEATURE). Incorporar la instancia de 8 máquinas, 2
vehículos y 24 piezas a `instances/` (clase estrés) con su test de validación. AC: `fms validate-instance`
la acepta; el método canónico produce un plan validado dentro de un presupuesto declarado; la
documentación la llama instancia simulada (AGENTS.md §1).

**P15-T02 — Perfilado por etapas** (FEATURE / HIGH). Medir por separado construcción del grafo,
construcción del modelo, búsqueda y validación: tiempo, memoria máxima, variables y restricciones. Va a
`metrics.json`, fuera del hash lógico. AC: las etapas suman el total con una tolerancia declarada;
`plan_hash` idéntico con y sin perfilado.

**P15-T03 — Protocolo y línea base** (SCIENTIFIC). Congelar antes de medir: batería (subconjunto declarado
de la de P14 más la instancia de T01), semillas, núcleos y tres presupuestos de usuario: **30 s, 5 min y
30 min**. Registrar por caso y presupuesto: primer plan válido, mejor plan, cota, brecha, memoria y la curva
de mejora en el tiempo. Resultados en `results/p15_baseline/` con manifiesto.
Los presupuestos de usuario son de reloj; los límites internos siguen siendo deterministas (P12-T03). El
protocolo declara cómo se traduce uno en otro y registra ambos; la reproducibilidad se exige sobre el límite
determinista.

**P15-T04 — Decisión D-04: dónde invertir.** Con los datos de T03, clasificar cada caso por el síntoma que
domina y decidir qué tareas de T05–T08 se ejecutan y en qué orden:

| Síntoma medido | Tarea que lo ataca |
|---|---|
| Tarda en aparecer el primer plan válido | T05 (y optimizar la etapa propia que domine según T02) |
| El primer plan llega pronto y luego apenas mejora | T06 |
| Hay buenos planes pero la cota queda lejos | T05, T07, T08 |

Una tarea que los datos no justifican **no se ejecuta** y se registra así en D-04; eso es un resultado válido.

**P15-T05 — Representación compacta del modelo de referencia** (REFACTOR / CRITICAL). Tabla de
incompatibilidades de movimiento compartida entre ticks y vehículos, para que el modelo conjunto quepa en
memoria en instancias de carga alta. Equivalencia obligatoria: mismo conjunto de pares prohibidos que la
representación original en grafos pequeños (test de propiedad) y mismo óptimo en todas las instancias
diminutas con enumeración exhaustiva. El parche del buzón de entrada sirve de referencia, no de prueba.

**P15-T06 — Búsqueda de vecindad grande (LNS) en el método canónico** (FEATURE / HIGH). Partir de un plan
validado, liberar asignaciones y horarios de una zona (transportes en cola en un muelle o máquina, una
ventana de tiempo, un vehículo), fijar el resto y volver a resolver. AC: nunca devuelve un plan peor que el
de partida; cada mejora aceptada pasa el validador independiente; determinista por semilla con límites
deterministas; un test sobre una instancia construida donde LNS mejora estrictamente el plan inicial.

**P15-T07 — Cotas inferiores por relajación** (FEATURE / CRITICAL). Relajación de carga de máquinas,
vehículos y muelles, con certificado verificable por aritmética entera exacta. AC: en **todas** las
instancias con óptimo conocido, cota ≤ óptimo; el verificador rechaza un certificado manipulado (tests de
mutación); cada cota tiene nombre y declara qué relaja; `gap` nombra la cota (AGENTS.md §6). Una cota que
no se puede verificar no se publica.

**P15-T08 — Segundo solver para la relajación** (SCIENTIFIC). Comparar CP-SAT, SCIP y HiGHS (los incluidos
en OR-Tools) sobre la relajación de T07: calidad de la cota y tiempo, mismos casos y presupuestos. Una
dependencia nueva necesita tarea propia y actualización del lock.

**P15-T09 — Referencia compacta sobre la batería** (SCIENTIFIC). Evaluar el modelo de T05 en la batería de
T03: en qué casos da cota o plan mejores que el método canónico, a qué coste.

**P15-T10 — Selección interna por presupuesto** (FEATURE / HIGH). `fms solve` acepta el tiempo que el
usuario puede esperar y la decisión que quiere tomar (plan, cota o ambos); el motor elige la secuencia de
etapas con una tabla versionada derivada de T03–T09. AC: respeta el presupuesto con la tolerancia
declarada; la salida dice qué etapas se ejecutaron, con cuánto presupuesto, y cuál ganó; mismo límite
determinista → mismo plan.

**P15-T11 — Reparto de núcleos** (SCIENTIFIC). Medir si compensa dedicar los núcleos a una búsqueda
paralela o repartirlos entre varias evaluaciones independientes (varios layouts o instancias a la vez):
evaluaciones por hora a igual calidad, y memoria. La conclusión fija la configuración por defecto del
evaluador que usan P16 y P19.

**P15-T12 — Evaluación final emparejada** (SCIENTIFIC). Motor final contra la línea base de T03: mismos
casos, semillas y presupuestos; tamaños de efecto con intervalos; `EXPERIMENTS.md` con lo que salga.

---

## GATE P15 (tarea `P15-GATE`) — corrección de ingeniería
- Todo plan publicado está validado de forma independiente; ninguna demo empeora los umbrales de D-02.
- Toda cota publicada es correcta en el conjunto de oráculos (cota ≤ óptimo conocido) y su certificado se
  verifica con un comando.
- Las tres magnitudes se publican por separado para cada caso y presupuesto.
- La interfaz por presupuesto funciona en 30 s, 5 min y 30 min y registra lo que hizo.
- Determinismo intacto (mismo límite determinista → mismo `plan_hash`).
- Un tercero regenera tablas y figuras de `results/p15_*` con un comando.
- `docs/demos/P15_DEMO.md` (AGENTS.md §13.5).

## HIPÓTESIS (no son parte de la GATE)
- **H15-1:** con 5 min, el motor final da mejor plan que la línea base en la mayoría de los casos.
- **H15-2:** la brecha mediana baja respecto a la línea base.
- **H15-3:** la representación compacta permite cota o plan en casos donde la original no cabe en memoria.

Se publican con el resultado que salga. Prohibido abrir tareas para que una hipótesis se cumpla.

**Prohibido:** lógica por nombre de instancia; constantes afinadas a un caso; cambiar batería, semillas o
presupuestos después de T03; llamar óptimo a un factible; publicar una cota sin certificado; código
compilado propio (C, C++, Cython) sin que T02 demuestre que domina una etapa **propia** — y, aun así, es
arquitectura nueva: se pregunta al usuario.
