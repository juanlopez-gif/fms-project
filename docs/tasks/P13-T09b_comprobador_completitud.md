# P13-T09b — Comprobador independiente `order_wait`, adaptador de custodia y oráculo de completitud

Tarea FEATURE, riesgo CRITICAL (validador independiente y oráculo). Contrato
`~/fms_agent_runs/tasks/P13-T09b/contract.v1.json`; decisión D-04, Enmienda P13-T09 (y la Enmienda P13-T09b
añadida al final de D-04 con el formato exacto y los códigos).

## Qué se hizo

- `src/fms/validation/order_deadlock.py` (nuevo):
  - `verify_order_deadlock(instance, certificate, checkpoint)`: (1) `kind == 'order_wait'`, `schema_version == 1`
    y `tick == checkpoint['timestamp']`; autentica y retiene con `verify_hold` y repite el prefijo con
    `replay_prefix` (`History`). (2) Del estado repetido: `ORDER_WAIT_ACTIVE` si hay acciones en curso (siempre,
    aunque haya otros fallos) y `ORDER_WAIT_FUTURE_EVENT` si queda fin de ventana, de calendario o inicio
    planificado de una pendiente antes del horizonte. (3) `ORDER_WAIT_DIGEST` y `ORDER_WAIT_PENDING_MISMATCH`.
    (4) Recalcula por su cuenta, desde el plan certificado y la geometría de la instancia
    (`fms.validation.spatial`), las predecesoras inmediatas (i)/(ii) y las ocupaciones por AMR y su orden
    espacial nominal (a), y comprueba cada testigo (`resource`/`chain`, `interlock`, `clearance`).
    (5) `ORDER_WAIT_UNCOVERED` para toda pendiente sin testigo. `valid` solo sin diagnósticos; cualquier
    excepción por una entrada manipulada se convierte en `CERTIFICATE_MALFORMED` (nunca lanza).
  - `verify_custody_deadlock(instance, certificate, checkpoint)`: mismo arranque (autenticación, retención,
    repetición con `History`), `classify_dispatch_wait` sobre una vista del estado repetido (`state`, `jobs`,
    `vs`, `ms`, `bs` de `History`), excluyendo los trabajos cancelados (`cancelled_jobs`), y acepta solo si el
    certificado y el resultado repetido son `DEADLOCK` y los `closed_jobs` coinciden.
  - Independencia: no importa `fms.simulation.engine`, `plan_execution`, `local_repair`, `reoptimization`,
    `strategies`, `controller`, `state`, `replay` ni `fms.experiments`, no usa `importlib`/`__import__` y no
    construye el Engine, el Controller ni las ejecuciones. Usa `fms.validation.*`,
    `fms.simulation.perturbations` (`extended_instance`, `PerturbationConfig`) y, solo en el adaptador,
    `fms.simulation.diagnostics.classify_dispatch_wait`. El modelo de ocupaciones se reescribió desde el texto
    de D-04 (Enmienda P13-T07d2), sin reutilizar el interbloqueo de la simulación.
- `tools/p13_evaluation/completeness.py` (nuevo): `evaluate(results_dir, root='.')`, `run_verdict(instance, run,
  receipt)` y CLI. Regla de D-04: completa si y solo si el recibo guardado es `FEASIBLE` + `executable` +
  `verify_execution` acepta el `bundle`, o `DEADLOCK` + el comprobador (según `certificate.kind`) acepta otra
  vez el certificado guardado. El `status` del manifiesto no decide. Salida por ejecución y
  `COMPLETENESS PASS|FAIL n/m`; exit 0/1/2 (un manifiesto sin ejecuciones da 1: no prueba nada).
- `tools/p13_evaluation/README.md`: sección del oráculo de completitud.
- `docs/decisions/D-04-estrategias-replanificacion.md`: solo se añade al final «Enmienda P13-T09b» (formato y
  códigos). Los bytes de `e50dfd2` se conservan (`cmp` en verde).
- Tests: `tests/unit/test_order_deadlock_certificate.py` (13) y `tests/unit/test_p13_completeness_oracle.py` (6).

## Evidencia

Oráculo del Decisor (`~/fms_venv/bin/python -I ~/fms_agent_runs/tasks/P13-T09b/check_t09b.py <árbol>`),
exit 0, 47 líneas `PASS`, 0 `FAIL`, ≈ 21 s. Extracto:

```text
PASS A genuine order_wait accepted S0/delay_low/0
PASS A genuine order_wait accepted S2/delay_low/0
PASS A genuine order_wait accepted S0/delay_high/3
PASS B mutation rejected: M2 interlock edge already satisfied
PASS B mutation rejected: M3 certificate over a state with an action in progress
PASS B mutation rejected: plan altered under the declared digest
PASS C genuine custody certificate accepted
PASS C custody certificate with altered closed set rejected
PASS D verdict deadlock_order_bad_M4 == False
PASS D verdict M1_UNKNOWN == False
PASS D CLI exit 0 when every run is complete
PASS D CLI exit 1 when some run is not complete
PASS D CLI non-zero on the P13-T08 manifest (no receipts)
ORACLE PASS
```

Independencia (`check_independence.py <árbol>`), exit 0:

```text
STATIC PASS
CONTROL verify_hold without Engine PASS
DYNAMIC PASS
```

Tests nuevos: `env PYTHONPATH=$PWD/src ~/fms_venv/bin/python -m pytest -q -p no:cacheprovider
tests/unit/test_order_deadlock_certificate.py tests/unit/test_p13_completeness_oracle.py` → `19 passed`.
Cubren: certificado genuino aceptado (plan de `cell` resuelto en el test, S0 `delay_low` semilla 0), M2 (con
`release` arbitrario y con el verdadero), M3, digest y plan alterado, conjunto pendiente (falta, sobra una
terminada, duplicado), testigo inexistente/terminado/no predecesora/`kind` desconocido/AMR inexistente,
pendiente sin testigo, checkpoint/tick/kind manipulados, entradas malformadas sin excepción, testigo
`clearance` aceptado (AMR parado sobre la ruta) y rechazado (distancia por encima del umbral, `release`
incorrecto, acción que no es movimiento), adaptador de custodia con `copies(4)` aceptado y alterado rechazado;
completitud: FEASIBLE aceptado, M1 (UNKNOWN, TIMEOUT, INFEASIBLE, SAFE_STOP*, INVALID y manifiesto que
miente), FEASIBLE no ejecutable/manipulado/sin bundle/sin recibo, M4 (certificado recortado, falsificado,
ausente, y el comprobador se ejecuta siempre: con él sustituido por uno que rechaza, el DEADLOCK no cuenta) y
códigos 0/1/2 de la CLI.

Mutaciones propias del comprobador (aplicadas y revertidas): quitar la comprobación `ORDER_WAIT_ACTIVE`, la de
distancia de `clearance` o la de predecesora inmediata hace fallar los tests. Quitar solo «arista
incumplida» del testigo (a) no cambia ningún veredicto: es redundante con «`release` pendiente» (si el otro
AMR ya dejó la ocupación, su liberación ya empezó o terminó y no es pendiente). Se conserva como defensa.

Suite completa (`~/fms_prompts/fms/tools/run_suite.sh`, desde la raíz del árbol): `1775 passed in 839.10s`,
exit 0.

## Riesgos y límites

- Umbral de `clearance`: estrictamente menor que la suma de radios y márgenes (texto del contrato y de D-04),
  mientras el interbloqueo (c) de S0 bloquea con distancia ≤ suma + tolerancia. Una parada bloqueada solo en la
  franja [suma, suma + tolerancia] no sería certificable con `clearance` (queda `UNKNOWN`, lado seguro). No se
  midió en `expanded` (`J11 MOVE 2`); P13-T09c/P13-T08b lo verán.
- (a) y (c) solo se aceptan si la configuración declara alguna perturbación, igual que el interbloqueo de S0;
  sin ella solo valen (i)/(ii).
- La pose del AMR parado para `clearance` es `checkpoint['positions']`, que `verify_checkpoint` autentica
  contra las trayectorias guardadas.
- El certificado prueba que la POLÍTICA no tiene continuación desde la parada, nunca que la instancia sea
  infactible.

## Hallazgos

Ninguno nuevo bloqueante. Ver la sección NEW FINDINGS del informe del Implementador.

## Continuación P13-T09b2

- **Motivo del rediseño.** El contrato de P13-T09b fijaba `complexity_budget.max_new_cli_flags = 0`, incompatible
  con la CLI exigida de `tools/p13_evaluation/completeness.py` y con el propio oráculo (que la llama con
  `--root`). El Decisor verificó el defecto y P13-T09b2 sube el presupuesto a 1, acotando qué flag es: el
  único flag nuevo del diff es `--root` de `tools/p13_evaluation/completeness.py`; la CLI `fms`
  (`src/fms/cli.py`) no cambia y no tiene flags nuevos. Ningún criterio se relaja.
- **Trabajo adoptado.** Se parte del commit `b0348a9` sin reescribirlo; esta continuación solo añade esta
  sección (ningún cambio de código).
- **Oráculos ejecutados desde `~/fms_agent_runs/tasks/P13-T09b2/`** (sha256 comprobados con `SHA256SUMS`), en un
  worktree limpio de la rama:
  - `check_t09b.py` → `ORACLE PASS`, exit 0.
  - `check_independence.py` → `STATIC PASS`, `CONTROL verify_hold without Engine PASS`, `DYNAMIC PASS`, exit 0.
- **Suite completa** (`~/fms_prompts/fms/tools/run_suite.sh`): sobre el código de `b0348a9` (idéntico al de esta
  rama) dio `1775 passed`, exit 0 (sección anterior). La nueva ejecución lanzada en esta continuación no había
  terminado al cerrar la sesión del Implementador; el controlador y el Verificador la vuelven a ejecutar.

### Continuación P13-T09b2 — ciclo 2 (tests que aíslan cada rechazo)

- **Motivo.** El Verificador del ciclo 1 inyectó debilitamientos en el comprobador (quitar una comprobación de la
  lista de rechazos) y diez sobrevivían a los tests y al oráculo: V2 (evento futuro), V5 (predecesora inmediata
  ya terminada), V8 (arista (a) inexistente), V9 (`release` de la arista (a)), V13 (`HOLD_INVALID`), V16
  (estado repetido de custodia no DEADLOCK), V24 ((a)/(c) sin perturbación declarada), V25 (testigo de una acción
  no pendiente), V26 (`ORDER_WAIT_STATE_MISMATCH`) y V27 (umbral estricto de `clearance`). El código del
  comprobador no cambia: solo se añaden diez tests en `tests/unit/test_order_deadlock_certificate.py`, cada uno
  rompe una sola condición y exige exactamente su código (o, para V24, el mismo testigo aceptado bajo
  `delay_low` y rechazado bajo una configuración nominal toda a cero en el mismo tick). `HOLD_INVALID` se
  provoca sustituyendo en el test `verify_hold` por uno que conserva `checkpoint_valid=True` y devuelve
  `valid=False`.
- **Mutante equivalente.** V7 (quitar «arista no dejada», M2) es equivalente: `release == occ.release(v, i)` y
  `release ∈ pending` ya implican que la ocupación no se ha dejado. El test M2 lo documenta y no se presenta como
  prueba aislada de esa cláusula.
- **Resultado de las mutaciones** (script del Verificador `verify_c1_evidence/mutate.py`, solo tests): V2, V5,
  V8, V9, V13, V16, V24, V25, V26 y V27 → `tests KILL`; V7 → sobrevive (equivalente).
- **Suite completa** (`run_suite.sh`, worktree limpio de la rama): `1785 passed`, exit 0.
- **Oráculos** desde `~/fms_agent_runs/tasks/P13-T09b2/`: `check_t09b.py` → `ORACLE PASS`, exit 0;
  `check_independence.py` → `STATIC PASS`, `CONTROL verify_hold without Engine PASS`, `DYNAMIC PASS`, exit 0.
- **Pendiente para el Decisor** (hallazgo P13-T09b2-V-NF1 del Verificador): el comprobador no ata el plan del
  certificado al de la ejecución (un plan sustituto con digest recalculado se acepta). La letra del contrato y de
  D-04 solo exige `plan_digest(plan) == plan_digest`, y el contrato prohíbe reescribir el trabajo adoptado más
  allá de lo necesario; no se cambia aquí.

### Continuación P13-T09b2 — ciclo 3 (eventos futuros tardíos y definición de la arista (a))

- **Motivo.** El Verificador del ciclo 2 (51 mutantes) halló cuatro debilitamientos no equivalentes que
  sobrevivían: N9/N10 (fin de ventana de indisponibilidad o de calendario de máquina como evento futuro) y
  N24/N23 (la arista (a) exige choque espacial y orden en el tiempo nominal). El comprobador no cambia.
- **Tests nuevos.** `test_isolated_late_unavailability_end_is_a_future_event[window|calendar]`: S0 con
  `[399, 400)` en M0 (configuración o calendario); en cada espera ociosa el certificado genuino da exactamente
  `ORDER_WAIT_FUTURE_EVENT` y tras el fin se acepta. `test_isolated_interlock_edge_needs_spatial_clash_and_nominal_order`:
  testigos (a) no dejados con `release` correcto y pendiente, (A) ordenados sin choque o (B) con choque pero
  solapados (geometría recalculada en el test): todos rechazados.
- **Mutaciones** (`verify_c2_evidence/mutate.py`, ruta adaptada): N9, N10, N23, N24 → `tests KILL`.
