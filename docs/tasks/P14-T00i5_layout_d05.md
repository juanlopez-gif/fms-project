# P14-T00i5 — Familia de layout conforme con D-05 (`layout_*_d05`)

Tarea SCIENTIFIC, riesgo CRITICAL. Crea 9 instancias `instances/tiny/layout_<escenario>_<candidato>_d05.json`
(escenarios `design`, `heldout_longer`, `heldout_fractional`; candidatos `left`, `center`, `right`),
`instances/tiny/layout_manifest_d05.json` y `experiments/layout_d05.yaml`, copiados byte a byte del
prototipo fijado por el Decisor (`~/fms_agent_runs/tasks/P14-T00i5/fixtures`). No cambia código, no toca
las 9 originales, su manifiesto, `experiments/layout.yaml`, `experiments/parallel_layout_*.yaml` ni los
5 tests del lote g8 (su migración es P14-T00g8). Añade `tests/integration/test_layout_d05.py` y cambia
una única línea del censo de `tests/unit/test_arm_separation.py`: `(54, 25)` → `(63, 25)`.

## Geometría de brazos

Cada `_d05` es su original con `instance_id + '_d05'` y solo cambia posición y alcance de los tres
brazos (igual en los tres escenarios; tolerancia `spatial_config.tolerance = 1e-08`):

| Brazo | Original | `_d05` |
|---|---|---|
| R0 | x del candidato (2.5 / 3.0 / 3.5), y = 2.3, alcance 1.5 | misma x, y = 2.0, alcance 1.05 |
| R_source | [1.0, 2.0], alcance 1.5 | [1.0, 1.4], alcance 0.41 |
| R_sink | [5.0, 2.0], alcance 1.5 | [5.0, 1.4], alcance 0.41 |

Distancia de cada pareja frente al mínimo D-05 (suma de alcances + tolerancia):

| Candidato | Familia | Pareja | Distancia | Mínimo | D-05 |
|---|---|---|---|---|---|
| left | original | R0 [2.5, 2.3] r=1.5 — R_source [1.0, 2.0] r=1.5 | 1.5297 | 3.0000 | INCUMPLE |
| left | original | R0 [2.5, 2.3] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 2.5179 | 3.0000 | INCUMPLE |
| left | original | R_source [1.0, 2.0] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 4.0000 | 3.0000 | CUMPLE |
| left | _d05 | R0 [2.5, 2.0] r=1.05 — R_source [1.0, 1.4] r=0.41 | 1.6155 | 1.4600 | CUMPLE |
| left | _d05 | R0 [2.5, 2.0] r=1.05 — R_sink [5.0, 1.4] r=0.41 | 2.5710 | 1.4600 | CUMPLE |
| left | _d05 | R_source [1.0, 1.4] r=0.41 — R_sink [5.0, 1.4] r=0.41 | 4.0000 | 0.8200 | CUMPLE |
| center | original | R0 [3.0, 2.3] r=1.5 — R_source [1.0, 2.0] r=1.5 | 2.0224 | 3.0000 | INCUMPLE |
| center | original | R0 [3.0, 2.3] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 2.0224 | 3.0000 | INCUMPLE |
| center | original | R_source [1.0, 2.0] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 4.0000 | 3.0000 | CUMPLE |
| center | _d05 | R0 [3.0, 2.0] r=1.05 — R_source [1.0, 1.4] r=0.41 | 2.0881 | 1.4600 | CUMPLE |
| center | _d05 | R0 [3.0, 2.0] r=1.05 — R_sink [5.0, 1.4] r=0.41 | 2.0881 | 1.4600 | CUMPLE |
| center | _d05 | R_source [1.0, 1.4] r=0.41 — R_sink [5.0, 1.4] r=0.41 | 4.0000 | 0.8200 | CUMPLE |
| right | original | R0 [3.5, 2.3] r=1.5 — R_source [1.0, 2.0] r=1.5 | 2.5179 | 3.0000 | INCUMPLE |
| right | original | R0 [3.5, 2.3] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 1.5297 | 3.0000 | INCUMPLE |
| right | original | R_source [1.0, 2.0] r=1.5 — R_sink [5.0, 2.0] r=1.5 | 4.0000 | 3.0000 | CUMPLE |
| right | _d05 | R0 [3.5, 2.0] r=1.05 — R_source [1.0, 1.4] r=0.41 | 2.5710 | 1.4600 | CUMPLE |
| right | _d05 | R0 [3.5, 2.0] r=1.05 — R_sink [5.0, 1.4] r=0.41 | 1.6155 | 1.4600 | CUMPLE |
| right | _d05 | R_source [1.0, 1.4] r=0.41 — R_sink [5.0, 1.4] r=0.41 | 4.0000 | 0.8200 | CUMPLE |

## Oráculo de instancias, manifiesto y yaml

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i5/check_t00i5.py "$PWD"`:

```text
ORACLE PASS
```

## validate-instance (arm_separation)

`PYTHONPATH=src $HOME/fms_venv/bin/python -m fms.cli validate-instance --instance <f>` (rc y línea
arm_separation):

```text
rc=0 instances/tiny/layout_design_left_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_design_center_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_design_right_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_longer_left_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_longer_center_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_longer_right_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_fractional_left_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_fractional_center_d05.json "arm_separation": "PASS"
rc=0 instances/tiny/layout_heldout_fractional_right_d05.json "arm_separation": "PASS"
```

## optimize-layout y enumeración exhaustiva

`$HOME/fms_venv/bin/python -I /home/isecapstone/fms_agent_runs/tasks/P14-T00i5/check_t00i5_layout.py "$PWD" --pre-rule-must-fail`
(NORMAL: árbol tal cual; PROBE: copia temporal con el parche de sonda `docs/tasks/P14-T00h_blocking.patch`,
que no se commitea; PROBE_PRE_RULE: `experiments/layout.yaml` original con el parche; ENUM:
`enumerate_joint` sobre cada `_d05`, como segundo método):

```text
LAYOUT NORMAL {"design": {"center": ["FEASIBLE", 12, 4.0], "left": ["FEASIBLE", 13, 5.0], "right": ["FEASIBLE", 13, 5.0]}, "oos": {"heldout_fractional": ["center", "FEASIBLE", 13, 4.0], "heldout_longer": ["center", "FEASIBLE", 14, 4.0]}, "rc": 0, "selected": "center", "selection": "SELECTED"}
ENUM {"design/center": ["OPTIMAL", true, 12, 4], "design/left": ["OPTIMAL", true, 13, 5], "design/right": ["OPTIMAL", true, 13, 5], "heldout_fractional/center": ["OPTIMAL", true, 13, 4], "heldout_fractional/left": ["OPTIMAL", true, 14, 5], "heldout_fractional/right": ["OPTIMAL", true, 14, 5], "heldout_longer/center": ["OPTIMAL", true, 14, 4], "heldout_longer/left": ["OPTIMAL", true, 15, 5], "heldout_longer/right": ["OPTIMAL", true, 15, 5]}
LAYOUT PROBE {"design": {"center": ["FEASIBLE", 12, 4.0], "left": ["FEASIBLE", 13, 5.0], "right": ["FEASIBLE", 13, 5.0]}, "oos": {"heldout_fractional": ["center", "FEASIBLE", 13, 4.0], "heldout_longer": ["center", "FEASIBLE", 14, 4.0]}, "rc": 0, "selected": "center", "selection": "SELECTED"}
LAYOUT PROBE_PRE_RULE {"design": {"center": ["INVALID", null, null], "left": ["INVALID", null, null], "right": ["INVALID", null, null]}, "oos": {}, "rc": 4, "selected": null, "selection": "NO_ELIGIBLE_LAYOUT"}
ORACLE PASS
```

Con `experiments/layout_d05.yaml`, `optimize-layout` sale 0 y selecciona `center` (`SELECTED`), igual con y
sin parche de sonda: diseño left/center/right = (FEASIBLE, 13, 5.0) / (FEASIBLE, 12, 4.0) /
(FEASIBLE, 13, 5.0) en (estado, objetivo, movimiento); fuera de muestra, center en heldout_longer
(FEASIBLE, 14, 4.0) y heldout_fractional (FEASIBLE, 13, 4.0). La enumeración exhaustiva da OPTIMAL con
objetivo (13, 12, 13) / (15, 14, 15) / (14, 13, 14) para design / heldout_longer / heldout_fractional y
coincide con los objetivos de optimize-layout. Con el parche, la configuración de la familia anterior no
selecciona (rc 4, `NO_ELIGIBLE_LAYOUT`, los 3 candidatos INVALID).

Nota: los valores medidos sobre la familia `_d05` coinciden con los que ya fijaban los tests de la familia
anterior (objetivos exhaustivos en `tests/unit/test_layout_enumeration.py` y selección de `center` en
`tests/integration/test_layout_cli.py`). Se constata solo como hecho; no es una comparación entre familias (D-05: no se
mezclan resultados de instancias anteriores y posteriores a la regla en una misma tabla).

## Censo

`PYTHONPATH=src $HOME/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00i5/check_t00i5_census.py "$PWD"`:

```text
CENSUS loadable=63 violating=25
ORACLE PASS
```

Las 9 `_d05` son cargables y ninguna incumple; `layout_manifest_d05.json` no es una instancia cargable y no
cuenta. El registro pre_rule no cambia.

## Tests

- `tests/integration/test_layout_d05.py` (19 tests, sin skip ni xfail): (a) las 9 `_d05` cumplen
  (`check_arm_separation` vacío, `is_pre_rule` falso) y su original es pre-regla; (b) `enumerate_joint`
  OPTIMAL exhaustivo con el objetivo medido; (c) `optimize-layout` con `experiments/layout_d05.yaml`.
  `run_suite.sh tests/integration/test_layout_d05.py -p no:cacheprovider`: 19 passed.
- `tests/unit/test_arm_separation.py`: censo `(54, 25)` → `(63, 25)`, sin más cambios.

## Suite completa

`$HOME/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider` desde la raíz del worktree de la rama de la tarea
(1486.76 s):

SUITE COMPLETA (run_suite.sh): 1899 passed, 0 failed, exit 0
