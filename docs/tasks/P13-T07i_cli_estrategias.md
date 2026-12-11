# P13-T07i — CLI `fms simulate --strategy` (D-04)

Expone `run_strategy` (S0–S3) en la CLI; ver la Enmienda P13-T07i de D-04
(`docs/decisions/D-04-estrategias-replanificacion.md`).

## Uso

```
fms simulate --instance I.json --plan plan.json --perturbations cfg.json --strategy S3 --out out/
fms simulate --instance I.json --plan plan.json --strategy S0 --out out/
```

## Códigos de salida

- 0: resultado `executable`.
- 4: no `executable` (p. ej. S3 con UNKNOWN).
- 2: combinación no soportada (sin `--plan`; con `--replan`, `--repair`, `--checkpoint`; `--mode policy`),
  valor fuera de S0–S3, `--out` no vacío o error de `run_strategy`; no se publica nada.

## Verificación

Oráculo del Decisor (`check_cli.py`): ORACLE PASS.
Test: `tests/integration/test_simulation_strategy_cli.py` (14 casos).
