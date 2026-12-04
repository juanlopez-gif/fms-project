# P11-T12b3 — Identidad de build de ~/fms_venv y recomprobación de G1

Tipo BUGFIX, riesgo CRITICAL. Rama `task/P11-T12b3-integrar-g1-venv` = `8ec1ac0` (merge `4cce3b8` de
P11-T12b + evidencias de P11-T12b2) + un commit con este informe, `results/p11_t12b3/` y la línea 3 de D-03.
No se edita código, tests, herramientas ni configuración: el código es byte a byte el de `4cce3b8`.

## 1. Por qué abortó P11-T12b2

El trabajo de P11-T12b2 (sincronizar `~/fms_venv` con el `requirements.lock` fusionado e instalar `fms`
no editable desde un checkout limpio de `4cce3b8`) se hizo y es correcto. Abortó por un defecto del
contrato: su AC6 exigía a la vez una instalación **no editable** y un `diff -rq -x __pycache__` vacío entre
el `fms` instalado y `src/fms`. Eso es imposible: `setup.py` (clase `BuildWithIdentity`) escribe
`fms/_build_manifest.json` en toda instalación no editable, así que el diff siempre sale 1 con
`Only in ...: _build_manifest.json`.

## 2. AC6 corregido

`~/fms_agent_runs/tasks/P11-T12b3/ac6_check.sh` (sha256
`b17aba59ca9095d4f8baa7c6f270e07f951e9abbe9be29b64cc304717f897aea`, no editado) comprueba:

1. los paquetes de `~/fms_venv`, sin `pip` ni `fms-research`, son exactamente los 28 pines del lock de la rama;
2. `fms.__file__` está bajo `~/fms_venv/lib` (no editable);
3. `diff -rq -x __pycache__ -x _build_manifest.json` entre el `fms` instalado y `src/fms` de la rama sale 0;
4. los sha256 por fichero de `_build_manifest.json` coinciden con los 105 `.py` de `src/fms` de la rama;
5. `build_snapshot()` del `fms` instalado (que autentica el manifiesto contra `RECORD`) ==
   `source_snapshot` del manifiesto == `snapshot()` de un checkout limpio de `4cce3b8`, y `src/`,
   `setup.py`, `pyproject.toml` y `requirements.lock` de la rama son idénticos a `4cce3b8`;
6. `pip check` sin errores.

**`_build_manifest.json` NO se borra ni se edita.** Es la prueba de identidad del build: borrarlo para
que pase un diff sería manipular el oráculo, y además `build_snapshot()` fallaría (autenticación por
`RECORD`).

**Por qué la identidad se compara con `4cce3b8` y no con la punta de la rama:** `snapshot()` cubre TODO
el árbol (docs y results incluidos), así que la identidad de build del `fms` instalado coincide con el
snapshot del commit exacto desde el que se instaló (`4cce3b8`), no con el de una punta que solo añade
informes. Por eso AC6 exige además que el código y la configuración de la rama sean idénticos a `4cce3b8`
y que los hashes del manifiesto coincidan con `src/fms` de la rama.

Identidad de build medida: `3e7900a4909dd8a9a016385d90cf13873736ba7392f17dba55f4159b2213e3ae`
(= `build_snapshot()` instalado = `source_snapshot` del manifiesto = `snapshot()` de `4cce3b8`).

## 3. Ejecución (D = temporal propio `/tmp/p11t12b3.XXXX`, borrado al final)

| Paso | Comando | cwd | Resultado |
|---|---|---|---|
| PASO 2 | `B=8ec1ac0 bash ~/fms_agent_runs/tasks/P11-T12b3/ac6_check.sh` | `/tmp` | exit 0, `AC6 python OK 28 105 3e7900a4…e3ae`, `No broken requirements found.` |
| PASO 2 | `~/fms_venv/bin/pip freeze --all \| sha256sum` | — | `37e29f56e8f2d1c10c893d08755ce704a5105c91449b2564f87afacfc8b2687e` (igual a P11-T12b2 PASO4c) |
| PASO 2b | — | — | **No ejecutado** (AC6 pasaba): ningún `pip install` en `~/fms_venv` |
| PASO 3 | `$D/venv/bin/python -m pytest -q -p no:cacheprovider -rs` (venv nuevo, `--require-hashes`, `-e $D/t`) | `$D/t` | `1280 passed`; OR-Tools 9.15.6755, pytest 9.2.0, `fms.__file__` bajo `$D/t/src`; `*.egg-info` borrado después |
| PASO 4 | `test -x "$HOME/fms_venv/bin/python" && "$HOME/fms_venv/bin/python" -m pytest -q -p no:cacheprovider` | `$D/t` | exit 0, `1280 passed` |
| AC8 | `env -u PYTHONPATH ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_audit_publication.py` | `$D/t` | `3 passed` |
| AC10 | `~/fms_venv/bin/python -m pytest … tests/unit/test_spacetime_enumeration.py -k test_service_yaw_uses_declared_orientation_tolerance` | `$D/t` | `2 passed, 44 deselected` |
| PASO 5 | `gate_check.py` + `gate_oracle_compare.py gate` | `$D/t` | `GATE EQUIVALENT 14` (control y M13 ACCEPTED; M1–M12, M10 incluido, REJECTED en ambos modos; sin `state/`) |
| PASO 5 | `oracle_check.py` + `gate_oracle_compare.py oracle` | `$D/t` | `ORACLE EQUAL 4`: 5e-11 → (13,5) OPTIMAL executable=true; 5e-10 → (14,6) OPTIMAL executable=true |

Detalle en `results/p11_t12b3/venv_identity.json` y `results/p11_t12b3/recheck.json`.

## 4. Oráculo (AGENTS.md §8)

El cambio `(12,4) → (13,5)` no se acepta porque lo dé la implementación: P11-T12 lo dictaminó
**ORACLE JUSTIFIED** con evidencia independiente (enumerador `tools/audit/p11_t12/standalone_enum.py`
sin importar `fms`, derivación a mano y replay del árbol antiguo; `results/p11_t12/oracle.json`), repetido
en `results/p11_t12a/oracle_g1.json`. Aquí solo se comprueba que con `~/fms_venv` el resultado es igual
campo a campo.

## 5. Regla operativa

Tras cualquier cambio de `src/` o de `requirements.lock` hay que **reinstalar** en `~/fms_venv` el lock
(`pip install --require-hashes -r requirements.lock`) y `fms` no editable desde un checkout limpio del
commit (`pip install --no-deps --force-reinstall --no-build-isolation <checkout>`) **antes** de ejecutar
la suite; si no, la suite del controlador mide un `fms` distinto del de la rama. La identidad de build
resultante solo coincide con el snapshot del commit exacto desde el que se instaló.
