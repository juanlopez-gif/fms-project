# P18 — CINTAS TRANSPORTADORAS (UN ENLACE)

> Plan de fase. Empieza cuando `P17-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Origen: instrucción del usuario del 4-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Riesgo CRITICAL para el esquema, el validador, los
> oráculos y las cotas; HIGH para motor, modelo y resultados.

**Objetivo:** que el planificador pueda elegir qué piezas van por cinta y cuáles por vehículo, con una
cinta **unidireccional entre dos estaciones**, y medir qué aporta.

**Alcance de esta versión:** un tipo de cinta, definido por origen, destino, tiempo de recorrido,
capacidad, separación mínima entre piezas y **una** regla explícita para cuando el buffer de destino está
lleno. La cinta es un recurso simulado, como todo lo demás (AGENTS.md §1).

**Fuera de esta versión:** bifurcaciones, acumulación por zonas, averías de cinta, cintas bidireccionales,
velocidad variable.

---

## Tareas (en orden; el validador va antes que quien produce planes)

**P18-T01 — Decisión y esquema** (ADR + FEATURE / CRITICAL). Campo opcional `conveyors` en la instancia.
El ADR fija la regla de destino lleno (una sola), el orden de las piezas (sin adelantamientos), cómo se
cargan y descargan (quién y cuánto tarda) y la huella de la cinta en el suelo como obstáculo para los
vehículos. AC: toda instancia existente sigue siendo válida y da el **mismo `plan_hash`** que antes;
una cinta mal declarada (extremos inexistentes, capacidad o tiempos no positivos, huella que tapa un
muelle) se rechaza con mensaje.

**P18-T02 — Validador independiente** (FEATURE / CRITICAL). Sin reutilizar el modelo ni el motor: cada
pieza que entra es la que sale y en el mismo orden; capacidad; separación mínima; tiempo de recorrido;
hay sitio en el destino cuando la pieza se descarga; tiempos de carga y descarga compatibles con el brazo.
AC: un test de mutación por regla (un plan correcto alterado en esa regla se rechaza). Añade el invariante
CONVEYOR CONSISTENCY a `INVARIANTS.md` y extiende UNIQUE PART LOCATION a «pieza en cinta».

**P18-T03 — Oráculo** (FEATURE / CRITICAL). Instancias diminutas con enumeración exhaustiva: una donde el
óptimo usa la cinta para unas piezas y el vehículo para otras, una donde la cinta no ayuda y una donde el
destino lleno bloquea la cinta. Los valores esperados se fijan por enumeración, no por el modelo.

**P18-T04 — Motor de simulación** (FEATURE / HIGH). Entrada, avance, espera al final y salida de piezas;
bloqueo de la entrada con la cinta llena. AC: reproduce los planes del oráculo; el comprobador
independiente de ejecuciones (P13-T05) cubre la cinta.

**P18-T05 — Modelo de planificación** (FEATURE / HIGH). En el método canónico, cada transferencia entre
estaciones enlazadas elige cinta o vehículo. AC: alcanza los óptimos del oráculo en las instancias
diminutas; sin cintas, mismo `plan_hash` que antes; todo plan con cinta pasa el validador de T02.

**P18-T06 — Cotas con cinta** (FEATURE / CRITICAL). Las cotas de P15 siguen siendo correctas cuando hay
cinta (cota ≤ óptimo en el oráculo de T03) o se declaran `UNSUPPORTED` para esas instancias. Una cota que
ignora la cinta como alternativa de transporte no se publica como válida.

**P18-T07 — Visualización** (FEATURE). La cinta y las piezas sobre ella en la animación y en el Gantt.

**P18-T08 — «Instalar una cinta» como intervención** (FEATURE / HIGH). En `fms compare` y en el editor:
dibujar un enlace entre dos estaciones, con las comprobaciones de admisibilidad (no tapa muelles, los
vehículos siguen llegando a todos sus destinos).

**P18-T09 — Experimento: con y sin cinta** (SCIENTIFIC). El mismo lote y el mismo layout con dos
vehículos, primero solos y luego con la cinta. Métricas: última entrega, tiempo de vehículo liberado,
bloqueo en destino. Protocolo congelado antes de medir. Si la cinta libera un vehículo pero la última
pieza sale a la misma hora, se publica así: es capacidad de transporte ganada y señala el siguiente cuello
de botella.

**P18-T10 — Demo de tres intervenciones** (SCIENTIFIC). La misma pantalla compara, sobre el mismo
problema: cambiar la política de recogida (P17), mover M3 (P16) e instalar una cinta.
`docs/demos/P18_DEMO.md`.

---

## GATE P18 (tarea `P18-GATE`)
- Instancias sin cinta: mismos planes y mismos hashes que antes de la fase.
- Todo plan con cinta pasa el validador independiente; mutaciones rechazadas regla por regla.
- El método canónico alcanza los óptimos del oráculo en las instancias diminutas.
- Ninguna cota publicada supera un óptimo conocido; lo no soportado se declara `UNSUPPORTED`.
- Experimento con y sin cinta reproducible con un comando.

## HIPÓTESIS (no es parte de la GATE)
- **H18-1:** en la instancia de carga alta, una cinta en el enlace más cargado reduce la última entrega.

**Prohibido:** piezas que cambian de identidad o se adelantan en la cinta; cinta de capacidad infinita por
omisión; elegir el enlace del experimento después de ver resultados sin declararlo; ampliar el alcance a lo
listado como fuera de esta versión.
