# P11-T14 — `fms status` de solo lectura (P-02)

## Defecto
`fms status` llamaba a `Supervisor.status()`, que toma el lock (crea `state/` y `supervisor.lock`),
recrea `state/solver_budget.json`, importa `host_session_usage.json` y añade eventos al journal (`_save`).

## Corrección
Nuevo `Supervisor.inspect()`: lee con `read_state(repair=False)` sobre una copia profunda, abre el lock
solo en lectura (LOCK_SH, sin crearlo), calcula el mismo veredicto en memoria (`_reconcile_acceptance(persist=False)`)
y devuelve el estado más `current_acceptance` y `"read_only": true`. Sin estado: `GateError` (salida 2) sin crear nada.
El libro se lee sin escribirlo solo si es JSON plano; un libro indexado (sqlite) conserva las cifras guardadas.
`Supervisor.status()`, `fms orchestrate` y `fms acceptance` no cambian (mutantes, congelados).

## Reproducción (`bb_check.sh`)
Antes (main b7fc8d6):
```
BB fresh rc=0 unchanged=1 json=1
BB noledger rc=0 unchanged=0 json=1
BB host rc=0 unchanged=0 json=1
BB cwd rc=0 unchanged=0 json=1
BB empty rc=2 created=2
BB_RESULT FAIL
```
Después (rama):
```
BB fresh rc=0 unchanged=1 json=1
BB noledger rc=0 unchanged=1 json=1
BB host rc=0 unchanged=1 json=1
BB cwd rc=0 unchanged=1 json=1
BB empty rc=2 created=0
BB_RESULT PASS
```
