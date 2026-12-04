# P12-T05 — Etiquetas coherentes (P-15, P-27)

Rama espacial de `fms solve`: `plan.json`, `spatial_report.json`, `metrics.json`, `makespan_certificate.json` y la
salida JSON de la CLI ya no se contradicen.

## Definiciones

- **Atestación de `plan.json`** (`execution_profile`, `validation_report`): copia del veredicto de `verify_bundle`. `plan.json` solo se escribe tras validar, con `execution_profile = report.execution_profile` (`SPATIOTEMPORAL_VALIDATED`) y `validation_report = {valid: True, executable: True, scope: FLEET_SPATIAL, violations: [], piece_states}`. El dominio (`SpatialSolution`) exige `executable True ⇔ SPATIOTEMPORAL_VALIDATED` y, si es ejecutable, `valid is True`, sin violaciones y con estado `OPTIMAL`/`FEASIBLE`. La atestación **no forma parte de la identidad**: `logical_plan` quita solo esas dos claves del nivel superior. Ningún validador la lee (`verify`, `verify_bundle` y `fms verify` recalculan siempre). Un plan mutado con una atestación falsificada se rechaza (A3–A5).
- **`unvalidated_plan.json`**: salida del planificador cuando no hay incumbente o el plan no es ejecutable. En ese caso no existe `plan.json`; los códigos de salida no cambian (4/5).
- **`winning_stage`** (`plan.metadata`): etapa de la última entrada de `incumbent_history`, es decir, la del incumbente devuelto (`None` si no hay incumbente). Es lógica y determinista y entra en el hash.
- **`cp_sat_invoked`** (`plan.metadata`): `True` si y solo si al menos una resolución CP-SAT se ejecutó durante la búsqueda. Se deriva del acumulador `solver_seconds`, que alimenta `cp_seconds`; cada incremento es el `wall_time` de un CP-SAT efectivamente invocado (0.0 si no se invocó), nunca una constante.
- **`solver_invoked`** conserva su significado de dominio: el método del plan es heurístico (búsqueda por vecindarios) y no hereda certificados de optimización (regla «heuristic cannot inherit optimization certificates», sin cambios). La CLI lo imprime sin reinterpretar; el uso real de CP-SAT dentro de la búsqueda lo dice `cp_sat_invoked`.
- **`best_bound` / `gap` / `bound_method` / `bound_source`** (CLI): una sola cota. Si se escribió `makespan_certificate.json`, `best_bound = lower_bound.lower_bound_ticks` (`None` si falla la cota; nunca 0.0 de relleno), `gap = gap.gap`, `bound_method = lower_bound.method` y `bound_source = makespan_certificate.json`. Sin certificado (`spatial-reference`, `spatial-decomposed`) se usan los del plan, `bound_method = metadata.bound_kind` (o `plan.method`) y `bound_source = plan`. `plan.best_bound` sigue siendo la cota trivial 0.0 que el dominio exige a los métodos heurísticos.
- **`metrics.json`**: `geometry_validated` repite `report.geometry_validated`; `metrics(trace)` suelto, sin report, sigue publicando `False`.

## Tabla de coherencia (oráculo, spatial-portfolio/portfolio, routing 60 s, 8 iteraciones, bound 10 s)

| Campo | cell | expanded |
|---|---|---|
| plan.json objective = CLI = metrics.makespan = certificado | 144 | 282 |
| plan.execution_profile = report.execution_profile | SPATIOTEMPORAL_VALIDATED | SPATIOTEMPORAL_VALIDATED |
| plan.validation_report valid/executable | True/True | True/True |
| metrics.geometry_validated = report.geometry_validated | True | True |
| plan_digest(plan.json) = report = certificado = traza = bundle | sí | sí |
| CLI best_bound = certificado lower_bound_ticks | 51 | 74 |
| CLI gap = certificado gap.gap | 0.6458 | 0.7376 |
| CLI bound_method / bound_source | cp_sat_free_assignment_timing_relaxation / makespan_certificate.json | ídem |
| winning_stage (metadata = CLI) | anchored_event_repair | direct_connection_to_pickup |
| cp_sat_invoked (metadata = CLI) | True | True |
| solver_invoked (plan = CLI) | False | False |
| plan_hash/trace_hash iguales con PYTHONHASHSEED 1 y 2 | sí | sí |

## Compatibilidad

- `plan_hash` cambia respecto a P12-T04: la atestación sale del hash, y `winning_stage`/`cp_sat_invoked` son
  campos lógicos nuevos del metadata. Los bundles anteriores no autentican con el código nuevo; no se reescriben
  (`results/**` intacto).
- `plan.json` ya no existe para planes espaciales no ejecutables o sin incumbente (pasan a `unvalidated_plan.json`).
- La rama no espacial de `fms solve` (jobshop/fleet/handling) sigue escribiendo `plan.json` inválidos: fuera de
  alcance (P-27 parcial).
- `plan.json` atestado sigue sirviendo como `--warm-start` (spatial-portfolio/spatial-missions): `_Search.finish` devuelve siempre el plan sin atestación (`TEMPORAL_RELAXATION`, `validation_report` vacío); solo `verify_bundle` atesta.
- `spatial_bundle.json` guarda el plan validado sin atestación (lo fija `publish_spatial`, fichero prohibido);
  su identidad es la misma.

## Salida completa de check_labels.py

```text
PASS S0 tree has no state/
PASS E1 cell run1 exit 0 within 900s :: code=0 wall=24s 
PASS E2 cell run1 stdout is JSON
PASS P1 cell/cell_1 plan.json exists for an executable plan
PASS P2 cell/cell_1 no unvalidated_plan.json for an executable plan
PASS P3 cell/cell_1 CLI plan path is plan.json :: /tmp/p12t05_oracle_gd1bp_kq/cell_1/plan.json
PASS P4 cell/cell_1 plan_digest(plan.json) == report == certificate == trace == bundle plan
PASS P5 cell/cell_1 trace_hash == digest(trace.json)
PASS P6 cell/cell_1 report executable and SPATIOTEMPORAL_VALIDATED
PASS P7 cell/cell_1 plan.execution_profile == report :: SPATIOTEMPORAL_VALIDATED vs SPATIOTEMPORAL_VALIDATED
PASS P8 cell/cell_1 plan.validation_report valid+executable :: {'executable': True, 'piece_states': [], 'scope': 'FLEET_SPATIAL', 'valid': True, 'violations': []}
PASS P9 cell/cell_1 CLI/plan status FEASIBLE executable
PASS M1 cell/cell_1 objective == CLI == metrics.makespan == certificate makespan :: 144 144 144 144
PASS M2 cell/cell_1 metrics.geometry_validated == report.geometry_validated == True :: True
PASS E3 cell/cell_1 makespan <= 165 (D-02 guardrail) :: 144
PASS B1 cell/cell_1 certificate lower bound > 0 :: 51
PASS B2 cell/cell_1 CLI best_bound == certificate lower_bound_ticks (not 0.0) :: 51 vs 51
PASS B3 cell/cell_1 CLI gap == certificate gap.gap :: 0.6458333333333334 vs 0.6458333333333334
PASS B4 cell/cell_1 CLI bound_method/bound_source name the certificate bound :: cp_sat_free_assignment_timing_relaxation makespan_certificate.json
PASS W1 cell/cell_1 metadata.winning_stage == stage of returned incumbent :: anchored_event_repair vs anchored_event_repair
PASS W2 cell/cell_1 CLI winning_stage == metadata :: anchored_event_repair
PASS C1 cell/cell_1 metadata.cp_sat_invoked True and CP-SAT attempts recorded :: True attempts=True
PASS C2 cell/cell_1 CLI cp_sat_invoked == metadata :: True
PASS C3 cell/cell_1 CLI solver_invoked == plan.solver_invoked (no relabel)
PASS V1 cell/cell_1 fms verify plan.json valid
PASS E1 cell run2 exit 0 within 900s :: code=0 wall=26s 
PASS E2 cell run2 stdout is JSON
PASS P1 cell/cell_2 plan.json exists for an executable plan
PASS P2 cell/cell_2 no unvalidated_plan.json for an executable plan
PASS P3 cell/cell_2 CLI plan path is plan.json :: /tmp/p12t05_oracle_gd1bp_kq/cell_2/plan.json
PASS P4 cell/cell_2 plan_digest(plan.json) == report == certificate == trace == bundle plan
PASS P5 cell/cell_2 trace_hash == digest(trace.json)
PASS P6 cell/cell_2 report executable and SPATIOTEMPORAL_VALIDATED
PASS P7 cell/cell_2 plan.execution_profile == report :: SPATIOTEMPORAL_VALIDATED vs SPATIOTEMPORAL_VALIDATED
PASS P8 cell/cell_2 plan.validation_report valid+executable :: {'executable': True, 'piece_states': [], 'scope': 'FLEET_SPATIAL', 'valid': True, 'violations': []}
PASS P9 cell/cell_2 CLI/plan status FEASIBLE executable
PASS M1 cell/cell_2 objective == CLI == metrics.makespan == certificate makespan :: 144 144 144 144
PASS M2 cell/cell_2 metrics.geometry_validated == report.geometry_validated == True :: True
PASS E3 cell/cell_2 makespan <= 165 (D-02 guardrail) :: 144
PASS B1 cell/cell_2 certificate lower bound > 0 :: 51
PASS B2 cell/cell_2 CLI best_bound == certificate lower_bound_ticks (not 0.0) :: 51 vs 51
PASS B3 cell/cell_2 CLI gap == certificate gap.gap :: 0.6458333333333334 vs 0.6458333333333334
PASS B4 cell/cell_2 CLI bound_method/bound_source name the certificate bound :: cp_sat_free_assignment_timing_relaxation makespan_certificate.json
PASS W1 cell/cell_2 metadata.winning_stage == stage of returned incumbent :: anchored_event_repair vs anchored_event_repair
PASS W2 cell/cell_2 CLI winning_stage == metadata :: anchored_event_repair
PASS C1 cell/cell_2 metadata.cp_sat_invoked True and CP-SAT attempts recorded :: True attempts=True
PASS C2 cell/cell_2 CLI cp_sat_invoked == metadata :: True
PASS C3 cell/cell_2 CLI solver_invoked == plan.solver_invoked (no relabel)
PASS V1 cell/cell_2 fms verify plan.json valid
PASS E1 expanded run1 exit 0 within 900s :: code=0 wall=81s 
PASS E2 expanded run1 stdout is JSON
PASS P1 expanded/expanded_1 plan.json exists for an executable plan
PASS P2 expanded/expanded_1 no unvalidated_plan.json for an executable plan
PASS P3 expanded/expanded_1 CLI plan path is plan.json :: /tmp/p12t05_oracle_gd1bp_kq/expanded_1/plan.json
PASS P4 expanded/expanded_1 plan_digest(plan.json) == report == certificate == trace == bundle plan
PASS P5 expanded/expanded_1 trace_hash == digest(trace.json)
PASS P6 expanded/expanded_1 report executable and SPATIOTEMPORAL_VALIDATED
PASS P7 expanded/expanded_1 plan.execution_profile == report :: SPATIOTEMPORAL_VALIDATED vs SPATIOTEMPORAL_VALIDATED
PASS P8 expanded/expanded_1 plan.validation_report valid+executable :: {'executable': True, 'piece_states': [], 'scope': 'FLEET_SPATIAL', 'valid': True, 'violations': []}
PASS P9 expanded/expanded_1 CLI/plan status FEASIBLE executable
PASS M1 expanded/expanded_1 objective == CLI == metrics.makespan == certificate makespan :: 282 282 282 282
PASS M2 expanded/expanded_1 metrics.geometry_validated == report.geometry_validated == True :: True
PASS E3 expanded/expanded_1 makespan <= 285 (D-02 guardrail) :: 282
PASS B1 expanded/expanded_1 certificate lower bound > 0 :: 74
PASS B2 expanded/expanded_1 CLI best_bound == certificate lower_bound_ticks (not 0.0) :: 74 vs 74
PASS B3 expanded/expanded_1 CLI gap == certificate gap.gap :: 0.7375886524822695 vs 0.7375886524822695
PASS B4 expanded/expanded_1 CLI bound_method/bound_source name the certificate bound :: cp_sat_free_assignment_timing_relaxation makespan_certificate.json
PASS W1 expanded/expanded_1 metadata.winning_stage == stage of returned incumbent :: direct_connection_to_pickup vs direct_connection_to_pickup
PASS W2 expanded/expanded_1 CLI winning_stage == metadata :: direct_connection_to_pickup
PASS C1 expanded/expanded_1 metadata.cp_sat_invoked True and CP-SAT attempts recorded :: True attempts=True
PASS C2 expanded/expanded_1 CLI cp_sat_invoked == metadata :: True
PASS C3 expanded/expanded_1 CLI solver_invoked == plan.solver_invoked (no relabel)
PASS V1 expanded/expanded_1 fms verify plan.json valid
PASS E1 expanded run2 exit 0 within 900s :: code=0 wall=83s 
PASS E2 expanded run2 stdout is JSON
PASS P1 expanded/expanded_2 plan.json exists for an executable plan
PASS P2 expanded/expanded_2 no unvalidated_plan.json for an executable plan
PASS P3 expanded/expanded_2 CLI plan path is plan.json :: /tmp/p12t05_oracle_gd1bp_kq/expanded_2/plan.json
PASS P4 expanded/expanded_2 plan_digest(plan.json) == report == certificate == trace == bundle plan
PASS P5 expanded/expanded_2 trace_hash == digest(trace.json)
PASS P6 expanded/expanded_2 report executable and SPATIOTEMPORAL_VALIDATED
PASS P7 expanded/expanded_2 plan.execution_profile == report :: SPATIOTEMPORAL_VALIDATED vs SPATIOTEMPORAL_VALIDATED
PASS P8 expanded/expanded_2 plan.validation_report valid+executable :: {'executable': True, 'piece_states': [], 'scope': 'FLEET_SPATIAL', 'valid': True, 'violations': []}
PASS P9 expanded/expanded_2 CLI/plan status FEASIBLE executable
PASS M1 expanded/expanded_2 objective == CLI == metrics.makespan == certificate makespan :: 282 282 282 282
PASS M2 expanded/expanded_2 metrics.geometry_validated == report.geometry_validated == True :: True
PASS E3 expanded/expanded_2 makespan <= 285 (D-02 guardrail) :: 282
PASS B1 expanded/expanded_2 certificate lower bound > 0 :: 74
PASS B2 expanded/expanded_2 CLI best_bound == certificate lower_bound_ticks (not 0.0) :: 74 vs 74
PASS B3 expanded/expanded_2 CLI gap == certificate gap.gap :: 0.7375886524822695 vs 0.7375886524822695
PASS B4 expanded/expanded_2 CLI bound_method/bound_source name the certificate bound :: cp_sat_free_assignment_timing_relaxation makespan_certificate.json
PASS W1 expanded/expanded_2 metadata.winning_stage == stage of returned incumbent :: direct_connection_to_pickup vs direct_connection_to_pickup
PASS W2 expanded/expanded_2 CLI winning_stage == metadata :: direct_connection_to_pickup
PASS C1 expanded/expanded_2 metadata.cp_sat_invoked True and CP-SAT attempts recorded :: True attempts=True
PASS C2 expanded/expanded_2 CLI cp_sat_invoked == metadata :: True
PASS C3 expanded/expanded_2 CLI solver_invoked == plan.solver_invoked (no relabel)
PASS V1 expanded/expanded_2 fms verify plan.json valid
PASS D1 cell plan_hash and trace_hash equal in both runs
PASS A1 cell plan_digest ignores the attestation fields
PASS A2 cell unattested plan validates independently
PASS A3 cell logical mutation changes plan_digest
PASS A4 cell forged attestation on mutated plan is not executable
PASS A5 cell fms verify rejects forged plan :: rc=4
PASS A6 cell domain refuses: profile SPATIOTEMPORAL_VALIDATED with executable False
PASS A7 cell domain refuses: executable True with valid not True
PASS A8 cell domain refuses: executable True with profile TEMPORAL_RELAXATION
PASS A9 cell domain accepts the promoted plan.json
PASS D1 expanded plan_hash and trace_hash equal in both runs
PASS A1 expanded plan_digest ignores the attestation fields
PASS A2 expanded unattested plan validates independently
PASS A3 expanded logical mutation changes plan_digest
PASS A4 expanded forged attestation on mutated plan is not executable
PASS A5 expanded fms verify rejects forged plan :: rc=4
PASS A6 expanded domain refuses: profile SPATIOTEMPORAL_VALIDATED with executable False
PASS A7 expanded domain refuses: executable True with valid not True
PASS A8 expanded domain refuses: executable True with profile TEMPORAL_RELAXATION
PASS A9 expanded domain accepts the promoted plan.json
work dir: /tmp/p12t05_oracle_gd1bp_kq
RESULT PASS
```
