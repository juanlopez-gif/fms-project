# P11-T12 — Verificación de la candidata 851f0d1

Tarea SCIENTIFIC, riesgo CRITICAL. Contrato `P11-T12` v1. Solo informa; no fusiona ni corrige nada.
Evidencia: `results/p11_t12/*.json`, reproducible con `tools/audit/p11_t12/run_all.sh <repo> --write-results`.

## Veredictos

| Punto | Veredicto | Evidencia |
|---|---|---|
| SUITE | **PASS** | `results/p11_t12/suite.json`: 1314 passed, 0 failed, 0 errors, 0 skipped, exit 0, sin `state/` |
| ORACLE | **JUSTIFIED** | `results/p11_t12/oracle.json`: `checks` todos `true`; `semantic_change` |
| GATE | **NOT_EQUIVALENT** | `results/p11_t12/gate.json`: M10 rechazada por c56bc8b y aceptada por 851f0d1 |
| DEMOS | registrada (no condiciona) | `results/p11_t12/demo_baseline.json` |

VEREDICTO GLOBAL: FAIL

Regla AC7: PASS ⇔ SUITE PASS ∧ ORACLE JUSTIFIED ∧ GATE EQUIVALENT. GATE es NOT_EQUIVALENT, así que
el veredicto es FAIL y se aplica D-01 §1.3 (fusión por grupos independientes, más abajo).

## Entorno

| Árbol | Python | OR-Tools | sha256 de `requirements.lock` | Intérprete | `fms.__file__` |
|---|---|---|---|---|---|
| ff8f5dd | 3.12.3 | 9.14.6206 | `0781b247…0e95` | `~/fms_venv` + `PYTHONPATH=<clon>/src` | `src/fms/__init__.py` (del clon) |
| c56bc8b | 3.12.3 | 9.14.6206 | `0781b247…0e95` | `~/fms_venv` + `PYTHONPATH=<clon>/src` | `src/fms/__init__.py` (del clon) |
| 851f0d1 | 3.12.3 | 9.15.6755 | `52d1a2ba…4efb` | venv temporal desde el lock, `--require-hashes` | `src/fms/__init__.py` (del clon) |

Salida de `pip install --require-hashes -r requirements.lock` (851f0d1, 28 hashes), exit 0:

```
Successfully installed absl-py-2.5.1 annotated-types-0.8.0 contourpy-1.4.0 cycler-0.12.1 fonttools-4.69.1 immutabledict-4.3.1 iniconfig-2.3.1 kiwisolver-1.5.1 matplotlib-3.11.2 numpy-2.5.5 ortools-9.15.6755 packaging-26.4 pandas-3.1.1 pillow-13.0.0 pluggy-1.7.0 protobuf-6.33.6 pydantic-2.11.7 pydantic-core-2.33.2 pygments-2.21.0 pyparsing-3.3.3 pytest-9.2.0 python-dateutil-4.0.0 pyyaml-6.0.2 setuptools-84.2.1 typing-extensions-4.16.0 typing-inspection-0.4.5 tzdata-2026.6 wheel-0.46.3
```

Después: `pip install --no-deps -e <clon 851f0d1>`. `~/fms_venv` no se tocó (sigue en 9.14.6206). Cada
script comprueba que `fms` se importa desde el clon que corresponde; las rutas están en
`results/p11_t12/environment.json`.

## Punto 1 — SUITE (PASS)

`cd $D/cand && $D/venv915/bin/python -m pytest -q -p no:cacheprovider -rs` →
`1314 passed in 295.78s`, exit 0. Sin skips. No se creó `$D/cand/state`. Otras dos ejecuciones en
temporales distintos (una manual y la primera de `run_all.sh`) dieron también 1314 passed.

## Punto 2 — ORÁCULO (JUSTIFIED)

Instancia: `tiny()` (`instances/tiny/p6_joint.json`) del árbol, con `motion=differential`,
`turn_seconds=1.0`, y `source_dock` con `yaw=required_yaw` y `yaw_tolerance=0.0`. El grafo finito es
geométricamente idéntico en los tres árboles: los nodos, posiciones y aristas coinciden y solo cambia
`cache_key`.

| Árbol | yaw | Método | Estado | (objective, movement) | Replay `verify_bundle` |
|---|---|---|---|---|---|
| ff8f5dd | 5e-11 | enum del árbol | OPTIMAL | (12, 4) | — |
| ff8f5dd | 5e-11 | solve (spatial-reference) | OPTIMAL | (12, 4) | **no ejecutable: SERVICE_YAW** |
| ff8f5dd | 5e-10 | enum del árbol | OPTIMAL | (14, 6) | — |
| ff8f5dd | 5e-10 | solve | OPTIMAL | (14, 6) | **no ejecutable: SERVICE_YAW** |
| c56bc8b | 5e-11 | enum / solve | OPTIMAL | (12, 4) / (12, 4) | solve: no ejecutable, SERVICE_YAW |
| c56bc8b | 5e-10 | enum / solve | OPTIMAL | (14, 6) / (14, 6) | solve: no ejecutable, SERVICE_YAW |
| 851f0d1 | 5e-11 | enum / solve | OPTIMAL | (13, 5) / (13, 5) | ejecutable |
| 851f0d1 | 5e-10 | enum / solve | OPTIMAL | (14, 6) / (14, 6) | ejecutable |
| propio, semántica ff8f5dd | 5e-11 / 5e-10 | `standalone_enum.py` | OPTIMAL | (12, 4) / (14, 6) | — |
| propio, semántica 851f0d1 | 5e-11 / 5e-10 | `standalone_enum.py` | OPTIMAL | (13, 5) / (14, 6) | — |

El enumerador propio no importa `fms` (`grep -E '^(from|import) fms\.(routing|validation)'` no devuelve
nada). Lee la instancia y el grafo serializados e implementa por separado ambas semánticas. Se
contrastó así:

- Con la semántica de ff8f5dd reproduce el enumerador de ff8f5dd en los dos `yaw`.
- Con la instancia tiny holonómica sin `yaw` da (12, 4), el óptimo calculado a mano de
  `test_joint_hand_calculated_optimum_and_multitick_transit`.
- Con horizonte 11 da INFEASIBLE, como `test_horizon_proof_differs_from_budget_exhaustion`.

`required_yaw=5e-10` da (14, 6) en todos los árboles y métodos, como pedía el caso adversario.

### Cambio semántico (git diff ff8f5dd 851f0d1)

- **Regla antigua.**
  - `ff8f5dd:src/fms/validation/spacetime_enumeration.py:210` y
    `ff8f5dd:src/fms/routing/spacetime_model.py:136,176`: un dock o parking con `yaw` acepta un rumbo `h`
    si `|Δ(h,yaw)| ≤ yaw_tolerance + 1e-10`, es decir, con 1e-10 rad de holgura sobre la tolerancia
    declarada.
  - Los rumbos se canonicalizan en coma flotante: `ff8f5dd:…/spacetime_enumeration.py:128-129` y
    `…/spacetime_model.py:35-36`.
  - Un giro solo existe si `|Δ| > 1e-10`: `…/spacetime_enumeration.py:156` y `…/spacetime_model.py:63`.
  - `ff8f5dd:docs/math/p6-spacetime.md:77` documentaba esa comparación con 1e-10 como convención del
    modelo.
- **Regla nueva.**
  - `851f0d1:src/fms/validation/spacetime_enumeration.py:224` y
    `851f0d1:src/fms/routing/spacetime_model.py:196` usan `within_yaw_tolerance`
    (`851f0d1:src/fms/validation/yaw.py:46-74`): comparación exacta módulo el periodo real, sin
    holgura. Con tolerancia 0 exige el mismo rumbo representado.
  - Los rumbos representados no se tocan: `…/spacetime_enumeration.py:135-136` y
    `…/spacetime_model.py:48`.
  - Hay giro entre cualquier par de rumbos distintos, de al menos 1 tick: `…:169` y `…:91`.
  - El movimiento diferencial conserva la tolerancia direccional de 1e-10 rad: `…:174` y `…:101`.
  - Lo documenta `851f0d1:docs/math/p6-spacetime.md:76-81`: "Dock and parking service use the declared
    angular tolerance, including exact zero".
- **Justificación (JUSTIFIED).**
  - Especificación declarada: `Dock.yaw_tolerance` (`src/fms/domain/schemas.py:147`) es la tolerancia
    angular del servicio. Con `yaw_tolerance=0` el rumbo inicial 0 no sirve el dock con `yaw=5e-11`.
  - Derivación a mano con la regla nueva:
    - t0–1: TURN 0→5e-11 (1 tick, movimiento).
    - t1–2: C_source.
    - t2–4: MOVE a dock_M0 (2 ticks). Está permitido sin girar de vuelta porque
      |5e-11| ≤ 1e-10 de tolerancia direccional.
    - t4–5 D, t5–6 L, t6–8 PROCESS, t8–9 U, t9–10 C.
    - t10–12: MOVE a la salida (2 ticks).
    - t12–13: D_sink.
    - Resultado: Cmax = 13 y movimiento = 1 + 2 + 2 = 5.
  - Con la regla antigua la holgura acepta el rumbo 0, el giro desaparece y sale (12, 4).
  - Con 5e-10 hay que girar a la ida y a la vuelta con las dos reglas: (14, 6).
  - Evidencia independiente de la implementación de la candidata:
    1. El enumerador propio da (13, 5) con la regla nueva.
    2. El **validador de replay independiente de ff8f5dd** (`ff8f5dd:src/fms/validation/spatial.py:322`,
       `|angle(start_yaw − dock.yaw)| > dock.yaw_tolerance` → `SERVICE_YAW`) rechaza el plan (12, 4)
       del propio ff8f5dd. El óptimo antiguo dependía de una pose que el validador del mismo árbol
       considera inválida.

    El plan (14, 6) de ff8f5dd también falla el replay. La canonicalización en coma flotante convierte
    5e-10 en 5.000000413701855e-10, que no es exacto con tolerancia 0. Es el segundo efecto de la regla
    antigua que corrige "represented headings unchanged".

## Punto 3 — PUERTA DE ACEPTACIÓN (NOT_EQUIVALENT)

Partida común: `gate_check.py` genera una campaña de portabilidad real con
`fms.simulation.portability.compare` del árbol. Usa `experiments/portability.json` del árbol, semilla 13
como el fixture `package`, 2 perfiles × 3 escenarios = 6 filas: 3 FEASIBLE y 3 SAFE_STOP_FAILED, en los
dos árboles.

Por qué no se usa el fixture tal cual: el informe de portabilidad del fixture `package` de c56bc8b no
tiene `status`, `config` ni filas negativas, así que la puerta de c56bc8b lo rechazaría aunque no
estuviera manipulado. Por eso el control se genera con el generador de producción de cada árbol.

Llamada: `_validate_portability(Supervisor(root), {}, manifest, version)` en dos modos:

- **contrato**: `receipt_ids=[]`, exactamente lo que pide el contrato.
- **recibo**: `_receipt` sustituido por un recibo con `argv` de `portability` y `output_artifacts`
  ligados a los bytes actuales del informe. Este modo aísla las comprobaciones de contenido del libro
  de recibos, que es código común.

| Caso | Manipulación | c56bc8b (contrato / recibo) | 851f0d1 contrato | 851f0d1 recibo | Mensaje en 851f0d1 (recibo) |
|---|---|---|---|---|---|
| control | sin manipular | ACCEPTED / ACCEPTED | **REJECTED** (falta recibo) | ACCEPTED | — |
| M1 | status ≠ COMPLETED | REJECTED / REJECTED | REJECTED | REJECTED | coverage or campaign verdict differs |
| M2 | hardware_validated=true | REJECTED / REJECTED | REJECTED | REJECTED | must explicitly remain simulated |
| M3 | simulated=false | REJECTED / REJECTED | REJECTED | REJECTED | must explicitly remain simulated |
| M4 | fila eliminada | REJECTED / REJECTED | REJECTED | REJECTED | coverage or campaign verdict differs |
| M5 | fila duplicada | REJECTED / REJECTED | REJECTED | REJECTED | duplicate portability attempt |
| M6 | instance_hash alterado | REJECTED / REJECTED | REJECTED | REJECTED | instance identity differs |
| M7 | plan del bundle alterado (PROCESS −1 tick, hashes recalculados) | REJECTED / REJECTED | REJECTED | REJECTED | cannot be independently reproduced |
| M8 | code_snapshot distinto | REJECTED / REJECTED | REJECTED | REJECTED | another build or physical scenario |
| M9 | negativa con costes | REJECTED / REJECTED | REJECTED | REJECTED | cannot have numerical success costs |
| **M10** | **negativa sin diagnostics (fila y recibo)** | **REJECTED / REJECTED** ("negative portability has no reason") | REJECTED (solo por falta de recibo) | **ACCEPTED** | — |
| M11 | un solo perfil | REJECTED / REJECTED | REJECTED | REJECTED | PortabilityConfig: profiles ≥ 2 |
| M12 | sin negativas genuinas | REJECTED / REJECTED | REJECTED | REJECTED | genuine incompatible geometry required |
| M13 | evidencia modificada in situ tras el informe (metrics.makespan+1) | ACCEPTED / ACCEPTED | REJECTED | REJECTED | metrics differ from the verified execution |

Lectura:

- En modo contrato la candidata rechaza también el control: exige un recibo de comando que ligue el
  informe y `receipt_ids=[]` no lo aporta. Ese modo no discrimina en 851f0d1. Todos sus rechazos de
  contenido, salvo M10, M12 y el control, saltan antes de la comprobación de recibo.
- En modo recibo, **M10 la rechaza c56bc8b y la acepta 851f0d1**. La puerta nueva, que delega en
  `fms.experiments.report._portability`, ya no exige que una fila negativa tenga un motivo
  (`diagnostics` no vacío). Solo exige que coincidan los diagnostics de la fila y del recibo.
  Según AC5 esto da **NOT_EQUIVALENT**.
- M13 es más estricta en la candidata, lo que no rompe la equivalencia. c56bc8b acepta una evidencia
  modificada tras el informe si la modificación no toca el bundle, porque no comprueba
  hashes ni métricas.

Ninguna manipulación quedó NOT_CONSTRUCTIBLE. No se creó `state/` en ninguna raíz temporal.

## Punto 4 — LÍNEA BASE DE DEMOS (851f0d1, OR-Tools 9.15.6755)

Se usa una copia limpia de 851f0d1 sin `state/`, con `fms solve` sin `--profile`, es decir, `auto` →
`default_solver_profile: spatial-decomposed`. `solver_config`: `max_time_seconds 30`, `workers 1`,
`random_seed 0`. Horizonte 2000.

| Demo | hash de instancia | status | Cmax | movement | `spatial_report.executable` | `fms verify` | exit (validate/solve/verify) | 2 repeticiones | pared (s) |
|---|---|---|---|---|---|---|---|---|---|
| cell | `766cef54…68b3` | FEASIBLE | 483 | 358 | true | valid=true, executable=false (scope FLEET_SPATIAL), 0 violaciones | 0/0/0 | idénticas | 2.3 / 2.3 |
| expanded | `fa20dc83…c6bc` | FEASIBLE | 1163 | 798 | true | valid=true, executable=false (scope FLEET_SPATIAL), 0 violaciones | 0/0/0 | idénticas | 4.5 / 4.6 |

- `profile=FLEET_SPATIAL` y `method=reservation_decomposition`, el baseline serial.
- `best_bound=0.0`: no hay cota útil.
- El estado es FEASIBLE y no se presenta como OPTIMAL.
- `fms verify` sobre `plan.json` devuelve `executable=false` aunque `spatial_report.json` diga
  `executable=true`. Se registra tal cual, como hallazgo nuevo (ver abajo).
- No se crearon `state/` ni libro de presupuesto (`budget_ledgers_found: []`).

## Grupos de commits c56bc8b..851f0d1 para D-01 §1.3

Heurística de primer orden por fichero: un commit "depende" de 8daad86 o de 3ca5854 si es posterior a
él y toca alguno de sus ficheros. No se ha comprobado la dependencia línea a línea; la tarea de
fusión debe confirmarla con cherry-pick de prueba.

| # | commit | asunto | ficheros | dependencia (heurística por fichero) |
|---|---|---|---|---|
| 1 | `4e1820b` | Recover supervisor evidence and index durable solver charges | `docs/decisions/0015-supervisor-recovery.md`, `src/fms/orchestration/backend.py`, `src/fms/orchestration/codex_backend.py`, `src/fms/orchestration/lease_index.py`, `src/fms/orchestration/provider_io.py`, `src/fms/orchestration/runtime_cycle.py` … (+5) | INDEPENDIENTE |
| 2 | `674cdf3` | Add scoped product proposals and supervisor-owned check receipts | `src/fms/orchestration/product_tasks.py` | INDEPENDIENTE |
| 3 | `6a000e1` | Journal scoped publications and authenticate product task preparation | `src/fms/orchestration/product_tasks.py` | INDEPENDIENTE |
| 4 | `6ebe208` | Verify installed builds, seal reviews and gate resumable local releases | `.github/workflows/ci.yml`, `README.md`, `docs/backlog.yaml`, `pyproject.toml`, `requirements.lock`, `setup.py` … (+26) | INDEPENDIENTE |
| 5 | `8daad86` | Validate spatial poses and input documents, enforce comparable units and budgete | `docs/math/p6-spacetime.md`, `docs/math/p7-layout.md`, `src/fms/cli.py`, `src/fms/domain/schemas.py`, `src/fms/domain/structured_input.py`, `src/fms/experiments/config.py` … (+9) | ES 8daad86 |
| 6 | `04d314d` | Expose scoped task execution and protect supervisor-owned checks | `src/fms/orchestration/product_tasks.py` | INDEPENDIENTE |
| 7 | `5048c09` | Validate retained custody, isolate run outputs and recover confirmed physical ex | `src/fms/cli.py`, `src/fms/domain/observed_state.py`, `src/fms/experiments/local.py`, `src/fms/orchestration/publication.py`, `src/fms/orchestration/state.py`, `src/fms/scheduling/replan.py` … (+9) | toca ficheros de 8daad86: src/fms/cli.py |
| 8 | `e4d4c87` | Protect claimed evidence on visualization and recheck every published bundle | `src/fms/cli.py`, `src/fms/simulation/portability.py`, `tests/integration/test_audit_publication.py` | toca ficheros de 8daad86: src/fms/cli.py |
| 9 | `789ffe8` | Preserve immutable event limits when restoring a mid-action checkpoint | `src/fms/experiments/local.py`, `src/fms/scheduling/replan.py`, `src/fms/simulation/controller.py`, `src/fms/simulation/engine.py`, `src/fms/simulation/policies.py`, `tests/integration/test_audit_simulation.py` | INDEPENDIENTE |
| 10 | `00d7d14` | Check product authorization and recovery of isolated multi-file changes | `tests/orchestration/test_product_tasks.py` | INDEPENDIENTE |
| 11 | `3eabf18` | Retain small open reservations after large lease settlements | `src/fms/orchestration/lease_index.py`, `tests/orchestration/test_durable_audit.py` | INDEPENDIENTE |
| 12 | `26781b9` | Match the source snapshot order for nested release preconditions | `src/fms/orchestration/integration.py`, `tests/orchestration/test_integration_gate.py` | INDEPENDIENTE |
| 13 | `932e9fd` | Align the acceptance deadline with the invocation budget gate | `src/fms/orchestration/acceptance.py`, `tests/orchestration/test_durable_audit.py` | INDEPENDIENTE |
| 14 | `5e7c616` | Recover the historical verdict time from its acceptance event | `docs/decisions/0015-supervisor-recovery.md`, `src/fms/orchestration/state.py`, `src/fms/orchestration/supervisor.py`, `tests/orchestration/test_durable_audit.py` | INDEPENDIENTE |
| 15 | `f694daf` | Recover pending product publications before reserving an invocation | `src/fms/orchestration/product_tasks.py`, `tests/orchestration/test_product_tasks.py` | INDEPENDIENTE |
| 16 | `97cb83a` | Recheck current approval documents against their sealed originals before publica | `src/fms/orchestration/integration.py`, `tests/orchestration/test_integration_gate.py` | INDEPENDIENTE |
| 17 | `8e4c11e` | Read fixture paths independently of cwd and reject malformed explicit graphs coh | `src/fms/routing/spacetime_model.py`, `tests/integration/test_decomposed_pipeline.py`, `tests/unit/test_reservation_decomposition.py`, `tests/unit/test_scientific_report.py`, `tests/unit/test_spatial_movement_metrics.py` | toca ficheros de 8daad86: src/fms/routing/spacetime_model.py |
| 18 | `8e6b454` | Bind campaign evidence, certify every portability case and isolate physical park | `experiments/comparison.yaml`, `experiments/comparison_demo.yaml`, `experiments/portability.json`, `src/fms/experiments/analysis.py`, `src/fms/experiments/baselines.py`, `src/fms/experiments/campaign.py` … (+3) | INDEPENDIENTE |
| 19 | `5e589e0` | Implement installed-wheel portfolio campaign with paired cold runs and validated | `src/fms/experiments/portfolio_campaign.py` | INDEPENDIENTE |
| 20 | `330b32b` | Bind a version-controlled release source to its clean frozen commit | `src/fms/orchestration/integration.py` | INDEPENDIENTE |
| 21 | `9ec14ba` | Verify the installed build identity against wheel RECORD and source modules | `setup.py`, `src/fms/orchestration/snapshot.py`, `tests/orchestration/test_wheel_record.py` | INDEPENDIENTE |
| 22 | `50682ab` | Reproduce historical campaigns, verify physical inputs and cover audit controls | `src/fms/experiments/campaign.py`, `src/fms/experiments/portfolio_campaign.py`, `src/fms/experiments/report.py`, `tests/integration/test_science_audit.py`, `tests/unit/test_scientific_report.py` | INDEPENDIENTE |
| 23 | `7c7b95f` | Revalidate real task prerequisites and role readiness before charging | `docs/decisions/0015-supervisor-recovery.md`, `src/fms/orchestration/supervisor.py`, `tests/orchestration/test_durable_audit.py`, `tests/orchestration/test_supervisor.py` | INDEPENDIENTE |
| 24 | `414337a` | Reject mutable report aliases and ambiguous YAML ordered mappings | `src/fms/domain/structured_input.py`, `src/fms/orchestration/seals.py`, `tests/integration/test_physical_audit.py`, `tests/orchestration/test_integration_gate.py` | toca ficheros de 8daad86: src/fms/domain/structured_input.py, tests/integration/test_physical_audit.py |
| 25 | `4677a25` | Authenticate portability trial seeds, configurations and physical metrics | `src/fms/experiments/report.py`, `tests/unit/test_scientific_report.py` | INDEPENDIENTE |
| 26 | `14eaab4` | Resolve endpoint headings in the route API and unify exact modular turns | `src/fms/cli.py`, `src/fms/routing/pathfinding.py`, `src/fms/validation/yaw.py`, `tests/integration/test_physical_audit.py` | toca ficheros de 8daad86: src/fms/cli.py, src/fms/routing/pathfinding.py, tests/integration/test_physical_audit.py |
| 27 | `5746bd4` | Fingerprint FMS input data without traversing unrelated environments | `README.md`, `src/fms/cli.py`, `src/fms/orchestration/snapshot.py`, `tests/orchestration/test_wheel_record.py` | toca ficheros de 8daad86: src/fms/cli.py |
| 28 | `cd7b76a` | Validate saved final plans, logs, input files and wheel payloads before resuming | `src/fms/experiments/portfolio_campaign.py`, `tests/integration/test_science_audit.py` | INDEPENDIENTE |
| 29 | `d0371bf` | Apply strict structured parsing to operator configurations and CLI evidence | `src/fms/cli.py`, `src/fms/domain/structured_input.py`, `tests/integration/test_physical_audit.py` | toca ficheros de 8daad86: src/fms/cli.py, src/fms/domain/structured_input.py, tests/integration/test_physical_audit.py |
| 30 | `8c1a224` | Anchor live supervisor recovery to the verified journal lineage | `docs/decisions/0015-supervisor-recovery.md`, `src/fms/orchestration/solver_budget.py`, `src/fms/orchestration/state.py`, `src/fms/orchestration/supervisor.py`, `tests/orchestration/test_durable_audit.py` | INDEPENDIENTE |
| 31 | `28e5d85` | Reject duplicate keys in public scientific report inputs | `src/fms/experiments/report.py`, `tests/unit/test_scientific_report.py` | INDEPENDIENTE |
| 32 | `0327b97` | Validate YAML merge sources and conflicting key types | `src/fms/domain/structured_input.py`, `tests/integration/test_physical_audit.py` | toca ficheros de 8daad86: src/fms/domain/structured_input.py, tests/integration/test_physical_audit.py |
| 33 | `ea2772c` | Recover interrupted private seals and validate input identity before publication | `src/fms/cli.py`, `src/fms/orchestration/seals.py`, `tests/orchestration/test_integration_gate.py`, `tests/orchestration/test_wheel_record.py` | toca ficheros de 8daad86: src/fms/cli.py |
| 34 | `c413de7` | Publish sealed files with one directory link and preserve YAML diagnostic locati | `src/fms/domain/structured_input.py`, `src/fms/orchestration/seals.py`, `tests/integration/test_physical_audit.py`, `tests/orchestration/test_integration_gate.py` | toca ficheros de 8daad86: src/fms/domain/structured_input.py, tests/integration/test_physical_audit.py |
| 35 | `1740471` | Enforce the same distinct physical designs and graph evidence when reporting por | `src/fms/experiments/report.py`, `src/fms/simulation/portability.py`, `tests/unit/test_scientific_report.py` | INDEPENDIENTE |
| 36 | `0335d82` | Reject empty explicit fleets, align exhaustive turns and recover malformed numer | `src/fms/orchestration/state.py`, `src/fms/routing/spacetime_model.py`, `src/fms/validation/spacetime_enumeration.py`, `tests/integration/test_physical_audit.py`, `tests/orchestration/test_durable_audit.py` | toca ficheros de 8daad86: src/fms/routing/spacetime_model.py, src/fms/validation/spacetime_enumeration.py, tests/integration/test_physical_audit.py |
| 37 | `3ca5854` | Bind engineering acceptance to the same authenticated campaign and portability e | `src/fms/experiments/report.py`, `src/fms/orchestration/acceptance.py`, `tests/unit/test_scientific_report.py` | ES 3ca5854 |
| 38 | `43161b6` | Keep service headings exact across reserved routes, physical observations and vi | `src/fms/orchestration/acceptance.py`, `src/fms/routing/pathfinding.py`, `src/fms/routing/reservations.py`, `src/fms/simulation/controller.py`, `src/fms/simulation/portability.py`, `src/fms/validation/perturbations.py` … (+4) | toca ficheros de 8daad86: src/fms/routing/pathfinding.py, tests/integration/test_physical_audit.py; toca ficheros de 3ca5854: src/fms/orchestration/acceptance.py |
| 39 | `d79a7c9` | Conserve exact headings in physical certificates and validate explicit graph per | `src/fms/domain/spatial.py`, `src/fms/routing/pathfinding.py`, `src/fms/routing/reservations.py`, `src/fms/routing/spacetime_model.py`, `src/fms/validation/perturbations.py`, `src/fms/validation/spacetime.py` … (+3) | toca ficheros de 8daad86: src/fms/routing/pathfinding.py, src/fms/routing/spacetime_model.py, src/fms/validation/spacetime_enumeration.py, tests/integration/test_physical_audit.py |
| 40 | `5d83202` | Bind dock service and parking to physical turns and verify turn duration in the  | `src/fms/validation/perturbations.py`, `src/fms/validation/spacetime.py`, `src/fms/validation/spatial.py`, `tests/integration/test_physical_audit.py` | toca ficheros de 8daad86: tests/integration/test_physical_audit.py |
| 41 | `b24ed8c` | Bind certified vehicle history, waiting custody and trip cost to replay and reco | `src/fms/orchestration/runtime_cycle.py`, `src/fms/validation/perturbations.py`, `src/fms/validation/spacetime.py`, `src/fms/validation/spatial.py`, `src/fms/validation/trajectory_history.py`, `tests/integration/test_audit_simulation.py` | INDEPENDIENTE |
| 42 | `7eec271` | Recover only witnessed vehicle custody and certify the full controller horizon | `src/fms/validation/controller_history.py`, `src/fms/validation/perturbations.py`, `tests/integration/test_audit_simulation.py` | INDEPENDIENTE |
| 43 | `c790fa9` | Build bounded decimal lattices and authenticate each simulated order before reco | `docs/math/p6-spacetime.md`, `src/fms/domain/spatial.py`, `src/fms/routing/graph.py`, `src/fms/routing/spacetime_model.py`, `src/fms/validation/perturbations.py`, `src/fms/validation/spacetime_enumeration.py` … (+2) | toca ficheros de 8daad86: docs/math/p6-spacetime.md, src/fms/routing/spacetime_model.py, src/fms/validation/spacetime_enumeration.py, tests/integration/test_physical_audit.py |
| 44 | `7143daa` | Reconcile dispatched order history and group equivalent physical scenarios | `docs/math/p8-analysis.md`, `docs/math/p9-perturbations.md`, `src/fms/domain/schemas.py`, `src/fms/experiments/local.py`, `src/fms/experiments/scenarios.py`, `src/fms/layout/candidates.py` … (+6) | toca ficheros de 8daad86: src/fms/domain/schemas.py |
| 45 | `851f0d1` | Keep held-out plant and workload groups disjoint and verify their identities fro | `docs/math/p8-analysis.md`, `src/fms/domain/schemas.py`, `src/fms/experiments/analysis.py`, `src/fms/experiments/campaign.py`, `src/fms/experiments/runner.py`, `src/fms/experiments/scenarios.py` … (+3) | toca ficheros de 8daad86: src/fms/domain/schemas.py |

INDEPENDIENTES (26): 4e1820b 674cdf3 6a000e1 6ebe208 04d314d 789ffe8 00d7d14 3eabf18 26781b9 932e9fd 5e7c616 f694daf 97cb83a 8e6b454 5e589e0 330b32b 9ec14ba 50682ab 7c7b95f 4677a25 cd7b76a 8c1a224 28e5d85 1740471 b24ed8c 7eec271

Notas:

- Los commits anteriores a 3ca5854 que tocan `acceptance.py` o `report.py` (932e9fd, 8e4c11e, 8e6b454,
  50682ab, 4677a25, 28e5d85, 1740471) no dependen de 3ca5854. Al revés: 3ca5854 se apoya en ellos.
- La regla de orientación nueva (ORACLE JUSTIFIED) aparece en 8daad86 y la continúan 14eaab4, 0335d82,
  43161b6, d79a7c9 y 5d83202. Es un grupo que puede fusionarse por sí mismo, porque su oráculo queda
  verificado aquí.
- El grupo que bloquea es 3ca5854, y con él cualquier dependiente (43161b6 toca `report.py`), mientras
  `_portability` no recupere la exigencia de motivo en las filas negativas.

Conflictos previsibles al fusionar con main: `git merge-tree --write-tree --name-only main 851f0d1`,
sin escribir refs:

- `CONFLICT (content)` en `README.md`.
- `CONFLICT (modify/delete)` en `docs/backlog.yaml`: borrado en main, modificado en 851f0d1.
- `src/fms/cli.py` y `tests/unit/test_cli_legacy_frozen.py` (cambios de P11-T11d en main) se fusionan
  sin conflicto textual. Aun así hay que reejecutar sus tests tras la fusión.

## Comandos ejecutados (cwd)

Todos se ejecutaron dentro de `/tmp/p11t12.XXXX` (`mktemp`), sin `state/`. Ninguno se ejecutó en
`~/fms_project`.

| cwd | comando |
|---|---|
| `~/fms_canonical` | `git checkout -b task/P11-T12-verificacion`; `git diff ff8f5dd 851f0d1 -- <5 ficheros>`; `git merge-tree --write-tree --name-only main 851f0d1`; `git log c56bc8b..851f0d1` |
| `$D` | `git clone --no-local ~/fms_canonical $D/<n>` + `git checkout --detach <sha>` (ff8f5dd, c56bc8b, 851f0d1, copia demo) |
| `$D` | `python3 -m venv venv915`; `venv915/bin/pip install --require-hashes -r cand/requirements.lock`; `pip install --no-deps -e cand` |
| `$D/cand` | `$D/venv915/bin/python -m pytest -q -p no:cacheprovider -rs` |
| `$D/old` | `PYTHONPATH=$D/old/src ~/fms_venv/bin/python tools/audit/p11_t12/oracle_check.py --tree $D/old --label ff8f5dd --dump …` |
| `$D/base` | lo mismo para c56bc8b; `gate_check.py --tree $D/base --label c56bc8b` |
| `$D/cand` | `$D/venv915/bin/python oracle_check.py --tree $D/cand --label 851f0d1 --dump …`; `gate_check.py --tree $D/cand --label 851f0d1` |
| (cualquiera) | `python3 -I standalone_enum.py --semantics ff8f5dd|851f0d1 --dump $D/dump/851f0d1` |
| `$D/demowork` | `demo_baseline.py --tree $D/demo …`, que ejecuta en `$D/demo` `python -m fms.cli validate-instance|solve|verify` |
| `~/fms_canonical` | `bash tools/audit/p11_t12/run_all.sh ~/fms_canonical --write-results` (reproducción completa desde cero, ejecutada dos veces, ~6 min 40 s cada una, con resultados idénticos salvo tiempos de pared; borró su temporal) |

Al terminar, `ls -d /tmp/p11t12.*` → 0 y `~/fms_venv` sigue con OR-Tools 9.14.6206.

## Invariantes

- INV-006: no se observa violación en los planes medidos. Los de 851f0d1 pasan el replay espacial;
  los de ff8f5dd y c56bc8b fallan por SERVICE_YAW, no por colisión.
- INV-007: el replay independiente se ha usado como evidencia.
- INV-011: los OPTIMAL solo aparecen en la instancia diminuta, sin reinterpretar; las demos se
  registran como FEASIBLE.

## Hallazgos nuevos (para el Documentador)

1. **P11-T12-NF1 (GATE, 851f0d1):** `_validate_portability` → `report._portability` acepta una fila
   negativa sin `diagnostics` (fila y recibo vacíos); c56bc8b la rechazaba ("negative portability has
   no reason"). Es la causa de NOT_EQUIVALENT y del FAIL.
2. **P11-T12-NF2 (ORACLE, ff8f5dd y c56bc8b, lo desplegado):** los planes OPTIMAL de
   `spatial-reference` para la instancia del test, con yaw 5e-11 y 5e-10, no superan el replay
   independiente del propio árbol (SERVICE_YAW). En c56bc8b los planes del modelo de referencia con
   `yaw_tolerance` pequeña pueden no ser ejecutables. La candidata lo corrige.
3. **P11-T12-NF3 (CLI, 851f0d1):** en las demos, `fms verify --plan plan.json` devuelve
   `executable=false` (scope FLEET_SPATIAL) mientras que `spatial_report.json` del mismo `solve` dice
   `executable=true`. Puede ser solo de alcance, porque `verify` sobre `plan.json` no tiene las
   trayectorias, pero la salida es ambigua y conviene aclararla.
4. **P11-T12-NF4 (GATE, c56bc8b):** la puerta desplegada acepta evidencia modificada después del
   informe (M13) si el cambio no toca el bundle, porque no comprueba hashes ni métricas. La candidata
   lo rechaza.
