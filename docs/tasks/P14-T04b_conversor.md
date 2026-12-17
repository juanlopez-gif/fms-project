# P14-T04b — Conversor Bilge-Ulusoy (D-06) y 40 instancias externas de perfil fleet

- **Tipo / riesgo:** FEATURE / HIGH. Base: `main` en `1c9f39152d0eac6292cbdd61fa802c2479714792`.
- **ADR:** `docs/decisions/D-06-benchmark-externo.md` (no se ha modificado: el dock L/U único es aceptado).
- **Invariante:** INV-013 (D-05) se cumple en las 40 instancias; ningún validador, esquema, modelo ni CLI
  ha cambiado.

## Qué se ha hecho

1. `src/fms/experiments/bilge_ulusoy.py`: `python -m fms.experiments.bilge_ulusoy --source ZIP --out DIR`
   (dos opciones). Lee el zip entero en memoria, calcula su SHA-256 y, si no es el registrado en D-06,
   sale con código 2 y un mensaje con `sha256` **antes** de crear `DIR`. Analiza las 40 instancias
   (`EX<j><l>.txt`, CRLF) y los 40 `*_Cplex_Result.txt` (`* Makespan :`, `* Status :`); falla si una línea
   de transporte no es `1 2 1 2`, si la matriz no es 5×5 o si no hay 4 máquinas y 2 robots. Solo escribe
   cuando las 41 salidas están construidas.
2. Salida determinista: 40 `EX<j><l>.json` en JSON compacto de una línea
   (`json.dumps(..., ensure_ascii=True, separators=(',', ':')) + '\n'`) y `MANIFEST.json`
   (`indent=1`, `ensure_ascii=True`), orden fijo, sin fechas, rutas absolutas ni hostname.
3. `instances/external/bilge_ulusoy/`: los 41 ficheros generados sobre el zip verificado, más un
   `README.md` escrito a mano (citas, licencia no declarada, regeneración y aviso sobre
   `reference_makespan`).
4. `tests/integration/test_bilge_ulusoy_instances.py` (nuevo, 46 tests) y la aserción de recuento de
   `tests/unit/test_arm_separation.py` (`(64, 25)` → `(104, 25)`: las 40 instancias nuevas cargan y
   cumplen; `MANIFEST.json` no carga como instancia).

## Decisiones

- **Dock L/U único (`LU`).** `layout.source_dock_id == layout.sink_dock_id == "LU"`. El esquema lo acepta
  (`load_instance` y `fms validate-instance` sin error), el modelo fleet construye y resuelve EX11 y
  `fms verify` da el plan por válido (`valid: true`, sin violaciones). Por eso no se usa la variante de dos
  docks y **D-06 no se enmienda** (R4).
- **Viajes del mismo dock.** Además de las 20 entradas a≠b por vehículo y modo (= matriz[a][b], fila =
  origen), se escribe la entrada a→a con duración 0 para los 5 docks (posiciones coincidentes exigen 0 en
  el esquema). El modelo fleet la necesita: una misión que termina en el sumidero `LU` y la siguiente que
  carga en el origen `LU`, o dos misiones consecutivas en el mismo dock de máquina, buscan el viaje vacío
  `LU→LU` / `Dk→Dk`. El oráculo ignora esas entradas (a = b con el mismo id).
- **Plazas de los AGV y vuelta a la plaza.** `V1`/`V2` empiezan en `P1` (3, 0) y `P2` (5, 0), junto a L/U,
  con `initial_location_ref` a su plaza (D-06). Viaje vacío plaza→dock b = matriz[L/U][b] + 0,01 (D-06).
  Se añade también `terminal_parking_id` = su plaza y el viaje vacío dock a→plaza = matriz[a][L/U] + 0,01:
  sin plaza terminal el modelo fleet deja cada vehículo en el dock de su última misión hasta el horizonte,
  y con un único dock `LU` de capacidad 1 eso impide que los dos vehículos terminen entregando en L/U (solo
  uno podría trabajar). La vuelta a la plaza ocurre después de la última entrega y no cambia el objetivo
  `sink_makespan`; sí entra en el objetivo secundario de movimiento. D-06 no menciona la plaza terminal:
  se registra como hallazgo para que el ADR lo recoja (no era una edición permitida en esta tarea).
- **Geometría.** La de D-06 con un ajuste obligado: D-06 pone `layout.source` en (−1, 2), fuera del
  `layout` (el esquema exige 0 ≤ x ≤ width). Se usa `source` = (0, 3) (lugar de la «máquina» de la
  estación L/U) y `sink` = (1, 2) (lugar del buffer OUT). Máquina k en (20k, 3), dock `Dk` en (20k, 0),
  buffer IN en (20k − 1, 2), OUT en (20k + 1, 2), brazo `A_Mk` en (20k, 1,5) con reach 2; `A_LU` en
  (0, 1,5), reach 2, `serves_source` y `serves_sink`. Todos los puntos servidos están a ≤ 1,5 del brazo y
  la distancia mínima entre brazos es 20 ≥ 2 + 2 + 1e-8. La geometría no fija ningún tiempo en el perfil
  fleet. También se registra como hallazgo (corrección de D-06).
- **Otros parámetros.** `seconds_per_tick` = 0,01, `rounding` `ceil`; duraciones de proceso y viaje = el
  entero publicado (segundos); `service_duration` de los brazos = 0,01 (1 tick); buffers de capacidad =
  número de trabajos; `horizon` = exactamente la cota serial de R5
  (100·(Σp + 2·(ops + trabajos)·T_max) + 6·(ops + trabajos) + 100; EX11 = 61 008);
  `solver_config` = 60 s, 8 workers, semilla 0 (el perfil fleet hace dos pasadas lexicográficas de hasta
  60 s cada una).

## Comandos

```sh
Z=/home/isecapstone/fms_agent_runs/tasks/P14-T04b/source/JSPT.zip   # fuera del repositorio
sha256sum $Z   # 2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0
PYTHONPATH=src ~/fms_venv/bin/python -m fms.experiments.bilge_ulusoy --source $Z --out instances/external/bilge_ulusoy
for f in instances/external/bilge_ulusoy/EX*.json; do PYTHONPATH=src ~/fms_venv/bin/python -m fms.cli validate-instance --instance $f; done
~/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T04b/check_t04b.py
FMS_JSPT_ZIP=$Z ~/fms_prompts/fms/tools/run_suite.sh tests/integration/test_bilge_ulusoy_instances.py tests/unit/test_arm_separation.py -q -p no:cacheprovider -rs
~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider
```

Todo se ejecutó en un worktree temporal sin `state/`.

## Resultados

- **SHA-256 del zip:** `2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0` (el de D-06).
- **validate-instance:** las 40 instancias salen con código 0, `"valid": true` y
  `"arm_separation": "PASS"`.
- **Oráculo:** `ORACLE PASS (40 instances faithful to JSPT.zip, manifest, deterministic converter, sha256
  rejection, validate-instance + arm_separation PASS)`.
- **Tests del conversor con el zip real** (`FMS_JSPT_ZIP`): todos pasan, ningún skip. Sin la variable, el
  test (d) hace skip explícito con su motivo.

### Prueba de humo EX11 (R11; sin comparar todavía, eso es P14-T04c)

`fms solve --profile fleet --instance instances/external/bilge_ulusoy/EX11.json` (OR-Tools 9.15.6755):

| Campo | Valor |
|---|---|
| exit | 0 |
| status | FEASIBLE |
| objective (`sink_makespan`, ticks) | 11 622 |
| best_bound (cota del propio CP-SAT, ticks) | 8 829 |
| runtime (s) | 85,29 (dos pasadas: makespan FEASIBLE con límite de 60 s; movimiento OPTIMAL) |
| validation_report.valid | true |
| C_proc (fin del último PROCESS / 100) | 106,19 |
| `fms verify` | exit 0, `valid: true`, 0 violaciones |

## Amenazas a la validez

- **Transcripción no contrastada.** Los datos proceden de la transcripción digital de Oussama, Gayon y
  Lacomme (2025); **no se han contrastado** con las tablas del artículo de 1995 (no hay acceso al
  artículo en esta tarea). Un error de transcripción cambiaría las instancias sin aviso. La amenaza se
  declara y debe repetirse en los resultados de P14-T04c/P14-T05.
- Parámetros añadidos por el conversor (tick de 0,01, pasos de brazo de 1 tick, plazas inicial y
  terminal, capacidad de buffers, geometría): son elecciones razonables, otras cambiarían los valores en
  algunos ticks.
- `reference_makespan` no es cota ni comparable directamente (modelo distinto, fin del último proceso).

## Suite completa

`~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` (sin `FMS_JSPT_ZIP`): salida real
`1995 passed, 1 skipped in 1504.11s (0:25:04)`, exit 0. El único skip es el test (d), que exige el zip
real (con `FMS_JSPT_ZIP` pasa sin skips).

SUITE COMPLETA: 1995 passed, 0 failed
