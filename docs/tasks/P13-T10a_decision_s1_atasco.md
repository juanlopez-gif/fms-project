# P13-T10a — Enmienda de D-04: atasco de S1 y parada certificada

Tipo DOCUMENTATION, riesgo HIGH. Decisión escrita en `docs/decisions/D-04-estrategias-replanificacion.md`,
sección «Enmienda P13-T10 — atasco de S1 y parada certificada» (añadida al final; las 978 líneas anteriores no
cambian). Hallazgos de origen: **P13-T09a-NF1** (S1 en `cell` no entrega ningún trabajo; 101/145 búsquedas
agotan `max_states` frente a AMR parados) y **P13-T08b-NF1** (S1 agota `S1_WORK_BUDGET` en `cell` y la corta el
driver en `expanded`; 0/20 completas en ambas).

## Qué se decidió

1. **Causa.** S1 no está sin continuación cuando agota el presupuesto: el 99,8–99,95 % de las unidades se gasta
   en búsquedas de ruta hacia un dock que otro AMR parado retiene hasta el horizonte. Esas búsquedas no pueden
   encontrar ruta y se repiten en cada tick nuevo.
2. **Detección (P13-T10b).** Con `work_budget`, `route_duration` responde `GOAL_HELD` (1 unidad) cuando el
   destino está retenido hasta el horizonte por otro AMR a distancia ≤ umbral. Es una prueba, así que las
   decisiones no cambian. La parada actual se clasifica por el tick de parada: `TIMEOUT` / custodia /
   `dock_wait` / `UNKNOWN`.
3. **Certificado nuevo `dock_wait`** (custodia + docks retenidos), aceptado solo por el comprobador independiente
   nuevo `verify_dock_deadlock`. Este comprobador repite el estado con `History` y no usa `Engine`,
   `fms.experiments.local` ni `fms.simulation.diagnostics`. Ampliar el comprobador hace CRITICAL a P13-T10b.
   El recibo de S1 publicará `receipt['certificate']`, porque hoy un `DEADLOCK` de S1 no lo lleva y el oráculo
   lo rechazaría.
4. S1 sigue siendo S1: sin reoptimización, sin el modelo de S2/S3, sin CP-SAT, sin desvío a aparcamiento y sin
   cambiar `S1_WORK_BUDGET`. Los resultados de `portable_cell` deben dar el mismo `run_digest`. Mutaciones
   M5–M8. Campaña P13-T08e en `results/p13_evaluation_c/` con pilotos previos; un corte de pared se publica
   como «no medido». H1 no se ajusta.

## Comandos ejecutados

Árbol de medición: worktree temporal de `main` (`06f3c5d`) en `/tmp/p13t10a/wt` (sin `state/`), con
`PYTHONPATH=/tmp/p13t10a/wt/src` y `~/fms_venv/bin/python`. Los scripts y las salidas están en `/tmp/p13t10a/`;
nada se escribió en el repositorio. Planes nominales congelados:
`~/fms_project/artifacts/p13_evaluation/83d5453f4da61441302ebf7d4b262f603143b8d2/nominal/<instancia>/plan.json`
(sha256 = `FROZEN_PLAN_SHA256` de `run_evaluation_b.py`).

- `diag_s1.py INSTANCIA PLAN PERFIL SEMILLA WORK_BUDGET MODO SALIDA` llama a
  `run_strategy(instance, plan, run_evaluation.config_for(perfil, semilla), 'S1', max_seconds=120.0,
  max_events=100000, code_snapshot=None, work_budget=WORK_BUDGET)`. Envuelve
  `fms.experiments.local.route` para registrar tick, AMR, origen, destino, estado, expansiones y unidades de
  cada búsqueda, y el predicado `goal_held`. Hay dos modos:
  - `observe`: el comportamiento es idéntico al de `main`.
  - `shortcut`: contrafactual; si `goal_held`, devuelve «no encontrada» con 1 unidad.

  Calcula el `run_digest` con la fórmula del WORKER de `run_evaluation_b.py`.
- `inspect_receipt.py` lee los recibos S1 guardados de P13-T08b en
  `artifacts/p13_evaluation_b/9b9ca74…/receipts/`.
- `dock_wait_proto.py INSTANCIA RECIBO [x free]` es el prototipo del cierre custodia + docks. Trabaja sobre el
  estado repetido con `fms.validation.order_deadlock._replay` (`verify_hold` + `History`); `free` mueve lejos la
  pose de un AMR (mutación).
- `aggregate.py` reúne las 54 ejecuciones `shortcut` y las compara con `results/p13_evaluation_b/manifest.json`.

Ejecuciones (cada una por debajo de 1800 s de pared):

| Ejecución | Modo, presupuesto | Resultado |
|---|---|---|
| `cell` `delay_low` s0 | observe, 3 000 000 (reducido) | `TIMEOUT`, 2 999 993 usadas, 368,6 s; 7 acciones terminadas, último evento t=21; 30 búsquedas: 14 `FOUND` (39 u.), 16 `BUDGET_EXHAUSTED` todas `goal_held` (2 998 491 u., 13 437–199 024 expansiones) |
| `expanded` `delay_low` s0 | observe, 2 000 000 (reducido) | `TIMEOUT`, 1 999 993 usadas, 532 s; 2 acciones; 21 búsquedas: 10 `FOUND`, 11 `BUDGET_EXHAUSTED` todas `goal_held` (1 996 387 u.) |
| `cell` 2 perfiles × s0..8 (18) | shortcut, 20 000 000 | 18 `UNKNOWN` (hoy sin certificado), 2 001 u., 6–14 s; parada en t=175–231, 52 reconciliaciones, 1/6 entregado; 90 `FOUND` + 246 `goal_held`, 0 fallos de otro tipo; `verify_hold` válido |
| `expanded` 2 perfiles × s0..8 (18) | shortcut, 20 000 000 | 18 `UNKNOWN`, 13 031 u., 80–131 s; parada en t=545–671, 127 reconciliaciones, 1/12 entregado; 615 `FOUND` + 1 857 `goal_held`, 0 fallos de otro tipo |
| `portable_cell` 2 perfiles × s0..8 (18) | observe (s0) y shortcut (18), 20 000 000 | `FEASIBLE`, 110 u., makespan 15 (s0); 0 `goal_held`; `run_digest` igual al de `results/p13_evaluation_b` en 18/18 |

Comprobaciones derivadas:

- Las trazas en modo observación son prefijo exacto de las del atajo: `cell` 14 eventos, `expanded` 4.
- En los 18 recibos de `cell` de P13-T08b (52 eventos, 26 reconciliaciones), los 50 primeros eventos son
  idénticos a los del atajo. La divergencia está en el último tick de búsqueda del original (t=76…113): allí
  `route_duration` devolvió `None` sin buscar porque el presupuesto global ya estaba agotado, y despachó otra
  intención antes del `TIMEOUT`.
- Recibo guardado `cell__delay_low__0__S1__1.json`: `TIMEOUT`, 145 búsquedas (44 `FOUND`, 101
  `BUDGET_EXHAUSTED`). En el checkpoint (t=77), J0 está lista para `L` en `M2`, así que aún había progreso
  posible y el `TIMEOUT` no era un atasco real.
- Estado de parada en `cell` s0 con el atajo (t=175). Se forma un ciclo:
  - AMR0, vacío en `sink_dock`, necesita llegar a `source_dock`;
  - `source_dock` lo ocupa AMR3, con J4;
  - J4 necesita `dock_M1`, que ocupa AMR1 con J3;
  - J3, y también J1 (en AMR2, en `dock_M2`), necesitan `sink_dock`, que ocupa AMR0.

  `classify_dispatch_wait` no lo cierra porque AMR0 está libre en custodia.
- Prototipo `dock_wait`: certificable en 18/18 de `cell` (5/5 piezas) y 18/18 de `expanded` (11/11). Con la
  mutación `free` no cierra: `cell` s0 0/5, `cell` `delay_high` s3 0/5, `expanded` s0 3/11, `expanded`
  `delay_high` s5 3/11.

## Riesgos abiertos

- El certificado `dock_wait` no modela rutas bloqueadas a mitad de pasillo. Si P13-T08e encuentra una, esa
  ejecución queda `UNKNOWN` (no completa) y se pregunta. En las 36 paradas medidas no hubo ninguna.
- El cierre exige que todas las piezas pendientes queden cerradas. Un atasco parcial con otra parte del lote
  aún viva no se certifica: es conservador.
- P13-T10b toca el comprobador y el oráculo, así que es CRITICAL. Las mutaciones M5–M8 deben probarse sobre
  `main` y contra cada mutación antes de emitir su contrato.
- El `receipt_sha256` de `portable_cell` cambiará porque el recibo incluye `code_snapshot`. La identidad se
  juzga por `run_digest`.
- H1: S1 terminaría `DEADLOCK` sin makespan en `cell` y `expanded`, así que es previsible que H1 siga
  `INCONCLUSIVE`. Se publica tal cual.
- El tiempo de pared de `expanded` con el atajo (80–131 s con 5 procesos) lo dominan la verificación en vivo y
  la repetición de checkpoints, no las búsquedas. Los pilotos de P13-T08e lo volverán a medir.
