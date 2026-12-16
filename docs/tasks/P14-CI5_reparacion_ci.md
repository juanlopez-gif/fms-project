# P14-CI5 — Reparación de la CI (paso de demos)

## Diagnóstico
Run 49925259616 (merge de P14-T00j, 0b01a7a): el paso «Solve and verify the demos
outside the checkout» falla. `fms solve` sobre `instances/demo/cell.yaml` sale con
exit 4 (status UNKNOWN, executable=false) porque P14-T00j hizo D-05 (INV-013)
bloqueante y esa demo incumple la separación entre brazos.

## Corrección
`.github/workflows/ci.yml`: `for n in cell expanded; do` → `for n in cell_d05 expanded_d05; do`.
Las demos antiguas se conservan como instancias anteriores a la regla.

## Salida de mechanical_checks[0]
```
OK cell_d05
OK expanded_d05
exit=0
```
