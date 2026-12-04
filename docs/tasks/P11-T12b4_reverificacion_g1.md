# P11-T12b4 — Reverificación de G1 y presupuesto medido frente a main

- **Tipo / riesgo:** BUGFIX / CRITICAL (fase P11, etapa S4).
- **Rama:** `task/P11-T12b4-integrar-g1-venv` = `ce056b0` + un commit propio (este informe,
  `results/p11_t12b4/recheck.json` y la línea 3 de `docs/decisions/D-03-integracion-candidata.md`).
- **Código:** sin cambios. `src/`, `tests/`, `tools/`, `experiments/`, `.github/`, `setup.py`,
  `pyproject.toml` y `requirements.lock` son idénticos a `4cce3b8` (merge G1 de P11-T12b, padres
  `6681d18` y `0335d82`).

## 1. Por qué abortó P11-T12b3

El trabajo de P11-T12b3 (commit `ce056b0`) estaba hecho y confirmado: 1280 passed con venv nuevo y con
`~/fms_venv`, AC6 exit 0, puerta EQUIVALENT y oráculo igual a `oracle_g1.json`. Lo rechazó el control
mecánico del presupuesto: el contrato fijaba `max_new_dependencies = 0` y `max_new_cli_flags = 0`, pero el
controlador mide el presupuesto sobre `merge-base(main, rama)..rama`. Como `main` = `6681d18` todavía no
contiene G1, esa ventana incluye entero el merge `4cce3b8`, que el mismo contrato obligaba a conservar
byte a byte. Resultado: `Over budget: max_new_dependencies 31 > 0, max_new_cli_flags 18 > 0`. Era un
defecto del contrato (presupuesto 0/0 medido frente a main, incompatible con conservar el merge G1), no
del trabajo.

## 2. Origen del presupuesto (31 dependencias, 18 flags)

Los 31 y los 18 proceden íntegramente de `4cce3b8`:

```text
git diff --numstat 6681d18 4cce3b8 -- pyproject.toml requirements.lock src/fms/cli.py
3   3   pyproject.toml
29  27  requirements.lock
66  54  src/fms/cli.py
```

Las 31 líneas de dependencia son las líneas añadidas no vacías ni comentario de `requirements.lock` y
`pyproject.toml`; los 18 flags son las líneas añadidas de `src/fms/cli.py` que registran una opción larga
de argparse (vienen de G1, que reescribe esa parte de la CLI conservando las 3 marcas LEGACY-FROZEN).
Los commits posteriores al merge (`8ec1ac0`, `ce056b0` y el de esta tarea) no tocan el lock, `pyproject.toml`,
`setup.py` ni `src/` (`git diff --name-only 4cce3b8 ce056b0` solo lista D-03, informes `docs/tasks/` y
`results/p11_t12b2|3/`). Medido con el comando de AC13 sobre la punta final: 98 ficheros, 31 dependencias,
18 flags (ver `results/p11_t12b4/recheck.json`, campo `budget_vs_main`).

**Ningún criterio de aceptación se relajó.** El único cambio de contrato frente a P11-T12b3 es el
presupuesto (96→98 ficheros por los 2 ficheros nuevos, dependencias 0→31 y flags 0→18: exactamente lo
medido del merge G1) y los identificadores de tarea y rama. AC1–AC13 se exigen igual o más estrictos
(AC13 exige exactamente 31 y 18, no "como mucho").

## 3. Comandos y cwd

`$D` = temporal propio `/tmp/p11t12b4.XXXX`; `$D/t` = `git clone -q --no-local ~/fms_canonical`, en
`--detach ce056b0` (y después en la punta final de la rama), sin `state/`. Ningún pytest ni fms se ejecutó
en `~/fms_project` ni en un directorio con `state/project_state.json`.

| Paso | Comando | cwd | Resultado |
|---|---|---|---|
| AC6 | `B=ce056b0 bash ~/fms_agent_runs/tasks/P11-T12b4/ac6_check.sh` | cualquiera | exit 0, `AC6 python OK 28 105 3e7900a4…` |
| AC5 | `$D/venv/bin/python -m pytest -q -p no:cacheprovider -rs` (venv nuevo con `--require-hashes` + `pip install --no-deps -e $D/t`) | `$D/t` | `1280 passed`, 0 failed/errors/skipped; OR-Tools 9.15.6755, pytest 9.2.0, `fms.__file__` bajo `$D/t/src` |
| AC7 | `test -x "$HOME/fms_venv/bin/python" && "$HOME/fms_venv/bin/python" -m pytest -q -p no:cacheprovider` | `$D/t` | exit 0, `1280 passed` |
| AC8 | `env -u PYTHONPATH ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_audit_publication.py` | `$D/t` | `3 passed` |
| AC9 | `tools/audit/p11_t12a/gate_check.py` con `~/fms_venv` + `gate_oracle_compare.py gate` | `$D/t` | `GATE EQUIVALENT 14` |
| AC10 | `tools/audit/p11_t12a/oracle_check.py` con `~/fms_venv` + `gate_oracle_compare.py oracle`; test `test_service_yaw_uses_declared_orientation_tolerance` | `$D/t` | `ORACLE EQUAL 4`; `2 passed` |

El `*.egg-info` que deja el venv nuevo en `$D/t/src` se borró antes de AC7–AC10. El PASO 2b (reparación de
`~/fms_venv`) no se ejecutó: AC6 salió 0 al empezar y no se hizo ningún `pip install` sobre `~/fms_venv`.

## 4. Oráculo (AGENTS.md §8)

El valor esperado `(12,4)→(13,5)` no se cambia por lo que dé una implementación: P11-T12 lo dejó
justificado con evidencia independiente. Cita literal de `docs/tasks/P11-T12_verificacion_candidata.md`:

> | ORACLE | **JUSTIFIED** | `results/p11_t12/oracle.json`: `checks` todos `true`; `semantic_change` |
>
> Regla AC7: PASS ⇔ SUITE PASS ∧ ORACLE JUSTIFIED ∧ GATE EQUIVALENT.

Con G1 y `~/fms_venv`, `required_yaw` 5e-11 da (13,5) OPTIMAL con replay `executable=true` y 5e-10 da
(14,6) `executable=true`, igual campo a campo que `results/p11_t12a/oracle_g1.json`.

## 5. Identidad de build de `~/fms_venv`

`build_snapshot()` del fms instalado (no editable, bajo `~/fms_venv/lib`) = `source_snapshot` del
manifiesto = `snapshot()` de un checkout limpio de `4cce3b8` =
`3e7900a4909dd8a9a016385d90cf13873736ba7392f17dba55f4159b2213e3ae`.

`_build_manifest.json` NO se borra ni se edita: lo genera la instalación, `build_snapshot()` lo autentica
contra `RECORD` y es la prueba de qué árbol se instaló. Borrarlo para que un diff salga 0 sería manipular
el oráculo; por eso el diff de AC6 lo excluye explícitamente y lo comprueba por hashes.

## 6. Regla operativa

Tras cualquier cambio de `src/` o de `requirements.lock` hay que reinstalar fms/lock en `~/fms_venv` antes
de la suite (`pip install --require-hashes -r requirements.lock` y `pip install --no-deps
--force-reinstall --no-build-isolation <checkout limpio>`); si no, la suite del controlador mide un
entorno distinto del código de la rama (causa de los abortos de P11-T12b y P11-T12b2).
