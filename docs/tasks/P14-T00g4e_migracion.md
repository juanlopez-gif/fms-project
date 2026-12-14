# P14-T00g4e — Migración de `test_order_deadlock_certificate.py` a las instancias conformes con D-05

Tarea REFACTOR, riesgo CRITICAL. Lote P14-T00g4 (inventario de P14-T00h), fichero
`tests/unit/test_order_deadlock_certificate.py`. Base: `main` 7668640.

## Qué se cambió y por qué

El fichero prueba el comprobador independiente de certificados `order_wait`
(`verify_order_deadlock`) y el adaptador de custodia de S1 (`verify_custody_deadlock`). Resolvía y
ejecutaba `instances/demo/cell.yaml` y usaba `instances/perturbations/portable_cell.json`, las dos
anteriores a la regla de separación de brazos D-05. Con el parche de sonda de P14-T00h (modo bloqueante
de D-05) fallaban **23 nodeids** de los 25 tests del fichero (ERROR de las fixtures `cell`/`stop` y FAILED
del adaptador de custodia sobre `PORTABLE`).

Se aplicó exactamente `reference_migration.diff` (4 sustituciones de ruta, +4/−4 líneas):

1. Fixture `cell`: `'--instance', str(ROOT / 'instances/demo/cell.yaml')` pasa a `cell_d05.yaml`.
2. Fixture `cell`: `load_instance(ROOT / 'instances/demo/cell.yaml')` pasa a `cell_d05.yaml`.
3. `test_isolated_late_unavailability_end_is_a_future_event`: `yaml.safe_load((ROOT / 'instances/demo/cell.yaml')…)`
   pasa a `cell_d05.yaml`.
4. `PORTABLE = json.loads((ROOT / 'instances/perturbations/portable_cell.json')…)` pasa a
   `portable_cell_d05.json`.

**Ningún assert cambia**, ni docstrings, comentarios, fixtures, parametrizaciones, códigos de
diagnóstico esperados ni constantes (`DELAY_LOW`, ventanas 399/400). Ningún test se borra, se salta ni
se marca xfail. El parche de sonda no se commitea.

## Por qué EXACT_VALUE en el inventario y por qué se conserva la intención

El inventario de P14-T00h clasificó el fichero EXACT_VALUE porque la fixture `stop` depende de que la
ejecución S0 con `DELAY_LOW` termine en un interbloqueo concreto, y no estaba medido que ese
interbloqueo apareciera en las instancias `*_d05`. El Decisor lo midió y esta tarea lo confirma:

- El fichero no tiene ramas por estado: ningún assert se vuelve vacuo según el resultado.
- La fixture `stop` sigue exigiendo parada sobre `cell_d05` (sin acciones activas, con pendientes,
  testigos no vacíos); si no la encontrara, los tests que dependen de ella darían ERROR, y pasan.
- Las mutaciones del certificado se siguen rechazando con los mismos códigos de diagnóstico, y el
  certificado genuino se sigue aceptando con `dict(valid=True, diagnostics=[])`.
- El adaptador de custodia se ejerce igual sobre `portable_cell_d05.json` (P14-T00e).

## Modo bloqueante de sonda (check_patched.sh)

Con el parche de sonda de P14-T00h en una copia temporal, los 25 tests del fichero pasan; se recuperan
los **23 nodeids** del inventario.

```
.........................                                                [100%]
PATCHED BATCH PASS
```

`check_patched.sh` de P14-T00g4d sigue pasando:

```
..                                                                       [100%]
PATCHED BATCH PASS
```

## Oráculo de diff (check_diff.py)

```
DIFF ORACLE PASS (4 prescribed substitutions in 1 files)
```

## Suite completa sin parche

`run_suite.sh -p no:cacheprovider` sobre una copia limpia (`git archive`) de la rama (commit 3e901b0 del test migrado): `1856 passed in 1318.51s (0:21:58)`, exit 0.

SUITE COMPLETA: 1856 passed, 0 failed
