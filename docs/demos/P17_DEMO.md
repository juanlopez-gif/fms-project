# Demo de P17 — política de recogida base contra prioridad al buffer que bloquea

## Qué muestra la demo

La demo compara dos políticas de recogida de P17, ambas con `nearest_free` para la asignación de AMR y
ejecutadas con S1 sobre células e instancias **simuladas** (el proyecto es un prototipo de investigación solo
en simulación, AGENTS.md §1):

- `oldest_request`: se atiende la petición de transporte más antigua (política base);
- `blocking_buffer_first`: prioridad al buffer de salida cuya saturación bloquea una máquina.

La campaña emparejada de P17-T06 ejecuta las dos políticas sobre las mismas realizaciones (la instancia
nominal, y las perturbaciones `delay_low` y `delay_high` con semillas 0–9 y `realization_key` `job_sequence`),
de modo que cada par difiere solo en la política. La hipótesis H17-1 («dar prioridad al buffer que bloquea
reduce el tiempo de máquina bloqueada») se decide con la regla congelada en P17-T06c: bootstrap pareado de la
mediana sobre los pares `executable` (mínimo 10 pares). La demo hace dos cosas:

1. regenera con un comando las tablas de la campaña (`counts.csv`, `pairs.csv`, `effects.json`, `analysis.md`)
   a partir de `results/p17_policies/manifest.json` y comprueba que son idénticas a las versionadas;
2. ejecuta una comparación de políticas en vivo, corta, con `fms compare --policy-a/--policy-b`.

Una comparación de políticas nunca es `PROVEN_*`: la cota no cubre la política (`BOUND_DOES_NOT_COVER_POLICY`,
AGENTS.md §13.4). El veredicto lo calcula `fms.layout.verdict` (INV-014); la demo lo cita sin recalcularlo.
Ninguna política se llama óptima.

La instancia de carga alta (`instances/stress/two_alviks_high_load.yaml`) es la que más interesa y la que no
se puede comparar: ver «Resultado». Por eso la comparación en vivo del bloque usa una instancia pequeña y la de
carga alta va en «Ejecución larga».

## Preparar un clon limpio

Fuera del bloque de la demo (una sola vez):

```sh
git clone <url-del-repositorio> fms_project && cd fms_project
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock --require-hashes
pip install -e . --no-deps
```

## Comandos

El bloque se ejecuta con `/bin/sh -e` desde la raíz del clon, con `fms` y `python` en el PATH. Todo lo que
escribe va bajo `artifacts/` (ignorado por Git). Tarda unos 25 s (6 s la regeneración de tablas y unos 15 s la
comparación en vivo) y la comparación genera unos 113 MB.

<!-- demo:begin -->
```sh
mkdir -p artifacts/p17_demo
python tools/p17_policies/analyze.py --manifest results/p17_policies/manifest.json --out artifacts/p17_demo/analysis
for f in counts.csv pairs.csv effects.json analysis.md; do cmp artifacts/p17_demo/analysis/$f results/p17_policies/$f; done
grep '^H17-1,instances/stress/' artifacts/p17_demo/analysis/pairs.csv > artifacts/p17_demo/high_load_h17_1.csv
fms compare --a instances/demo/alvik_bottleneck.yaml --policy-a oldest_request:nearest_free --policy-b blocking_buffer_first:nearest_free --budget-seconds 30 --out artifacts/p17_demo/compare --html
```
<!-- demo:end -->

## Qué mirar

- `artifacts/p17_demo/analysis/counts.csv` y `pairs.csv`: las filas de `instances/stress/two_alviks_high_load.yaml`
  (también en `artifacts/p17_demo/high_load_h17_1.csv`, las de H17-1). Recuentos de estado por configuración y,
  por par, si ambos lados son `executable`.
- `artifacts/p17_demo/analysis/analysis.md`: la línea `H17-1: …` con el resultado de la hipótesis.
- `artifacts/p17_demo/compare/comparison.json`:
  - `sides.A` y `sides.B`: `source` `policy`, `policy`, `status`, `last_delivery_ticks` y `operation_metrics`
    (`machine_blocked`, `dock_wait`, `empty_trips`, `decision_time`);
  - `verdict`: `verdict`, `ub_a`, `ub_b` y `why_not_proven` (con `BOUND_DOES_NOT_COVER_POLICY`).
- `artifacts/p17_demo/compare/comparison.html`: el mismo informe; se abre en el navegador sin servidor y sin
  URLs externas.

## Ejecución larga

La misma comparación sobre la instancia de carga alta:

```sh
fms compare --a instances/stress/two_alviks_high_load.yaml --policy-a oldest_request:nearest_free --policy-b blocking_buffer_first:nearest_free --budget-seconds 30 --out artifacts/p17_long --html
```

**El oráculo no la ejecuta y no está medida.** El lado de política de `fms compare` no tiene tope de pared:
solo el presupuesto de trabajo S1 de 20 000 000 unidades. En la campaña, `blocking_buffer_first` agotó el tope
de pared de 1800 s en todas las ejecuciones sobre esta instancia, y al lanzar esta comparación el Decisor la
paró a los 19 min sin resultado. Su duración y su resultado son desconocidos; esta demo no da cifras para ella.

## Comprobación manual del editor

Requiere navegador (no la ejecuta el bloque):

- [ ] Lanzar `fms editor instances/demo/alvik_bottleneck.yaml --out artifacts/p17_editor` y abrir en la misma
  máquina la URL que imprime (escucha solo en 127.0.0.1 y lleva un token de sesión).
- [ ] Elegir «mismo layout, otra política» como lado B, con `blocking_buffer_first` (y `nearest_free`) en el
  selector de política de B y `oldest_request:nearest_free` en el de A.
- [ ] Pulsar Compare, esperar a que termine el cálculo por lotes y leer el panel A/B y la frase del veredicto;
  comprobar que coincide con la de `comparison.json` del bloque.
- [ ] Cerrar el servidor (Ctrl+C) y comprobar que solo se ha escrito bajo `artifacts/p17_editor`.

## Resultado

Cifras de la regeneración de tablas sobre `main` (las tablas regeneradas son idénticas byte a byte a las de
`results/p17_policies/`; campaña de 1344 filas, protocolo congelado, no re-ejecutada):

Instancia de carga alta (`instances/stress/two_alviks_high_load.yaml`), 21 ejecuciones por configuración:

- `S1_oldest_nearest` (`oldest_request` + `nearest_free`): 21 de 21 ejecuciones en `DEADLOCK`.
- `S1_blocking_nearest` (`blocking_buffer_first` + `nearest_free`): 21 de 21 en `TIMEOUT`, por el tope de
  pared de 1800 s de la campaña.
- Pares de H17-1 en esa instancia: 42; con ambos lados `executable`: 0 (un lado `DEADLOCK`, el otro `TIMEOUT`).
- Mediana de `machine_blocked.total` de `oldest_request`: 194 ticks (rango 163–239), medida hasta el
  `DEADLOCK`.

Global: pares `executable` de H17-1 = 90; resultado de H17-1: **INCONCLUSIVE**.

Comparación en vivo (`instances/demo/alvik_bottleneck.yaml`, `--budget-seconds 30`, S1 nominal, presupuesto de
trabajo determinista):

- A (`oldest_request`) y B (`blocking_buffer_first`): ambos `VALIDATED` (source `policy`).
- Veredicto: **BEST_KNOWN_EQUAL**; `ub_a` = 232, `ub_b` = 232 (última entrega, ticks).
- `why_not_proven`: `BOUND_DOES_NOT_COVER_POLICY`.
- `machine_blocked.total`: A = 0, B = 0.

Lectura: en la instancia de carga alta las dos políticas **no son comparables**: no hay ningún par executable,
así que esa instancia no aporta evidencia ni a favor ni en contra de H17-1. Un `TIMEOUT` de pared no es un
bloqueo ni demuestra que la política sea peor (INV-011); un `DEADLOCK` se cita tal cual, sin reinterpretarlo.
La ejecución en vivo vale solo para esa instancia y ese presupuesto: ambas políticas dan la misma última
entrega y 0 ticks de máquina bloqueada, es decir, ahí no hay diferencia que medir. Ninguna política se
declara óptima. El resultado se publica tal como salió y no bloquea la puerta (AGENTS.md §13.2).
