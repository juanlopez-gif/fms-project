# P12-CI1 — CI en verde sobre main

**Causa.** (A) P12-T04 añadió en `fms/simulation/replay.py` un `import` a nivel de módulo de
`fms.validation.spacetime`; importar el motor cargaba el validador y rompía el aislamiento declarado en
`fms/simulation/__init__.py`. (B) Desde P12-T05 un solve no ejecutable solo escribe `unvalidated_plan.json`;
el test de publicación aislada seguía esperando `plan.json`.

**Arreglo.** `plan_digest` se importa dentro de `replay()` (mismo valor de `plan_hash`). El test de
publicación comprueba `unvalidated_plan.json` y añade `assert not (dest/'plan.json').exists()`. Nuevo test
`tests/unit/test_simulation_isolation.py` (subproceso con `PYTHONPATH=src`, independiente del fms instalado).

**Nota.** `~/fms_venv` tiene un fms no editable y obsoleto (P11-T11e-NF1): la puerta local no vio el fallo.
No se ha tocado.

**Oráculo.** En main 3b8b088: RESULT FAIL (3). En la rama (commit verificado `fa600b1`, salida literal del Verificador, venv nuevo desde el lock):

```text
PASS C1 pip_rc=0 fms=<wt>/src/fms/__init__.py
PASS C2 engine import isolated
PASS C3 3 passed in 17.84s
PASS C4 1393 passed in 302.02s (0:05:02)
PASS C5 All checks passed!
RESULT PASS
```
