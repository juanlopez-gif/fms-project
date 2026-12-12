# P16 — EDITOR DE CÉLULA Y COMPARACIÓN DE LAYOUTS

> Plan de fase. Empieza cuando `P15-GATE` está DONE. Mandan las reglas de `AGENTS.md` (en especial §1,
> excepción del editor local, y §13) y el protocolo del núcleo. Origen: instrucción del usuario del
> 4-dic-2026.
>
> **Decisiones técnicas delegadas en el Decisor.** Tipos habituales: FEATURE, SCIENTIFIC. Riesgo CRITICAL
> para el veredicto de comparación (afirma que algo está demostrado); HIGH para el servidor local.

**Objetivo:** abrir la célula, arrastrar una máquina y comparar el layout A con el B con una respuesta que
sirva para decidir: cuánto se gana, qué espera cambió y **si esa ventaja está demostrada**.

**Estado de partida:**
- `fms optimize-layout` (ADR 0011): búsqueda finita, cada máquina arrastra sus buffers y su muelle,
  comprobaciones de alcance y acceso, un único preset de evaluación para todas las parejas, caché.
- `fms visualize` genera HTML estático (animación, Gantt). No hay editor ni proceso interactivo.
- Motor con interfaz por presupuesto y cotas con nombre: P15.

---

## Qué significa «demostrada»

Para el mismo pedido y el mismo modelo, cada layout tiene un mejor plan validado (`UB`) y una cota (`LB`).

| Situación | Veredicto | Frase |
|---|---|---|
| `UB_B < LB_A` | `PROVEN_BETTER` | B supera incluso el límite teórico de A. |
| `UB_B < UB_A` y `UB_B ≥ LB_A` | `BEST_KNOWN_BETTER` | El mejor plan conocido de B es mejor; A aún podría admitir uno igual o mejor. |
| `UB_B = UB_A` | `BEST_KNOWN_EQUAL` | Sin diferencia en los mejores planes conocidos. |
| `UB_B > UB_A` y `LB_B < UB_A` | `BEST_KNOWN_WORSE` | El mejor plan conocido de B es peor; no está demostrado que B no pueda mejorar. |
| `LB_B ≥ UB_A` | `PROVEN_NOT_BETTER` | Ningún plan de B puede mejorar al ya conocido de A. |
| falta una cota, un plan validado, o pedido/modelo distintos | `NOT_COMPARABLE` | Se dice qué falta. |

Ejemplo: A = [830, 960]. Un plan de B de 920 es `BEST_KNOWN_BETTER` (40 ticks mejor que lo conocido de A).
Un plan de B de 820 es `PROVEN_BETTER`.

---

## Tareas (en orden)

**P16-T01 — Decisión de arquitectura del editor** (ADR). Fijar: todo lo que hace el editor se puede
reproducir desde la CLI; servidor local de la biblioteca estándar, solo `127.0.0.1`, lanzado a mano con
`fms editor`; página sin recursos externos; los trabajos de cálculo son subprocesos de la CLI con
presupuesto; idioma de la interfaz (por defecto inglés, textos centralizados).

**P16-T02 — Mover un equipo** (FEATURE / HIGH). Función pura y comando que aplican «mover la máquina M a
(x, y)» a una instancia con la semántica de ADR 0011 (buffers y muelle se trasladan; aritmética exacta) y
devuelven la instancia nueva o las razones del rechazo (alcance, acceso, solape, fuera de zona,
separación entre robots de T02b). AC: mismo
resultado que el generador de candidatos de `layout/` para el mismo movimiento; instancias con tablas de
viaje se rechazan; la instancia original no se modifica.

**P16-T02b — Separación entre robots en el editor** (FEATURE / HIGH; antes de T03). La regla ARM SEPARATION
(P14-T00: distancia entre bases ≥ suma de alcances más tolerancia; los robots no pueden tocarse nunca) es
motivo de rechazo en T02 (mover un equipo), en el editor, en «instalar una cinta» (P18-T08) y en el filtro
de admisibilidad del diseño automático (P19). AC: un movimiento que acerca dos brazos por debajo del límite
se rechaza con mensaje; el editor muestra el motivo; se usa la comprobación del validador, no una segunda
definición.

**P16-T03 — `fms compare`** (FEATURE / HIGH). Dos instancias (o una y un movimiento), un presupuesto y un
único preset de evaluación para ambas (mismas semillas, límites y núcleos). Produce `comparison.json`: por
lado, plan validado, última entrega, esperas por muelle, viajes en vacío y cargados, cotas con su nombre y
estado. AC: dos ejecuciones dan el mismo `comparison.json` salvo campos de tiempo; un lado sin plan
validado aparece como tal, nunca con coste cero.

**P16-T04 — Veredicto** (FEATURE / CRITICAL). La tabla de arriba como función pura sobre `comparison.json`,
con la frase explicativa. AC: test exhaustivo de todas las configuraciones de intervalos (incluidos
empates y cotas ausentes); nunca `PROVEN_*` sin desigualdad estricta donde la tabla la exige, sin ambos
planes validados o con pedidos, modelos o alcances de cota distintos. Añade el invariante
COMPARISON HONESTY a `INVARIANTS.md`.

**P16-T05 — Informe de comparación autónomo** (FEATURE). `fms compare --html` genera un único
`comparison.html` con las dos animaciones, la tabla de métricas y el veredicto. Se abre sin servidor y se
puede enviar a una reunión. AC: ninguna URL externa en el fichero.

**P16-T06 — Servidor del editor** (FEATURE / HIGH). `fms editor <instancia> --out <dir>`: sirve la página,
valida movimientos (T02) al vuelo, lanza comparaciones (T03) de una en una y da su estado. AC, todos con
test: solo escucha en `127.0.0.1`; exige un token de sesión aleatorio y comprueba la cabecera `Host`;
escribe únicamente bajo `--out`; rechaza rutas fuera de él; no modifica `instances/`; un trabajo se puede
cancelar; el servidor termina limpio.

**P16-T07 — Página del editor** (FEATURE). Plano de la célula, arrastrar máquinas (buffers y muelle las
siguen), aviso inmediato si la posición no es admisible, botón **Compare**, panel A/B con los dos vídeos,
última entrega, esperas por muelle, viajes en vacío, cotas y la frase del veredicto. La lógica vive en
Python; el JavaScript dibuja y envía. AC: test de humo del flujo completo por HTTP (abrir, mover, comparar,
leer el resultado); ninguna URL externa; lista de comprobación manual en la demo.

**P16-T08 — Demo de los dos vehículos** (SCIENTIFIC). Sobre la instancia de carga alta: mover M3 y
comparar. Se publica lo que salga, también si mover M3 no mejora. `docs/demos/P16_DEMO.md`.

---

## GATE P16 (tarea `P16-GATE`)
- Flujo completo del editor ejecutado por script (abrir, mover, comparar, veredicto).
- El servidor solo es accesible desde la propia máquina y solo escribe bajo su directorio de salida.
- Toda comparación del editor se reproduce con `fms compare` y da el mismo `comparison.json`.
- Veredicto con test exhaustivo; ambos planes validados de forma independiente.
- Página e informe sin recursos externos.

**Prohibido:** un veredicto calculado en JavaScript; presets de evaluación distintos para A y B; escuchar
en otra interfaz que `127.0.0.1`; autenticación, usuarios o base de datos; editar ficheros de
`instances/` desde el editor; llamar «óptimo» a un layout fuera de un conjunto finito declarado (ADR 0011).
