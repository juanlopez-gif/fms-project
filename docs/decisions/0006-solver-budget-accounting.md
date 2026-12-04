# ADR 0006 — Presupuesto de solver con leases persistentes

Hallazgo independiente B1-SOLVER-BUDGET: el límite declarado no se conectaba al
solver. `resources.solver_seconds=0` no demostraba ausencia de consumo.

Se añade `state/solver_budget.json`, con lock exclusivo separado del lock del
supervisor. Cada llamada FMS a CP-SAT reserva antes de entrar al solver una
cantidad igual al mínimo entre límite de instancia y saldo disponible en **todos**
los ledgers heredados. No hay llamada CP-SAT con saldo cero: el resultado es
UNKNOWN, solver_invoked=false, objetivo/gap null y diagnóstico de agotamiento.
El campo efectivo de límite de solver se exporta junto con el límite solicitado.

`run_check` transmite los ledgers por un canal de entorno controlado por el
supervisor; un supervisor anidado añade su ledger, no sustituye el del padre.
Los checks sin solver siguen funcionando con presupuesto de solver agotado.
Las llamadas directas al scheduler detectan el estado del proyecto cuando no
existe canal heredado. Fuera de un proyecto supervisado conservan el límite por
instancia y no afirman contabilidad global.

Al regresar una llamada real, se carga `CpSolver.wall_time`, no una estimación
inventada ni tiempo de instalación. CP-SAT aplica un límite de búsqueda y puede
rebasarlo ligeramente por inicialización; se contabiliza el tiempo observado
completo y el rebase, y no se conceden llamadas posteriores sin saldo. Esto no
promete un deadline duro de sistema operativo.

Si el proceso cae o se interrumpe antes de liquidar la lease, la reserva completa
permanece cargada. `resume` y `revise_budget` no la borran. Un aumento local
explícito de límite conserva todas las leases y la historia de consumo. Reservas
concurrentes usan locks ordenados para evitar sobreasignación y deadlocks.

La migración distingue tres cantidades: `solver_seconds_measured`, tiempo de
llamadas instrumentadas; `solver_seconds_reserved`, leases aún no liquidadas; y
`solver_seconds_legacy_charge`, cargo conservador de migración. Este último suma
el wall time de los recibos supervisados anteriores (incluye trabajo no-solver),
con el supuesto verificable de arneses previos secuenciales; no se etiqueta como
tiempo medido de CP-SAT. Un comando histórico incierto añade el límite completo.
Las ejecuciones de desarrollo fuera de recibos antes de instrumentar no son
medibles retrospectivamente: quedan explícitamente como desconocidas, no como
cero ni como contabilidad histórica certificada. La auditoría final deberá usar
la nueva instrumentación y su instalación limpia para sus evidencias actuales.

El alcance es código FMS y subprocesos de confianza, no un sandbox contra un
proceso que elimine deliberadamente el entorno, modifique los ledgers o invoque
OR-Tools directamente. El supervisor no ejecuta instrucciones incluidas en los
informes de agentes. No se amplía autorización de gasto externo.

## P11-T13 (2026-12-04): libro de solver solo por opt-in, agotamiento con código 6

Por defecto ningún solve lee ni escribe un libro: `managed_paths()` devuelve `[]`.
Opt-in explícito: `FMS_SOLVER_LEDGERS` (canal heredado del supervisor, manda si está
definida) o `FMS_SOLVER_LEDGER_AUTODETECT=1`, que restaura la autodetección de
`<root|cwd>/state`. Las denegaciones de `budgeted_solve` se cuentan en proceso
(`denial_tracker`); si hubo alguna, `fms` escribe `SOLVER_BUDGET_EXHAUSTED` en
stderr y sale con 6 en lugar de 0/4/5, sin cambiar el status del plan (UNKNOWN,
`solver_invoked=False`). Esto reemplaza la autodetección implícita descrita arriba.
