# P18 — CINTAS TRANSPORTADORAS (UN ENLACE)

> Plan de fase. Empieza cuando `P17-GATE` está DONE. Mandan las reglas de `AGENTS.md` (§13) y el protocolo
> del núcleo. Origen: instrucción del usuario del 4-dic-2026.
> Funcionamiento de la cinta (dos sensores): instrucción del usuario del 11-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Riesgo CRITICAL para el esquema, el validador, los
> oráculos y las cotas; HIGH para motor, modelo y resultados.

**Objetivo:** que el planificador pueda elegir qué piezas van por cinta y cuáles por vehículo, con una
cinta **unidireccional entre dos puntos atendidos por robot**, y medir qué aporta.

**Alcance de esta versión:** un tipo de cinta, definido por origen, destino, tiempo de recorrido,
separación mínima entre piezas (el avance necesario para que una pieza recién puesta libere el sensor de
entrada) y la regla de funcionamiento de abajo. La cinta es un recurso simulado, como todo lo demás
(AGENTS.md §1).

**Regla de funcionamiento (fijada por el usuario; el ADR de T01 la formaliza, no la cambia).** La cinta es
de banda única, sin acumulación: todas las piezas avanzan o se paran a la vez y conservan su separación.
Tiene un sensor de presencia en la entrada y otro en la salida.
- **La cinta avanza si y solo si el sensor de salida está vacío.** Con una pieza en la salida, la cinta está
  parada hasta que se retira esa pieza.
- **Se puede poner una pieza si y solo si el sensor de entrada está libre**, esté la cinta en marcha o
  parada.
- Una pieza puesta en la entrada ocupa el sensor de entrada hasta que la cinta ha avanzado la separación
  mínima. Por tanto, con la cinta parada cabe poner **una** pieza más; la siguiente espera a que se vacíe la
  salida, la cinta avance y la entrada quede libre.
- El recorrido de una pieza se mide en **tiempo de cinta en marcha**, no en tiempo de reloj: una pieza llega
  a la salida cuando la cinta ha avanzado el tiempo de recorrido desde que se puso.
- La capacidad no es un parámetro independiente: resulta del tiempo de recorrido y de la separación mínima.
- Esta es la única regla para el destino lleno: si la pieza de la salida no se puede descargar, la cinta
  queda parada y, tras una colocación más, la entrada bloqueada.
- **Arranque y parada instantáneos:** la cinta pasa de parada a velocidad nominal, y al revés, sin
  transitorio.

**Quién pone y quita las piezas (fijado por el usuario).** Siempre un robot: uno pone la pieza en la entrada
y otro (o el mismo) la retira de la salida. Sirve cualquier robot de la célula cuyo alcance cubra ese
extremo: el de una estación o el del stack inicial. Cada extremo de la cinta se define por el robot que lo
atiende, no por pertenecer a una estación de proceso. Poner o quitar una pieza ocupa al robot el tiempo de
su perfil de manipulación, igual que cualquier otra de sus operaciones: el robot es un recurso compartido y
la cinta compite por él.

**Cintas y vehículos conviven (fijado por el usuario).** Que un robot atienda una o varias cintas no impide
que los vehículos lleguen a ese robot: sus muelles siguen accesibles y el planificador puede servir al
mismo robot por cinta y por vehículo en el mismo plan. Una instancia puede declarar varias cintas de este
tipo, y un robot puede atender extremos de más de una. Una cinta cuya huella deje a un robot sin acceso de
vehículo se rechaza.
Los robots de los dos extremos cumplen la separación entre robots de P16-T02b, como cualquier otra pareja.

**Fuera de esta versión:** bifurcaciones, acumulación por zonas, averías de cinta, cintas bidireccionales,
velocidad variable.

---

## Tareas (en orden; el validador va antes que quien produce planes)

**P18-T01 — Decisión y esquema** (ADR + FEATURE / CRITICAL). Campo opcional `conveyors` en la instancia.
El ADR formaliza la regla de funcionamiento de arriba (dos sensores; no la sustituye por otra), el orden de
las piezas (sin adelantamientos), cómo se declara el robot que atiende cada extremo y cuánto tarda en poner
y quitar, los supuestos que la regla no fija (simultaneidad en un mismo tick) y la huella de la cinta en el
suelo como obstáculo para los vehículos. AC: toda instancia existente sigue siendo válida y da el **mismo `plan_hash`** que antes;
una cinta mal declarada (extremos inexistentes, tiempos o separación no positivos, separación mayor que el
recorrido, extremo fuera del alcance de su robot, huella que tapa un muelle o deja a un robot sin acceso
de vehículo) se rechaza con mensaje.

**P18-T02 — Validador independiente** (FEATURE / CRITICAL). Sin reutilizar el modelo ni el motor: cada
pieza que entra es la que sale y en el mismo orden; la cinta solo avanza con el sensor de salida vacío;
solo se pone una pieza con el sensor de entrada libre; separación mínima; recorrido medido en tiempo de
cinta en marcha; hay sitio en el destino cuando la pieza se descarga; tiempos de carga y descarga
compatibles con el brazo.
AC: un test de mutación por regla (un plan correcto alterado en esa regla se rechaza). Añade el invariante
CONVEYOR CONSISTENCY a `INVARIANTS.md` y extiende UNIQUE PART LOCATION a «pieza en cinta».

**P18-T03 — Oráculo** (FEATURE / CRITICAL). Instancias diminutas con enumeración exhaustiva: una donde el
óptimo usa la cinta para unas piezas y el vehículo para otras, una donde la cinta no ayuda, una donde el
destino lleno para la cinta y una donde, con la cinta parada, se pone una pieza más y la siguiente tiene
que esperar. Además, una con el stack inicial como origen de la cinta y una donde el mismo robot recibe
piezas por cinta y por vehículo. Los valores esperados se fijan por enumeración, no por el modelo.

**P18-T04 — Motor de simulación** (FEATURE / HIGH). Entrada, avance conjunto, parada con pieza en la salida,
retirada y reanudación; bloqueo de la entrada mientras su sensor está ocupado. AC: reproduce los planes del oráculo; el comprobador
independiente de ejecuciones (P13-T05) cubre la cinta.

**P18-T05 — Modelo de planificación** (FEATURE / HIGH). En el método canónico, cada transferencia entre
estaciones enlazadas elige cinta o vehículo. AC: alcanza los óptimos del oráculo en las instancias
diminutas; sin cintas, mismo `plan_hash` que antes; todo plan con cinta pasa el validador de T02.

**P18-T06 — Cotas con cinta** (FEATURE / CRITICAL). Las cotas de P15 siguen siendo correctas cuando hay
cinta (cota ≤ óptimo en el oráculo de T03) o se declaran `UNSUPPORTED` para esas instancias. Una cota que
ignora la cinta como alternativa de transporte no se publica como válida.

**P18-T07 — Visualización** (FEATURE). La cinta y las piezas sobre ella en la animación y en el Gantt.

**P18-T08 — «Instalar una cinta» como intervención** (FEATURE / HIGH). En `fms compare` y en el editor:
dibujar un enlace entre dos robots (de estación o de stack), con las comprobaciones de admisibilidad (cada
extremo al alcance de su robot, no tapa muelles, los vehículos siguen llegando a todos sus destinos,
incluidos los robots que atienden la cinta).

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
omisión; modelar la cinta como una cola con acumulación (las piezas no se acercan entre sí con la cinta
parada); elegir el enlace del experimento después de ver resultados sin declararlo; ampliar el alcance a lo
listado como fuera de esta versión.
