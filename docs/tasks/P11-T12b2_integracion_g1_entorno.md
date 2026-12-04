# P11-T12b2 — Integración de G1 con ~/fms_venv sincronizado

- **Tipo / riesgo:** BUGFIX / CRITICAL. Contrato: `~/fms_agent_runs/tasks/P11-T12b2/contract.v1.json`.
- **Rama:** `task/P11-T12b2-integrar-g1-venv` = `4cce3b8` (merge de G1 construido en P11-T12b, padres
  `6681d18` y `0335d82`, sin modificar) + este único commit de informe/resultados.
- **Resultados:** `results/p11_t12b2/{venv,suite,gate,oracle}.json`.

## 1. Por qué abortó P11-T12b

P11-T12b construyó el merge `4cce3b8` y lo verificó con un venv nuevo (1280/0/0/0), pero su contrato exigía
a la vez que el comando de integración del controlador (`~/fms_venv/bin/python -m pytest`) pasara y que
`~/fms_venv` no se tocara. `~/fms_venv` tenía instalado (no editable) un `fms` anterior a G1
(`fms-research @ file:///tmp/...`) y el lock antiguo (ortools 9.14.6206, pytest 8.3.5, protobuf 6.31.1,
setuptools 70.2.0, sin pygments). Los tests de subproceso de `tests/integration/test_audit_publication.py`
ejecutan `sys.executable -m fms.cli` sin PYTHONPATH, es decir, el `fms` **instalado**, no el `src/` del árbol:
3 failed. Era un defecto del contrato, no del merge.

## 2. Comandos (cwd entre paréntesis; `$D` = temporal propio `/tmp/p11t12b2.XXXX`, ya borrado)

1. (`~/fms_canonical`) `git switch -c task/P11-T12b2-integrar-g1-venv 4cce3b8`.
2. `git clone -q --no-local ~/fms_canonical $D/t; git -C $D/t checkout -q --detach 4cce3b8` (sin `state/`).
3. ANTES (`$D/t`): `~/fms_venv/bin/pip freeze --all` (sha256 `72ca15f9…03bf`) y
   `env -u PYTHONPATH ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_audit_publication.py`
   → `3 failed`.
4. Venv nuevo: `python3 -m venv $D/venv; $D/venv/bin/pip install --require-hashes -r $D/t/requirements.lock;
   $D/venv/bin/pip install --no-deps -e $D/t`; (`$D/t`) `$D/venv/bin/python -m pytest -q -p no:cacheprovider -rs`.
5. `pgrep` sin otras sesiones sobre `~/fms_venv` (AGENTS.md §11, regenerables). Sincronización en sitio:
   `~/fms_venv/bin/pip install --require-hashes -r $D/t/requirements.lock`; clon aparte `$D/inst` de `4cce3b8`
   y `~/fms_venv/bin/pip install --no-deps --force-reinstall --no-build-isolation $D/inst` (no editable; no
   deja `build/` ni `*.egg-info` en el repositorio); `~/fms_venv/bin/pip check`. DESPUÉS: freeze sha256
   `37e29f56…687e`.
6. (`$D/t`) comando del controlador
   `test -x "$HOME/fms_venv/bin/python" && "$HOME/fms_venv/bin/python" -m pytest -q -p no:cacheprovider`.
7. (`$D/t`) `PYTHONPATH=$D/t/src ~/fms_venv/bin/python ~/fms_canonical/tools/audit/p11_t12a/gate_check.py
   --tree $D/t --label P11-T12b2 --out $D/gate.json` y el análogo con `oracle_check.py`.

## 3. Resultados

| Medida | Resultado |
|---|---|
| Suite, venv nuevo desde el lock (ortools 9.15.6755, pytest 9.2.0, fms de `$D/t/src`) | 1280 passed, 0 failed, 0 errors, 0 skipped |
| Paquetes de `~/fms_venv` frente a los 28 pines del lock | 0 diferencias (comprobador de AC6, exit 0) |
| `fms` de `~/fms_venv` | no editable, `~/fms_venv/lib/python3.12/site-packages/fms`; `pip check` OK |
| `diff -rq -x __pycache__` instalado vs `src/fms` | solo `_build_manifest.json` (ver §5) |
| `build_snapshot()` instalado vs `snapshot($D/t)` | iguales (`3e7900a4…e3ae`), 105 módulos |
| Comando del controlador con `~/fms_venv` | exit 0, `1280 passed` |
| `test_audit_publication.py` con `~/fms_venv`, sin PYTHONPATH | ANTES `3 failed` → DESPUÉS `3 passed` |
| `test_service_yaw_uses_declared_orientation_tolerance` | `2 passed` |
| Puerta (`gate_check.py`, ~/fms_venv) | EQUIVALENT: control ACCEPTED, M1–M12 REJECTED (M10 incluido), M13 ACCEPTED, en ambos modos; 0 diferencias con c56bc8b y con `results/p11_t12b/gate.json` |
| Oráculo (`oracle_check.py`, ~/fms_venv, OR-Tools 9.15.6755) | 5e-11 → (13,5) OPTIMAL, replay executable=true; 5e-10 → (14,6) executable=true; igual a `oracle_g1.json` y a `results/p11_t12b/oracle.json` |

## 4. Oráculo

Los valores esperados (13,5)/(14,6) no se cambian aquí. Cita de justificación (AGENTS.md §8):
**P11-T12 ORACLE JUSTIFIED** (`results/p11_t12/oracle.json`; `tools/audit/p11_t12/standalone_enum.py` sin
importar fms; derivación a mano; replay del árbol antiguo); commit `8daad86` (12,4)→(13,5). Con `~/fms_venv`
sincronizado el oráculo coincide fila a fila con `results/p11_t12a/oracle_g1.json`.

## 5. Discrepancia con el término `diff -rq` de AC6

`setup.py` (`BuildWithIdentity`) escribe `fms/_build_manifest.json` en **toda** instalación no editable: es
la identidad de build que exige `fms.orchestration.snapshot.build_snapshot()` y que queda autenticada en el
RECORD del wheel. No existe en `src/fms`, por lo que `diff -rq -x __pycache__ <instalado> $D/t/src/fms` sale 1
aunque todos los módulos sean idénticos (`diff -rq -x __pycache__ -x _build_manifest.json` sale 0 y la
identidad del manifiesto coincide con `snapshot()` del árbol). El término literal de AC6 no puede cumplirse
con la instalación no editable que el propio contrato exige; queda señalado al Decisor.

## 6. Regla operativa resultante

Los tests de subproceso ejecutan el `fms` instalado en `~/fms_venv`, no `src/`. Por tanto, **tras cualquier
cambio de `src/` o de `requirements.lock` hay que reinstalar en `~/fms_venv`** (lock con `--require-hashes` y
`fms` no editable desde un clon limpio) **antes de ejecutar la suite**, o el comando de integración del
controlador mide un código distinto del árbol.
