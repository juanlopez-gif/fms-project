# P11-T12a — Plan de integración por grupos de la candidata 851f0d1

- Tipo: SCIENTIFIC · Riesgo: CRITICAL · Contrato: `contract.v1.json` (sha256 `829f5f2d…cb9545`)
- Decisión propuesta: `docs/decisions/D-03-integracion-candidata.md`
- Resultados: `results/p11_t12a/{environment,merge_g1,suite_g1,gate_g1,oracle_g1,g3_trials,summary}.json`
- Herramienta: `tools/audit/p11_t12a/` (`run_trials.sh`, `summarize.py`, copias sin cambios de
  `gate_check.py` y `oracle_check.py` de P11-T12)

**Resultado científico: POSITIVE** para H1 (G1 integrable sin `3ca5854`); **H2 refutada** (ningún commit de
G3 aplica sin `3ca5854`).

## Hipótesis y protocolo

- H1: G1 = `c56bc8b..0335d82` (36 commits) fusionado con `main` (`e4ec928`), con `README.md` de `main` y
  `docs/backlog.yaml` borrado, pasa la suite completa con un venv nuevo desde su lock y su puerta es
  EQUIVALENT a la de `c56bc8b`.
- H2: los commits de G3 dependen de `3ca5854` solo en parte; los que aplican limpios sobre G1 conservan
  suite y puerta.
- Árboles congelados: `main` `e4ec928`, `c56bc8b`, `0335d82`, `3ca5854` (excluido), `851f0d1`. Fusiones y
  cherry-picks con autor/committer/fecha fijos (`2026-12-03T00:00:00Z`): los hashes de árbol y commit de
  prueba son reproducibles. CP-SAT con la semilla y `num_workers` por defecto de cada árbol; la campaña
  de portabilidad de la puerta, semilla 13 (como P11-T12).

## Comandos ejecutados (cwd)

| cwd | Comando |
|---|---|
| `~/fms_canonical` | `git merge-tree --write-tree --name-only main 0335d82` (conflictos: `README.md`, `docs/backlog.yaml`) |
| `~/` (sin `state/`) | `KEEP_RAW=~/fms_agent_runs/tasks/P11-T12a/raw_c1 bash ~/fms_canonical/tools/audit/p11_t12a/run_trials.sh ~/fms_canonical` (1.ª ejecución, 678 s; un intento previo abortó al clonar —`checkout --detach main` ambiguo en el clon— y se corrigió resolviendo el SHA de `main` en el repositorio; entre la 1.ª y la 2.ª solo cambiaron nombres de ficheros brutos y textos de `summarize.py`) |
| `~/` (sin `state/`) | `KEEP_RAW=~/fms_agent_runs/tasks/P11-T12a/raw_c1b bash …/run_trials.sh ~/fms_canonical --write-results` (2.ª ejecución, 679 s, la que escribió `results/p11_t12a/`; mismos árbol, commit de prueba, contadores, puerta, oráculo y tabla G3 que la 1.ª) |

Dentro de `run_trials.sh` (temporal `/tmp/p11t12a.XXXX`, borrado por `trap`):

| cwd | Comando |
|---|---|
| `$D` | `git clone -q --no-local ~/fms_canonical g1` y `base` (`c56bc8b`), `bis` (búsqueda lineal) |
| `$D/g1` | `git switch -c trial e4ec928 && git merge --no-ff --no-commit 0335d82` → exit 1; `git checkout --ours -- README.md`; `git rm docs/backlog.yaml`; `git write-tree`; `git commit` |
| `$D` | `python3 -m venv venv; venv/bin/pip install --require-hashes -r g1/requirements.lock; venv/bin/pip install --no-deps -e g1` |
| `$D/g1` | `venv/bin/python -m pytest -q -p no:cacheprovider -rs` |
| `$D/g1` | `PYTHONPATH=$D/g1/src ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider -rs` |
| `$D/base` | `PYTHONPATH=$D/base/src ~/fms_venv/bin/python gate_check.py --tree $D/base --label c56bc8b` |
| `$D/g1` | `venv/bin/python gate_check.py --tree $D/g1 --label G1`; `venv/bin/python oracle_check.py --tree $D/g1 --label G1` |
| `$D/bis` | por cada `c` en `932e9fd 8e6b454 50682ab 4677a25 28e5d85 1740471`: `git checkout --detach c; PYTHONPATH=$D/bis/src <venv nuevo> gate_check.py …` (los seis tienen el lock fusionado) |
| `$D/g1` | `git switch -c g3 trial`; por cada commit de G3: `git cherry-pick -x c` → conflicto → `git cherry-pick --abort` |

Salida de `pip install --require-hashes` (venv nuevo): `Successfully installed absl-py-2.5.1
annotated-types-0.8.0 contourpy-1.4.0 cycler-0.12.1 fonttools-4.69.1 immutabledict-4.3.1 iniconfig-2.3.1
kiwisolver-1.5.1 matplotlib-3.11.2 numpy-2.5.5 ortools-9.15.6755 packaging-26.4 pandas-3.1.1 pillow-13.0.0
pluggy-1.7.0 protobuf-6.33.6 pydantic-2.11.7 pydantic-core-2.33.2 pygments-2.21.0 pyparsing-3.3.3
pytest-9.2.0 python-dateutil-4.0.0 pyyaml-6.0.2 setuptools-84.2.1 typing-extensions-4.16.0
typing-inspection-0.4.5 tzdata-2026.6 wheel-0.46.3`.

## Resultados

### Entorno (`environment.json`)

| Entorno | Python | OR-Tools | pytest | lock sha256 | `fms.__file__` |
|---|---|---|---|---|---|
| venv nuevo (lock fusionado, `--require-hashes`) | 3.12.3 | 9.15.6755 | 9.2.0 | `52d1a2ba…5e4efb` | `<temporal>/g1/src/fms/__init__.py` (clon) |
| `~/fms_venv` + `PYTHONPATH=<g1>/src` (solo lectura) | 3.12.3 | 9.14.6206 | 8.3.5 | (c56bc8b/main: `0781b247…c30e95`) | `<temporal>/g1/src/fms/__init__.py` |

`~/fms_venv` no se modificó (OR-Tools 9.14.6206 antes y después). El lock fusionado es el de la candidata
(mismo sha256 que `851f0d1` en P11-T12): G2/G3 no tocan el lock.

### Fusión G1 (`merge_g1.json`)

- `git merge` exit 1; conflictos `README.md` (contenido) y `docs/backlog.yaml` (modify/delete), iguales a
  los de `git merge-tree` (`merge_tree_conflicts_match: true`); `src/fms/cli.py` se fusiona solo.
- Resolución: `README.md` = el de `main` byte a byte (`readme_equals_main: true`); `docs/backlog.yaml`
  ausente (`backlog_yaml_present: false`). Justificación bloque por bloque en D-03.
- Árbol fusionado `6c8164e3925647f98b1ca2aa2389031ee9bbf5ae`; commit de prueba
  `dd0482d55e93adb8e30a6a36fcbe21377566cc09` (identidad y fecha fijas).

### Suite G1 (`suite_g1.json`)

| Entorno | passed | failed | errors | skipped | exit | pared | `state/` creado |
|---|---|---|---|---|---|---|---|
| venv nuevo (OR-Tools 9.15.6755) | 1280 | 0 | 0 | 0 | 0 | ~285 s | no |
| `~/fms_venv` + PYTHONPATH (9.14.6206), informativa | 1280 | 0 | 0 | 0 | 0 | ~288 s | no |

Los tests de subproceso usan `sys.executable` y quitan `PYTHONPATH`: con el venv nuevo ejecutan el `fms`
editable del clon G1 (comprobado `fms.__file__`); con `~/fms_venv` ejecutan el `fms` instalado allí
(P11-T11e-NF1), así que la segunda fila no acredita G1 con 9.14. El árbol queda limpio tras cada suite.

### Puerta G1 (`gate_g1.json`)

| Caso | c56bc8b contrato/recibo | G1 contrato/recibo |
|---|---|---|
| control | ACCEPTED / ACCEPTED | ACCEPTED / ACCEPTED |
| M1–M12 | REJECTED / REJECTED | REJECTED / REJECTED (mismos mensajes) |
| M13 | ACCEPTED / ACCEPTED | ACCEPTED / ACCEPTED (P11-T12-NF4, preexistente) |

Veredicto **EQUIVALENT** (sin problemas). Búsqueda lineal (adversarial: M10 por `4677a25`/`1740471`): los
seis commits medidos de G1 (de los siete que tocan `report.py`/`acceptance.py`; `6ebe208`, anterior, también toca `report.py`) rechazan M1–M12 en ambos modos y aceptan el
control; no hay causante que señalar. `gate_check.py` no necesitó adaptación (diff vacío con
`tools/audit/p11_t12/gate_check.py`; la API de G1 es la de `c56bc8b`, `code_snapshot_source` =
`build_snapshot()`).

### Oráculo G1 (`oracle_g1.json`)

| required_yaw | enum (obj, mov) | solve (obj, mov) | replay ejecutable | 851f0d1 (P11-T12) |
|---|---|---|---|---|
| 5e-11 | (13, 5) OPTIMAL exhaustivo | (13, 5) OPTIMAL | sí (`SPATIOTEMPORAL_VALIDATED`) | (13,5), ejecutable |
| 5e-10 | (14, 6) OPTIMAL exhaustivo | (14, 6) OPTIMAL | sí | (14,6), ejecutable |

Coincide con `851f0d1`; los `instance_hash` son idénticos y el `graph_sha256` difiere (G3 cambia el
grafo), sin efecto en los valores. La conservación exacta de rumbos de `43161b6`/`d79a7c9`/`5d83202` no es
necesaria para que el replay de este oráculo sea ejecutable.

### G3 sin G2 (`g3_trials.json`)

| Commit | Resultado | Ficheros en conflicto |
|---|---|---|
| 43161b6 | CONFLICT | `src/fms/orchestration/acceptance.py` |
| d79a7c9 | CONFLICT | `validation/perturbations.py`, `validation/spatial.py`, `tests/integration/test_physical_audit.py` |
| 5d83202 | CONFLICT | `validation/perturbations.py`, `validation/spatial.py`, `tests/integration/test_physical_audit.py` |
| b24ed8c | CONFLICT | `validation/perturbations.py`, `validation/spatial.py` |
| 7eec271 | CONFLICT | `validation/perturbations.py`, `tests/integration/test_audit_simulation.py` |
| c790fa9 | CONFLICT | `domain/spatial.py`, `tests/integration/test_audit_simulation.py`, `tests/integration/test_physical_audit.py` |
| 7143daa | CONFLICT | `validation/controller_history.py`, `validation/perturbations.py`, `tests/integration/test_audit_simulation.py` |
| 851f0d1 | CONFLICT | `docs/math/p8-analysis.md`, `domain/schemas.py`, `experiments/scenarios.py`, `layout/candidates.py` |

Cada commit comparte ficheros con `3ca5854` o con un commit de G3 ya descartado (`possibly_dependent:
true` en los 8). No hay serie limpia: suite y puerta de G3 no se ejecutan (el contrato las pide solo para
la serie limpia, si existe).

### Resumen (`summary.json`)

- G1: INTEGRABLE (suite 1280/0/0/0 venv nuevo; puerta EQUIVALENT; oráculo igual a 851f0d1; entorno:
  reconstruir `~/fms_venv` desde el lock fusionado).
- G2: NO_INTEGRABLE (P11-T12-NF1; no se remide).
- G3: NO_INTEGRABLE (8/8 CONFLICT sin `3ca5854`).

## Hallazgos nuevos (para el Documentador)

- **P11-T12a-NF1 (MEDIUM, GATE):** `43161b6`, cuyo asunto es la conservación de rumbos, también cambia la
  puerta de aceptación (`acceptance.py`: exige recibos que capturen el informe de portabilidad y los
  artefactos de experimentos). La regresión de M10 de P11-T12 se atribuyó a `3ca5854` por fichero; la
  corrección P11-T12c debe medir G2 y `43161b6` por separado.
- **P11-T12a-NF2 (LOW, ENTORNO):** con `~/fms_venv` la suite de cualquier árbol con `PYTHONPATH` pasa
  aunque los tests de subproceso ejecuten otro `fms` (refuerza P11-T11e-NF1): una suite verde con
  `~/fms_venv` no acredita un árbol que cambia `src/` sin reinstalar.
- **P11-T12a-NF3 (LOW, PUERTA):** M13 es ACCEPTED también en G1 (P11-T12-NF4 sigue abierto tras G1).

## Limitaciones

- `3ca5854` no se midió aislado sobre G1 (fuera del contrato; propuesto en P11-T12c).
- La relación de G1 con AI-08/P-12 y con P11-T13–T15 es por fichero/mensaje, no medida.
- La suite con `~/fms_venv` es informativa (ver arriba).
- No se ha repetido la campaña de cualificación de la candidata (D-01 §1.4).
