# P17-T09-NF3 — Diagnóstico: ¿las variantes S1 llegan a decidir distinto?

Resultado: `results/p17_policies/nf3_diagnosis.json` (esquema `p17-nf3-diagnosis-v1`, protocolo
`experiments/p17_policies.yaml`, sha256 `e1ba4469fd6ea0779699daaaee9e7c1479c66b7170697e82c60eb0dff706a672`).
Herramienta: `tools/p17_policies/diagnose_nf3.py`. Todo lo que aquí se mide es una célula **simulada**
(simulador de eventos discretos, S1 con presupuesto de trabajo determinista); no hay nada físico.

## Pregunta del operador

La campaña P17 (`results/p17_policies`) da diferencias exactamente 0 en todas las métricas en los 90 pares
executable de S1 para H17-1 (`oldest_request` frente a `blocking_buffer_first`) y H17-2 (`nearest_free` frente a
`earliest_completion`) (hallazgo P17-T06c-NF3). ¿Es una limitación de la batería (nunca hay una elección real
entre las variantes) o un fallo de código (la variante no se aplica)? Se pidió diagnosticarlo antes de repetir
unidades de la campaña.

## Método

Conjunto fijado por el Decisor antes de medir: 7 instancias (las del protocolo salvo
`two_alviks_high_load`), realizaciones `(nominal, 0)` y `(delay_high, 0)`, S1 ejecutado exactamente como
`tools/p17_policies/run.py` (`controller.run(..., max_seconds=10., max_events=100000, code_snapshot=None,
work_budget=S1_WORK_BUDGET, pick_policy, vehicle_policy)`), tope de 10 contrafactuales por pareja.

1. **Espía (ejecución A = `S1_oldest_nearest`).** Durante la ejecución se sustituyen los atributos de módulo
   `fms.experiments.local.PICK` y `fms.experiments.local.VEHICLE` (que `dispatch` lee en cada llamada,
   `local.py:80-81`) por objetos `Policy` con el mismo kind, nombre y versión (`oldest_request` v1,
   `nearest_free` v1, de modo que `receipt['policies']` no cambia). Cada espía devuelve el orden del original y
   registra, sobre la **misma** vista y los mismos candidatos, el orden de la variante B: `blocking_buffer_first`
   con los datos estáticos que pasa `dispatch` (`local.py:322`), y `earliest_completion` con la misma
   `delivery_request` (`local.py:203`). Una llamada es *multi* si recibe ≥ 2 candidatos y *differs* si los dos
   órdenes (listas de `job_id` / `vehicle_id`) son distintos. No se modifica `src/`.
2. **Repetición de A** (determinismo) y **ejecuciones B** por nombre, sin espía: `S1_blocking_nearest` (pareja
   pick) y `S1_oldest_earliest` (pareja vehicle).
3. **Contrafactual.** Para la pareja de kind K se repite A desde cero cambiando SOLO la llamada k de K al orden de
   la variante B; se prueban las llamadas *differs* en orden creciente y se para en la primera cuya traza
   (sha256 del JSON canónico de `actual_trace.events`) cambia, o tras min(differs, 10).

**Por qué el contrafactual demuestra elección real.** El despacho recorre las piezas en el orden que devuelve la
política de pick, enumera sus intenciones y prueba `commit` en ese orden, confirmando la primera aceptada
(`local.py:322-330`); con vehicle, las opciones se convierten en intenciones en el orden de la política
(`local.py:203`). Dos órdenes distintos solo importan si cambian qué intención se acepta primero. Si cambiar una
única llamada al orden de B cambia la traza, en esa llamada había una elección real; si ninguna llamada
*differs* la cambia, las dos políticas producen la misma ejecución. Por determinismo, la regla exige coherencia:
elección real ⇔ traza de B distinta de la de A (`consistent`). Una discrepancia, o A no determinista, sería
`CODE_DEFECT`.

## Resultados por pareja

| kind | instancia | realización | llamadas | multi | differs | contrafactuales (llamadas) | real_choice | estado A / B | decisions_equal |
|---|---|---|---|---|---|---|---|---|---|
| pick | alvik_bottleneck | nominal | 45 | 45 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| vehicle | alvik_bottleneck | nominal | 78 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| pick | alvik_bottleneck | delay_high | 45 | 45 | 0 | 0 | false | UNKNOWN / UNKNOWN | true |
| vehicle | alvik_bottleneck | delay_high | 80 | 0 | 0 | 0 | false | UNKNOWN / UNKNOWN | true |
| pick | cell_d05 | nominal | 53 | 53 | 10 | 2 (9, 21) | **true** | DEADLOCK / DEADLOCK | false |
| vehicle | cell_d05 | nominal | 164 | 11 | 0 | 0 | false | DEADLOCK / DEADLOCK | true |
| pick | cell_d05 | delay_high | 53 | 53 | 10 | 2 (9, 21) | **true** | DEADLOCK / DEADLOCK | false |
| vehicle | cell_d05 | delay_high | 164 | 11 | 0 | 0 | false | DEADLOCK / DEADLOCK | true |
| pick | expanded_d05 | nominal | 128 | 128 | 89 | 1 (21) | **true** | DEADLOCK / DEADLOCK | false |
| vehicle | expanded_d05 | nominal | 750 | 93 | 0 | 0 | false | DEADLOCK / DEADLOCK | true |
| pick | expanded_d05 | delay_high | 128 | 128 | 89 | 1 (21) | **true** | DEADLOCK / DEADLOCK | false |
| vehicle | expanded_d05 | delay_high | 750 | 93 | 0 | 0 | false | DEADLOCK / DEADLOCK | true |
| pick | p1_alternatives | nominal | 1 | 1 | 0 | 0 | false | ERROR / ERROR | true |
| vehicle | p1_alternatives | nominal | 0 | 0 | 0 | 0 | false | ERROR / ERROR | true |
| pick | p1_alternatives | delay_high | 1 | 1 | 0 | 0 | false | ERROR / ERROR | true |
| vehicle | p1_alternatives | delay_high | 0 | 0 | 0 | 0 | false | ERROR / ERROR | true |
| pick | p2_competing | nominal | 32 | 32 | 8 | 8 (13, 14, 19, 20, 26–29) | false | FEASIBLE / FEASIBLE | true |
| vehicle | p2_competing | nominal | 35 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| pick | p2_competing | delay_high | 1 | 1 | 0 | 0 | false | UNKNOWN / UNKNOWN | true |
| vehicle | p2_competing | delay_high | 3 | 0 | 0 | 0 | false | UNKNOWN / UNKNOWN | true |
| pick | portable_cell_d05 | nominal | 9 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| vehicle | portable_cell_d05 | nominal | 2 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| pick | portable_cell_d05 | delay_high | 9 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| vehicle | portable_cell_d05 | delay_high | 2 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| pick | route_templates_d05 | nominal | 26 | 26 | 3 | 1 (10) | **true** | FEASIBLE / FEASIBLE | false |
| vehicle | route_templates_d05 | nominal | 12 | 0 | 0 | 0 | false | FEASIBLE / FEASIBLE | true |
| pick | route_templates_d05 | delay_high | 19 | 19 | 2 | 1 (10) | **true** | UNKNOWN / UNKNOWN | false |
| vehicle | route_templates_d05 | delay_high | 11 | 0 | 0 | 0 | false | UNKNOWN / UNKNOWN | true |

Las 28 parejas son deterministas (A repetida da la misma traza) y coherentes (`consistent` true): donde un
contrafactual cambia la traza, B da otra traza; donde ninguno la cambia, B da la misma que A. Ningún contrafactual
quedó incompleto (en cell_d05 y expanded_d05 la elección real aparece antes del tope). Los estados son los del
recibo tal cual (INV-011): `ERROR` en p1_alternatives es el `TypeError` de S1 ya conocido (P17-T09a), `UNKNOWN` y
`DEADLOCK` se publican sin reinterpretar.

## Envío (vehicle): `earliest_completion` frente a `nearest_free` con velocidades iguales

Las 7 instancias tienen **una sola velocidad** por instancia (1.0 m/s, salvo p2_competing con 10.0 m/s). La
estimación de `earliest_completion` v1 es `empty + ceil(leg / (speed[vid] * unit))`, donde `leg` (tramo cargado
en línea recta hasta el dock de entrega más cercano) depende solo de la petición, no del vehículo. Con la misma
velocidad, el término añadido es la misma constante para todas las opciones, y el orden por
`(estimación, empty, vehicle_id)` coincide con el de `nearest_free` v1 `(empty, vehicle_id)`: lo dice el propio
docstring (`policy_interface.py:139-158`). Los datos lo confirman: 0 llamadas con órdenes distintos en las 14
parejas vehicle, aunque cell_d05 y expanded_d05 tengan 11 y 93 llamadas con varias opciones. H17-2 no puede
mostrar efecto en esta batería: es una limitación de la batería (ninguna instancia con flota de velocidades
distintas), no un fallo.

## Recogida (pick): `blocking_buffer_first` frente a `oldest_request`

Sí hay elección real en 4 de las 7 instancias (cell_d05, expanded_d05, route_templates_d05 en las dos
realizaciones). En alvik_bottleneck nunca hay una pieza bloqueante en el momento de decidir (0 órdenes
distintos en 45 llamadas multi). En p2_competing nominal los órdenes difieren en 8 llamadas, pero ninguna de las
8 cambia la ejecución (la intención aceptada es la misma), y B da exactamente la traza de A. En portable_cell_d05
no hay llamadas con varios candidatos.

## Qué pasa en los pares executable de la campaña

De las 28 parejas, las que tienen ambos lados `FEASIBLE` (`feasible_both`) son alvik_bottleneck nominal,
p2_competing nominal, portable_cell_d05 (nominal y delay_high) y route_templates_d05 nominal. En todas ellas
`real_choice` es false salvo **pick en route_templates_d05 nominal**: la llamada 10 (candidatos J1, J0;
`oldest_request` da J1 primero y `blocking_buffer_first` J0) cambia la traza, y B (`S1_blocking_nearest`) da otra
traza que A (`b0a199ed…` frente a `83a813a9…`). La campaña lo corrobora: en `manifest.json` las filas S1 de
route_templates_d05 nominal tienen `run_digest` distinto entre `S1_oldest_nearest` (`7ff71359…`) y
`S1_blocking_nearest` (`a77537aa…`), y el mismo makespan 34; `pairs.csv` da 0 en todas las métricas de esa fila
H17-1. Es decir, la variante sí se aplica y cambia las decisiones, pero en esa instancia las dos ejecuciones
acaban con las mismas métricas. Las diferencias nulas de S1 en la campaña no se deben a que la variante de pick
no se aplique; sí son nulas por construcción las de H17-2 (velocidad única).

La regla congelada del contrato asigna BATTERY_LIMITATION solo si todas las parejas `feasible_both` tienen
`real_choice` false; por la pareja pick de route_templates_d05 nominal no se cumple y, sin defecto de código, el
veredicto NF3 es UNEXPLAINED. Se publica tal cual (AGENTS.md §13.2): lo que queda sin explicar por la regla es
por qué una elección real en route_templates_d05 nominal no mueve ninguna métrica agregada; el diagnóstico no
encuentra ningún fallo de aplicación de la política.

NF3-PICK: REAL_CHOICE
NF3-VEHICLE: NO_REAL_CHOICE
NF3: UNEXPLAINED

## Consecuencia para lo siguiente

- No hay `CODE_DEFECT`: todas las parejas son deterministas y coherentes, así que no hay llamada ni pareja que
  señalar para una BUGFIX y ninguna fila S1 de la campaña queda en duda por un fallo de aplicación de las
  políticas.
- H17-2 (`nearest_free` frente a `earliest_completion`): diferencias nulas por construcción en esta batería
  (velocidad única por instancia). Repetir unidades no cambiará nada; mostrar un efecto exige una instancia con
  flota de velocidades distintas, que sería un cambio de batería (fuera de esta fase congelada, decisión del
  Decisor/operador).
- H17-1 (`oldest_request` frente a `blocking_buffer_first`): hay decisiones distintas reales (también en un par
  executable, route_templates_d05 nominal), pero sin efecto en las métricas agregadas en ese par. El veredicto
  UNEXPLAINED deja al Decisor la interpretación (P17-T06d) de por qué esa elección no mueve las métricas.

## Reproducción

```sh
# desde la raíz del árbol (≈12 min con 3 procesos; 4 CPU)
PYTHONPATH=$PWD/src ~/fms_venv/bin/python tools/p17_policies/diagnose_nf3.py \
    --out results/p17_policies/nf3_diagnosis.json --processes 3
```

Salida determinista (sin tiempos de pared ni rutas absolutas en `pairs`). Coste medido: 12 min de pared con 3
procesos para las 14 (instancia, realización); el peor caso es expanded_d05 (750 llamadas vehicle).
