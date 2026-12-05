# P19 — DISEÑO AUTOMÁTICO BAJO PRESUPUESTO

> Plan de fase. Empieza cuando `P18-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Origen: instrucción del usuario del 4-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Riesgo CRITICAL para certificados y afirmaciones de
> optimalidad; HIGH para búsqueda, evaluación y resultados.

**Objetivo:** pasar de mover equipos a mano a elegir la mejor inversión. El usuario fija los equipos
instalados, las zonas donde se puede mover maquinaria, las inversiones admisibles y un presupuesto; el FMS
compara decisiones como **mover M3, ampliar su buffer, instalar una cinta o añadir un tercer vehículo**.

**Estado de partida:** búsqueda finita de layouts con evaluación reservada (ADR 0011); comparación con
veredicto (P16); políticas (P17); cintas (P18); motor por presupuesto y reparto de núcleos (P15).

**Los costes son unidades abstractas que declara el usuario.** El FMS no estima precios reales ni afirma
rentabilidad (AGENTS.md §1).

---

## Tareas (en orden)

**P19-T01 — Decisión y esquema del problema de diseño** (ADR + FEATURE / CRITICAL). Un fichero de diseño
declara: equipos fijos; zonas admisibles por equipo móvil; catálogo de inversiones con su coste (mover una
máquina, ampliar un buffer en k, instalar una cinta entre candidatos declarados, añadir hasta n
vehículos); presupuesto; escenarios (mezclas de pedidos e incidencias) separados en **diseño** y
**reservados**; y cómo se agregan (por defecto, media de la última entrega y después recorrido físico,
como ADR 0011). AC: validación con mensajes; listas de escenarios disjuntas; nada de esto cambia una
instancia existente.

**P19-T02 — Generación de candidatos** (FEATURE / HIGH). Malla sobre las zonas con una resolución
declarada; combinaciones de inversiones dentro del presupuesto; filtro de admisibilidad (P16-T02,
P18-T08); eliminación de duplicados. AC: el número de candidatos se calcula y se informa antes de evaluar;
un candidato que excede el presupuesto nunca se evalúa; generación determinista.

**P19-T03 — Evaluación** (FEATURE / HIGH). Un único preset para todos los candidatos; caché con identidad
completa (instancia, configuración, versión del evaluador, commit); reparto de núcleos según P15-T11; los
fallos son nulos, nunca coste cero ni muestras omitidas. AC: reanudable tras una interrupción sin repetir
lo ya evaluado; cada acierto de caché reconstruye el certificado independiente.

**P19-T04 — Búsqueda por etapas** (FEATURE / HIGH). Enumeración completa cuando el conjunto es pequeño.
Si no, criba con presupuesto corto y evaluación larga de los mejores. Descartar un candidato **con
garantía** exige que su cota supere el mejor plan conocido de otro (veredicto `PROVEN_NOT_BETTER`); todo
otro descarte es heurístico y se etiqueta así. AC: el registro dice, por candidato, si se evaluó, con qué
presupuesto, y por qué se descartó.

**P19-T05 — Refinamiento de la malla** (FEATURE). Malla más fina alrededor de las zonas prometedoras, con
un tope de evaluaciones declarado. AC: el certificado indica qué posiciones y qué resolución cubre cada
ronda.

**P19-T06 — Certificado de diseño** (FEATURE / CRITICAL). `FINITE_SET_OPTIMAL` solo con cobertura
exhaustiva del conjunto declarado y comparaciones demostradas; en otro caso `BEST_FOUND`. El certificado
enumera posiciones, resolución, inversiones, escenarios, agregación y presupuestos que cubre. AC: tests que
impiden `FINITE_SET_OPTIMAL` con un solo candidato sin evaluar, un `UNKNOWN` o un descarte heurístico.
Nunca se afirma un óptimo continuo ni global.

**P19-T07 — Evaluación reservada** (SCIENTIFIC). El diseño elegido y el hash de su recibo se escriben
antes de leer ningún escenario reservado; después se evalúa en ellos y se publica la diferencia entre
rendimiento de diseño y reservado. Los escenarios reservados nunca reabren la búsqueda.

**P19-T08 — Informe de inversión** (FEATURE). Para un problema de diseño: cada intervención individual
contra la célula actual, con su coste y su veredicto, y la mejor combinación dentro del presupuesto. Se
muestra en el editor (solo lectura de una ejecución de diseño) y como HTML autónomo.

**P19-T09 — Demo** (SCIENTIFIC). Instancia de carga alta con el catálogo: mover M3, ampliar su buffer,
instalar una cinta, añadir un tercer vehículo, bajo un presupuesto declarado. `docs/demos/P19_DEMO.md`.

---

## GATE P19 (tarea `P19-GATE`)
- Ningún candidato fuera de presupuesto o inadmisible llega a evaluarse.
- Todo plan que sostiene un resultado está validado de forma independiente.
- Los certificados dicen exactamente qué cubren; ningún `FINITE_SET_OPTIMAL` sin cobertura exhaustiva.
- Selección congelada antes de la evaluación reservada (hashes y orden de escritura comprobados por test).
- Una ejecución de diseño interrumpida se reanuda y da el mismo resultado.
- Un tercero regenera el informe con un comando.

## HIPÓTESIS (no es parte de la GATE)
- **H19-1:** la mejor combinación bajo presupuesto mejora a la mejor intervención individual en los
  escenarios reservados.

**Prohibido:** usar escenarios reservados para elegir; costes o presupuestos cambiados después de ver
resultados; presentar unidades abstractas como dinero; llamar óptimo a lo mejor encontrado.
