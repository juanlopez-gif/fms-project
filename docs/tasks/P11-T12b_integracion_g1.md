# P11-T12b — Integración de G1 (c56bc8b..0335d82) sobre main según D-03

Tipo BUGFIX · riesgo CRITICAL · contrato `contract.v1.json` (sha256 `fccb285f…b48d`).
Rama `task/P11-T12b-integrar-g1`, base `main` = `6681d18`, segundo padre `0335d82`.

**Resultado:** merge correcto; suite en venv nuevo 1280/0/0/0; puerta EQUIVALENT a c56bc8b; oráculo
(13,5)/(14,6) ejecutable, igual que `oracle_g1.json`; test de regresión FALLA en main y PASA en el merge.
**AC6 NO se cumple:** con `~/fms_venv` sin PYTHONPATH, 3 tests nuevos de G1 fallan porque sus subprocesos
importan el `fms` instalado en `~/fms_venv` (anterior a G1), no el del árbol (P11-T11e-NF1). Ver §Suite.

## Comandos y cwd

| cwd | Comando |
|---|---|
| `~/fms_canonical` | `git merge-tree --write-tree --name-only main 0335d82` → conflictos `README.md`, `docs/backlog.yaml` |
| `~/fms_canonical` | `git checkout -b task/P11-T12b-integrar-g1 main`; `git merge --no-ff --no-commit 0335d82` |
| `~/fms_canonical` | `git checkout --ours -- README.md`; `git rm docs/backlog.yaml`; `git commit` |
| — | `D=$(mktemp -d /tmp/p11t12b.XXXX)`; `git clone -q --no-local ~/fms_canonical $D/t`; `git -C $D/t checkout --detach <merge>` |
| — | `python3 -m venv $D/venv`; `$D/venv/bin/pip install --require-hashes -r $D/t/requirements.lock`; `$D/venv/bin/pip install --no-deps -e $D/t` |
| `$D/t` | `$D/venv/bin/python -m pytest -q -p no:cacheprovider -rs` |
| `$D/t` | `~/fms_venv/bin/python -m pytest -q -p no:cacheprovider` |
| `$D/t` | `PYTHONPATH=$D/t/src $D/venv/bin/python ~/fms_canonical/tools/audit/p11_t12a/gate_check.py --tree $D/t --label P11-T12b --out $D/gate.json` |
| `$D/t` | `PYTHONPATH=$D/t/src $D/venv/bin/python ~/fms_canonical/tools/audit/p11_t12a/oracle_check.py --tree $D/t --label P11-T12b --out $D/oracle.json` |
| `$D/m` | clon de main `6681d18` con `tests/unit/test_spacetime_enumeration.py` del merge: `PYTHONPATH=$D/m/src $D/venv/bin/python -m pytest -q -p no:cacheprovider tests/unit/test_spacetime_enumeration.py -k test_service_yaw_uses_declared_orientation_tolerance` |
| `$D/m` | `oracle_check.py --tree $D/m --label main-6681d18` (reproducción) |

Ni `$D/t` ni `$D/m` tienen ni crearon `state/`. `$D` se borró al terminar.

## Salida de pip

`pip install --require-hashes -r requirements.lock` → exit 0 (sha256 del lock
`52d1a2ba4fd7dd590623a3055dd1b6f0c2e285fdf38f455cdc789efc4d5e4efb`). `pip install --no-deps -e $D/t` →
`Successfully built fms-research` / `Successfully installed fms-research-0.1.0`. OR-Tools 9.15.6755,
pytest 9.2.0, `fms.__file__` = `$D/t/src/fms/__init__.py`. `~/fms_venv`: `pip freeze` sha256
`14cdee43…ffeff` antes y después (intacto). Detalle: `results/p11_t12b/environment.json`.

## Conflictos

| Fichero | Tipo | Resolución |
|---|---|---|
| `README.md` | contenido | versión de `main` (`--ours`) |
| `docs/backlog.yaml` | modify/delete | borrado (`git rm`) |

Ningún otro conflicto. `src/fms/cli.py` se fusionó solo y conserva 3 marcas `LEGACY-FROZEN`. 81 ficheros
cambian frente a `main` por el merge; 36 commits sin merge en `main..rama`; `3ca5854` no es ancestro.
`results/p11_t12b/merge.json`.

## Suite (`results/p11_t12b/suite.json`)

| Entorno | OR-Tools | fms importado | passed | failed | errors | skipped |
|---|---|---|---|---|---|---|
| venv nuevo desde el lock (`-rs`) | 9.15.6755 | `$D/t/src` | 1280 | 0 | 0 | 0 |
| `~/fms_venv` (comando del controlador) | 9.14.6206 | instalado en `~/fms_venv` para subprocesos | 1277 | **3** | 0 | 0 |

Fallos con `~/fms_venv` (los tres de `tests/integration/test_audit_publication.py`, fichero nuevo de G1):
`test_interrupt_four_job_actual_and_nominal_then_resume`,
`test_output_isolated_for_failure_timeout_and_competing_writers[replan]` y `[solve]`. Lanzan
`sys.executable -m fms.cli`; en el subproceso no actúa `pythonpath = ["src"]` de pytest y se importa
`~/fms_venv/lib/python3.12/site-packages/fms` (código anterior a G1). Repetidos aislados: 3 failed sin
PYTHONPATH, 3 passed con `PYTHONPATH=$D/t/src`. No se tocaron ni los tests (AC2 exige igualdad byte a byte
con 0335d82) ni `~/fms_venv` (no-objetivo; tarea propuesta P11-T11e2). AC6 queda incumplido.

## Puerta (`results/p11_t12b/gate.json`) — EQUIVALENT

| Caso | c56bc8b contrato/recibo | P11-T12b contrato/recibo |
|---|---|---|
| control | ACCEPTED/ACCEPTED | ACCEPTED/ACCEPTED |
| M1–M12 (incl. M10) | REJECTED/REJECTED | REJECTED/REJECTED |
| M13 | ACCEPTED/ACCEPTED | ACCEPTED/ACCEPTED |

Campaña idéntica a la de G1 en `gate_g1.json` (6 filas, mismos resultados). M13 ACCEPTED sigue siendo
P11-T12-NF4 (fuera de alcance).

## Oráculo (`results/p11_t12b/oracle.json`) — igual a `oracle_g1.json`

| required_yaw | método | estado | (Cmax, movimiento) | executable | replay |
|---|---|---|---|---|---|
| 5e-11 | enum | OPTIMAL (exhaustivo) | (13,5) | — | — |
| 5e-11 | solve | OPTIMAL | (13,5) | true | SPATIOTEMPORAL_VALIDATED |
| 5e-10 | enum | OPTIMAL (exhaustivo) | (14,6) | — | — |
| 5e-10 | solve | OPTIMAL | (14,6) | true | SPATIOTEMPORAL_VALIDATED |

Reproducción en `main` (6681d18): 5e-11 → (12,4) OPTIMAL, executable=false, SPATIAL_INVALID/SERVICE_YAW;
5e-10 → (14,6) OPTIMAL, executable=false, SERVICE_YAW.

### Regresión

`tests/unit/test_spacetime_enumeration.py::test_service_yaw_uses_declared_orientation_tolerance`:
ANTES (src de main + test del merge) exit 1, `2 failed` (`(12, 4) == (13, 5)`, índice 0: 12 != 13);
DESPUÉS (merge) exit 0, `2 passed`.

### Justificación independiente del cambio de oráculo (AGENTS.md §8)

El cambio `(12,4)→(13,5)` de `8daad86` no se acepta porque la implementación lo dé: P11-T12 lo declaró
**ORACLE JUSTIFIED** (`docs/tasks/P11-T12_verificacion_candidata.md`, `results/p11_t12/oracle.json`) con
evidencia independiente: enumerador `tools/audit/p11_t12/standalone_enum.py` que no importa `fms`,
derivación a mano y replay del árbol antiguo, que muestra que el plan (12,4) incumple la tolerancia de
rumbo de servicio declarada (SERVICE_YAW). Esta tarea solo comprueba que el merge reproduce ese oráculo.

## Ids de BACKLOG que G1 dice corregir (pendiente de verificar, para el Documentador)

Ningún mensaje de los 36 commits de G1 cita ids `AI-xx` ni `P-xx` (búsqueda en asunto y cuerpo). La
relación conocida es por contrato/fichero, no por mensaje: P11-T12-NF2 (oráculo no ejecutable, INV-007) y
AI-08 parcial (contabilidad del presupuesto de solver, `solver_budget.py`); **pendiente de verificar**.

## Commit

Un único commit propio: el merge `--no-ff` (padres `6681d18`, `0335d82`). Las pruebas se ejecutaron sobre
ese merge antes de añadirle este informe, `results/p11_t12b/*.json` y la línea de Estado de D-03 (enmienda
del mismo merge); los árboles `src/` y `tests/` probados y finales son idénticos (`merge.json`).
