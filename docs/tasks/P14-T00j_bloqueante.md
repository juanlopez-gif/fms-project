# P14-T00j — D-05 bloqueante en el validador independiente de planes

Tarea P14-T00j (FEATURE, riesgo CRITICAL), base `main` e451468. Invariantes: INV-013 (pasa a
`implemented+verified`) e INV-007 (el validador independiente gana una comprobación bloqueante).

## Cambio

`check_arm_separation(instance)` (`src/fms/validation/arm_separation.py`, sin cambios: misma regla, sin épsilon,
la marca pre_rule no exime) se llama en los tres puntos donde el validador independiente decide `executable`
(los del parche de sonda `docs/tasks/P14-T00h_blocking.patch`), con import a nivel de módulo:

| Punto | Fichero | Efecto con violaciones |
|---|---|---|
| `spatial_replay` | `src/fms/simulation/spatial_replay.py` | cada violación va a `report['diagnostics']`; `valid=spatial['valid'] and not diagnostics` → `executable=false`, `status=SPATIAL_INVALID` |
| `verify_bundle` | `src/fms/simulation/spacetime_replay.py` | las violaciones van a `diagnostics` y `valid=... and not arm_violations` → `executable=false`, `status=SPATIAL_INVALID` |
| `verify_execution` | `src/fms/validation/perturbations.py` | las violaciones van a `diagnostics`; `valid=not diagnostics` → `valid=false`, `executable=false`, `status=PERTURBATION_INVALID` |

Cada diagnostic es el dict de `check_arm_separation`: `code='ARM_SEPARATION'`, `arm_a`, `arm_b`, `distance`,
`minimum`, `message`. Con 0 violaciones la lista añadida es vacía: los informes (executable, status y
diagnostics) son idénticos a los de antes (lo comprueban los tests de control de
`tests/unit/test_arm_separation_plan.py`, `check_t00j.py` sobre p6_joint_d05 y la suite completa, que fija
planes, digests y makespans de las instancias que cumplen). `arm_separation.py` no se ha tocado y sigue sin
importar `fms.scheduling`, `fms.routing` ni `fms.layout`.

Las salidas tempranas que ya eran no ejecutables (`TEMPORAL_INVALID`, `BUDGET_EXHAUSTED`) no cambian: siguen con
`executable=false` y no añaden ARM_SEPARATION (igual que el parche de sonda).

## Oráculos

Salida de `~/fms_venv/bin/python /home/isecapstone/fms_agent_runs/tasks/P14-T00j/check_t00j.py` en la raíz del
árbol (commit de código 6f26530):

```
control p6_joint_d05: {'verify_bundle': ('OPTIMAL', True, False), 'local_dispatch': ('FEASIBLE', True, False)}
pre-rule p6_joint: {'verify_bundle': ('OPTIMAL', False, True), 'local_dispatch': ('INVALID', False, True)}
ORACLE PASS
```

Salida de `sh /home/isecapstone/fms_agent_runs/tasks/P14-T00j/check_enum_diff.sh`:

```
ENUM DIFF PASS
```

## Test nuevo: `tests/unit/test_arm_separation_plan.py` (mutación)

Mutación: se agranda el `reach` de un brazo (posiciones intactas) hasta incumplir la regla y se regenera el plan
con el escritor del proyecto cuando el plan depende de la instancia.

- `spatial_replay`: `p5_spatial.yaml` + `p5_spatial_plan.json` es executable; con `r1.reach=7.0` (distancia 9.0 =
  7.0 + 2.0, **límite exacto**, sin tolerancia) y con `r1.reach=8.0` el mismo plan (solo cambia `instance_hash`)
  da `executable=false`, diagnostics exactamente `{ARM_SEPARATION}` y las parejas r1–r_source y r1–r_sink.
- `verify_bundle`: `p6_joint_d05.json` resuelto con `fms.routing.spacetime_model.solve` es executable; con
  `R0.reach=1.5` el plan regenerado (OPTIMAL) da `executable=false` con solo ARM_SEPARATION (pareja R0–R_source).
  También por el despacho local (`fms.experiments.local.dispatch`, que certifica con `verify_bundle`).
- `verify_execution`: el controlador sembrado (`fms.simulation.controller.run`) sobre `p6_joint_d05` da un
  bundle que `verify_execution` acepta (`valid` y `executable` true); con `R0.reach=1.5` da `INVALID`, y
  `verify_execution` del bundle devuelve `valid=false`, `executable=false`, `PERTURBATION_INVALID` y solo
  ARM_SEPARATION.

Comprobado sobre la base (src revertido con `git stash`): los 5 tests de rechazo fallan y los 3 de control pasan.

## Diff de los ficheros de test KEEP_PRE_RULE y justificación

Ningún test se borra, salta ni renombra; las parametrizaciones (`seed` 0..7, `[False/True]`, yaw) se
conservan. Ningún valor esperado cambia de valor.

1. `tests/unit/test_spacetime_enumeration.py` (fichero oráculo, AGENTS.md §8): solo las dos líneas
   `assert verify_bundle(instance,plan)['report']['executable']` se sustituyen por dos líneas cada una que asertan
   `not executable` y un diagnostic `ARM_SEPARATION` (idéntico a la fixture `enum_good.py` del Decisor). Los
   asserts de valor (`==expected`), los parametrize y el oráculo (12,4) quedan byte a byte (ENUM DIFF PASS).
2. `tests/integration/test_experiments.py::test_coordinated_arm_choice_changes_service_without_resource_change`
   (p6_joint): en lugar de `checked_local` (que exige FEASIBLE y executable) un ayudante local `rejected_local`
   exige `status=='INVALID'`, `executable` false en el recibo y en el informe del bundle, y ARM_SEPARATION en
   ambos diagnostics. El valor 14/12 sigue observable en el plan devuelto (no verificado): el assert
   `local['objective']==14 and coordinated['objective']==12` pasa a `local['plan']['objective']==14 and
   coordinated['plan']['objective']==12` (mismos valores; el recibo ya no expone `objective`, que es `None`
   cuando el plan no es executable). Se conservan los asserts de la elección de brazo (A_slow / R_source),
   `solver_invoked` y `resource_signature`.
3. `tests/integration/test_plan_execution.py` (fixture `canonical_pre_rule`, cell.yaml): la fixture pasa a
   `_solve_rejected`, que exige que `fms solve --profile spatial-portfolio` termine con **exit 4** sin
   `plan.json`, con `unvalidated_plan.json` no executable, y extrae de su `metadata` un candidato FEASIBLE de la
   búsqueda cuyos únicos diagnostics son ARM_SEPARATION (la causa del rechazo), que también escribe a fichero.
   - `test_unsafe_hold_is_detected_and_published_invalid`: `verify_bundle` del candidato da no executable con
     diagnostics exactamente `{ARM_SEPARATION}`, y `run_plan(instance, plan, UNSAFE)` lanza
     `ValueError('plan is not executable: … ARM_SEPARATION …')` antes de ejecutar.
   - `test_cli_publishes_unsafe_hold_with_exit_4`: el exit 4 es ahora el de `solve` en la fixture; `simulate
     --plan <candidato> --perturbations unsafe` sale con 2 (rechazo de entrada), no publica nada, nombra
     ARM_SEPARATION y "not executable", y la salida es idéntica en las dos ejecuciones (u1, u2).
4. `tests/integration/test_transport_delay.py::test_plan_multi_vehicle_outcome_is_honest[seed 0..7]` (fixture
   `canonical_pre_rule`, cell.yaml, misma `_solve_rejected`): para cada semilla, `run_plan` con el retraso de
   transporte uniforme 0..3 lanza `ValueError` con `plan is not executable … ARM_SEPARATION`; el desenlace honesto
   es el rechazo. `@pytest.mark.parametrize('seed', range(8))` se conserva.

### Asserts retirados (ya no observables) y cobertura que se pierde

Con el rechazo no hay ejecución del plan sobre cell.yaml: no existen recibo de parada, checkpoint ni traza.

- `test_unsafe_hold_is_detected_and_published_invalid`: se retiran los asserts sobre `SAFE_STOP_FAILED`, la
  parada en t=5 por `action:["J3",null,"C_source"]`, el `engine_violation` `LOCATION_CAPACITY` en t=6,
  `drained`/`drained_at`, el checkpoint (t=5, acciones activas, `pending_segments`), `safe_stop_report ==
  verify_hold`, `verify_checkpoint` inválido y el determinismo del recibo. **Cobertura perdida
  (P14-T00g5f-NF1):** el caso de referencia de drenaje inseguro (P13-T02c) no tiene ya instancia conforme que lo
  reproduzca; `verify_hold`/`verify_checkpoint` sobre un hold inseguro quedan sin test de extremo a extremo.
- `test_cli_publishes_unsafe_hold_with_exit_4`: se retiran los asserts sobre `rejected_checkpoint.json`,
  `actual_trace.json` (`SAFE_STOP_FAILED`), `safe_stops.jsonl` (`PLAN_DEVIATION`), `replay_report.json`
  (`valid` false e igual a `verify_hold`) y la igualdad byte a byte de esos artefactos entre u1 y u2.
  **Cobertura perdida (P14-T00g5f-NF1):** la publicación por CLI de un hold inseguro con exit 4.
- `test_plan_multi_vehicle_outcome_is_honest`: se retiran los asserts sobre `safe_stop_report == verify_hold`,
  la ausencia de falsas causas `ACTION_LINK/ACTION_COVERAGE/CONTINUITY`, `SAFE_STOP` vs `SAFE_STOP_FAILED` con
  causa física, la pertenencia de cada `pending_segment` a un movimiento activo de su vehículo y, para seed 4,
  dos movimientos retenidos con `VEHICLE_COLLISION`. **Cobertura perdida (P14-T00g5d-NF1):** la regresión de
  P13-T04v (validador de hold con dos movimientos retenidos de vehículos distintos) queda sin caso de extremo a
  extremo. La constante `FALSE_CAUSES` queda en el fichero sin uso.
- `test_coordinated_arm_choice_changes_service_without_resource_change`: no se retira ningún assert de valor
  (14/12 se lee del plan); se pierde que esos valores procedan de un plan verificado.

### Diff completo (base e451468 → commit de código)

```diff
diff --git a/tests/integration/test_experiments.py b/tests/integration/test_experiments.py
index 2462d7a..66a21c2 100644
--- a/tests/integration/test_experiments.py
+++ b/tests/integration/test_experiments.py
@@ -48,8 +48,16 @@ def test_coordinated_arm_choice_changes_service_without_resource_change():
     data=load_instance(ROOT/'instances/tiny/p6_joint.json').model_dump();data['horizon']=30
     slow=deepcopy(data['arms'][1]);slow.update(id='A_slow',position=[0.5,1.8],service_duration=3.)
     data['arms'].append(slow);instance=Instance.model_validate(data)
-    local=checked_local(instance);coordinated=checked_local(instance,arms='coordinated')
-    assert local['objective']==14 and coordinated['objective']==12
+    # P14-T00j (D-05 blocking): p6_joint violates arm separation, so the independent validator rejects
+    # both plans (KEEP_PRE_RULE); the dispatch decisions and the plan objectives are still exposed.
+    def rejected_local(**kw):
+        r=dispatch(instance,root=ROOT,code_snapshot=CODE,max_seconds=4.,**kw)
+        assert r['status']=='INVALID' and not r['executable'] and not r['bundle']['report']['executable']
+        assert any(d['code']=='ARM_SEPARATION' for d in r['diagnostics'])
+        assert any(d['code']=='ARM_SEPARATION' for d in r['bundle']['report']['diagnostics'])
+        return r
+    local=rejected_local();coordinated=rejected_local(arms='coordinated')
+    assert local['plan']['objective']==14 and coordinated['plan']['objective']==12
     assert local['partial_actions'][0]['resources'][-1]['id']=='A_slow'
     assert coordinated['partial_actions'][0]['resources'][-1]['id']=='R_source'
     assert coordinated['coordination_seed']['metadata']['solver_invoked']
diff --git a/tests/integration/test_plan_execution.py b/tests/integration/test_plan_execution.py
index 795c3ab..c16b41c 100644
--- a/tests/integration/test_plan_execution.py
+++ b/tests/integration/test_plan_execution.py
@@ -7,6 +7,7 @@ from fms.cli import main, load_instance
 from fms.simulation.plan_execution import plan_actions, run_plan
 from fms.validation.perturbations import verify_checkpoint, verify_execution, verify_hold
 from fms.validation.spacetime import plan_digest
+from fms.simulation.spacetime_replay import verify_bundle
 
 ROOT = Path(__file__).resolve().parents[2]
 CELL = ROOT / 'instances/demo/cell_d05.yaml'
@@ -35,9 +36,39 @@ def canonical(tmp_path_factory):
     return _solve(tmp_path_factory, CELL)
 
 
+def _solve_rejected(tmp_path_factory, path):
+    """P14-T00j (D-05 blocking): solve on a pre-rule instance publishes no plan (exit 4).
+
+    Returns the instance, a FEASIBLE candidate of the search whose only validation diagnostics are
+    ARM_SEPARATION (the cause of the rejection) and that candidate written to a file."""
+    out = tmp_path_factory.mktemp('plan') / 'solve'
+    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
+                 '--instance', str(path), '--out', str(out)]) == 4
+    assert not (out / 'plan.json').exists()
+    unvalidated = json.loads((out / 'unvalidated_plan.json').read_text())
+    assert not unvalidated['validation_report']['executable']
+    found = []
+
+    def walk(node):
+        if isinstance(node, dict):
+            codes = {d.get('code') for d in node.get('diagnostics') or [] if isinstance(d, dict)}
+            if isinstance(node.get('candidate'), dict) and codes == {'ARM_SEPARATION'}:
+                found.append(node['candidate'])
+            for value in node.values():
+                walk(value)
+        elif isinstance(node, list):
+            for value in node:
+                walk(value)
+    walk(unvalidated['metadata'])
+    assert found, 'no search candidate rejected only by ARM_SEPARATION'
+    plan_path = out / 'arm_separation_candidate.json'
+    plan_path.write_text(json.dumps(found[0]))
+    return load_instance(path), found[0], plan_path
+
+
 @pytest.fixture(scope='module')
 def canonical_pre_rule(tmp_path_factory):
-    return _solve(tmp_path_factory, CELL_PRE_RULE)
+    return _solve_rejected(tmp_path_factory, CELL_PRE_RULE)
 
 
 def _planned(plan):
@@ -138,51 +169,28 @@ def test_cli_publishes_and_rejects(canonical, tmp_path):
 
 
 def test_unsafe_hold_is_detected_and_published_invalid(canonical_pre_rule):
+    # P14-T00j (D-05 blocking): cell.yaml violates arm separation (KEEP_PRE_RULE), so the independent
+    # validator rejects the plan before any execution; the unsafe-hold case is no longer reachable.
     instance, plan, _ = canonical_pre_rule
-    receipt = run_plan(instance, plan, UNSAFE)
-    assert receipt['status'] == 'SAFE_STOP_FAILED' and not receipt['executable'] and 'bundle' not in receipt
-    trace = receipt['actual_trace']
-    assert trace['status'] == 'SAFE_STOP_FAILED' and _starts_on_plan(trace, plan)
-    (stop,) = receipt['safe_stops']
-    late = 'action:["J3",null,"C_source"]'
-    assert stop['reason'].startswith('PLAN_DEVIATION') and late in stop['reason'] and stop['timestamp'] == 5
-    assert all(e['timestamp'] < stop['timestamp'] for e in trace['events'] if e['type'] == 'START')
-    # The engine rejected the drain at t=6; the diagnostic is kept in the PLAN_DEVIATION record.
-    violation = stop['engine_violation']
-    assert violation['code'] == 'LOCATION_CAPACITY' and violation['timestamp'] == 6 and 'LOCATION_CAPACITY' in stop['reason']
-    assert stop['drained'] is False and stop['drained_at'] == 5
-    # Checkpoint of the last accepted state: unfinished actions are still active, moves keep their segments.
-    checkpoint = receipt['checkpoint']
-    assert checkpoint['timestamp'] == 5 and late in checkpoint['state']['active']
-    moving = [a for a in checkpoint['state']['active'].values() if a['type'] in {'MOVE', 'EMPTY_MOVE'}]
-    assert moving and checkpoint['pending_segments']
-    assert {s['action_id'] for s in checkpoint['pending_segments']} == {'timeline/' + a['id'] for a in moving}
-    report = receipt['safe_stop_report']
-    assert report['valid'] is False and report == verify_hold(instance, checkpoint)
-    assert verify_checkpoint(instance, checkpoint)['valid'] is False and checkpoint['stopped'] is False
-    again = run_plan(instance, plan, UNSAFE)
-    for key in ('actual_trace', 'checkpoint', 'safe_stops', 'safe_stop_report', 'commands', 'observations'):
-        assert json.dumps(again[key], sort_keys=True) == json.dumps(receipt[key], sort_keys=True)
-
-
-def test_cli_publishes_unsafe_hold_with_exit_4(canonical_pre_rule, tmp_path):
-    instance, _, plan_path = canonical_pre_rule
+    report = verify_bundle(instance, plan)['report']
+    assert not report['executable'] and {d['code'] for d in report['diagnostics']} == {'ARM_SEPARATION'}
+    with pytest.raises(ValueError, match='plan is not executable.*ARM_SEPARATION'):
+        run_plan(instance, plan, UNSAFE)
+
+
+def test_cli_publishes_unsafe_hold_with_exit_4(canonical_pre_rule, tmp_path, capsys):
+    # P14-T00j (D-05 blocking): the solve of the fixture already exited 4 without plan.json; simulate
+    # rejects the candidate (exit 2, nothing published) and names ARM_SEPARATION, deterministically.
+    _, _, plan_path = canonical_pre_rule
     unsafe = tmp_path / 'unsafe.json'; unsafe.write_text(json.dumps(UNSAFE))
-    outs = []
+    capsys.readouterr()
+    errors = []
     for name in ('u1', 'u2'):
         out = tmp_path / name
         assert main(['simulate', '--instance', str(CELL_PRE_RULE), '--plan', str(plan_path), '--perturbations', str(unsafe),
-                     '--out', str(out)]) == 4
-        outs.append(out)
-    out = outs[0]
-    assert (out / 'rejected_checkpoint.json').exists() and not (out / 'checkpoint.json').exists()
-    assert not (out / 'perturbation_bundle.json').exists()
-    for name in ('actual_trace.json', 'safe_stops.jsonl', 'commands.jsonl', 'observations.jsonl', 'replay_report.json'):
-        assert (out / name).exists(), name
-    assert json.loads((out / 'actual_trace.json').read_text())['status'] == 'SAFE_STOP_FAILED'
-    report = json.loads((out / 'replay_report.json').read_text())
-    assert report['valid'] is False
-    assert report == verify_hold(instance, json.loads((out / 'rejected_checkpoint.json').read_text()))
-    assert 'PLAN_DEVIATION' in (out / 'safe_stops.jsonl').read_text()
-    for name in ('actual_trace.json', 'safe_stops.jsonl', 'rejected_checkpoint.json', 'replay_report.json'):
-        assert (outs[0] / name).read_bytes() == (outs[1] / name).read_bytes(), name
+                     '--out', str(out)]) == 2
+        assert not out.exists() or not any(out.iterdir())
+        captured = capsys.readouterr()
+        errors.append(captured.out + captured.err)
+    assert 'ARM_SEPARATION' in errors[0] and 'not executable' in errors[0]
+    assert errors[0] == errors[1]
diff --git a/tests/integration/test_transport_delay.py b/tests/integration/test_transport_delay.py
index 78decee..8597f45 100644
--- a/tests/integration/test_transport_delay.py
+++ b/tests/integration/test_transport_delay.py
@@ -226,9 +226,40 @@ def canonical(tmp_path_factory):
     return _solve(tmp_path_factory, CELL)
 
 
+def _solve_rejected(tmp_path_factory, path):
+    """P14-T00j (D-05 blocking): solve on a pre-rule instance publishes no plan (exit 4).
+
+    Returns the instance, a FEASIBLE candidate of the search whose only validation diagnostics are
+    ARM_SEPARATION (the cause of the rejection) and that candidate written to a file."""
+    from fms.cli import main
+    out = tmp_path_factory.mktemp('plan') / 'solve'
+    assert main(['--root', str(ROOT), 'solve', '--profile', 'spatial-portfolio', '--portfolio-strategy', 'portfolio',
+                 '--instance', str(path), '--out', str(out)]) == 4
+    assert not (out / 'plan.json').exists()
+    unvalidated = json.loads((out / 'unvalidated_plan.json').read_text())
+    assert not unvalidated['validation_report']['executable']
+    found = []
+
+    def walk(node):
+        if isinstance(node, dict):
+            codes = {d.get('code') for d in node.get('diagnostics') or [] if isinstance(d, dict)}
+            if isinstance(node.get('candidate'), dict) and codes == {'ARM_SEPARATION'}:
+                found.append(node['candidate'])
+            for value in node.values():
+                walk(value)
+        elif isinstance(node, list):
+            for value in node:
+                walk(value)
+    walk(unvalidated['metadata'])
+    assert found, 'no search candidate rejected only by ARM_SEPARATION'
+    plan_path = out / 'arm_separation_candidate.json'
+    plan_path.write_text(json.dumps(found[0]))
+    return load_instance(path), found[0], plan_path
+
+
 @pytest.fixture(scope='module')
 def canonical_pre_rule(tmp_path_factory):
-    return _solve(tmp_path_factory, CELL_PRE_RULE)
+    return _solve_rejected(tmp_path_factory, CELL_PRE_RULE)
 
 
 def test_plan_execution_with_transport_delay(canonical, tmp_path):
@@ -272,29 +303,11 @@ FALSE_CAUSES = ('ACTION_LINK', 'ACTION_COVERAGE', 'CONTINUITY')
 
 @pytest.mark.parametrize('seed', range(8))
 def test_plan_multi_vehicle_outcome_is_honest(canonical_pre_rule, seed):
-    """Several vehicles under --plan: the hold is valid (verify_hold) or SAFE_STOP_FAILED for a physical cause only.
+    """Several vehicles under --plan on the pre-rule demo: the outcome is honest, i.e. rejected.
 
-    With two or more active movements retained, the validator (fixed in P13-T04v) checks each movement against
-    its own vehicle's pending segments, so no false ACTION_LINK / ACTION_COVERAGE / CONTINUITY appears.
+    P14-T00j (D-05 blocking): cell.yaml violates arm separation (KEEP_PRE_RULE), so the independent validator
+    rejects every plan before execution, whatever the seeded transport delay; no hold is ever published.
     """
     instance, plan, _ = canonical_pre_rule
-    receipt = run_plan(instance, plan, {'seed': seed, 'transport': {'distribution': 'uniform', 'minimum': 0, 'maximum': 3}})
-    assert not receipt['executable'] and 'bundle' not in receipt
-    report = receipt['safe_stop_report']
-    assert report == verify_hold(instance, receipt['checkpoint'])
-    text = json.dumps(report['diagnostics'])
-    assert not any(code in text for code in FALSE_CAUSES), text
-    if report['valid']:
-        assert receipt['status'] == 'SAFE_STOP'
-    else:
-        assert receipt['status'] == receipt['actual_trace']['status'] == 'SAFE_STOP_FAILED'
-        assert 'COLLISION' in text or 'CAPACITY' in text
-    pending = receipt['checkpoint']['pending_segments']
-    active = receipt['checkpoint']['state']['active']
-    # Every pending segment belongs to an active movement of its own vehicle.
-    for s in pending:
-        assert s['vehicle_id'] in {a.get('vehicle_id') for a in active.values()}
-    if seed == 4:
-        # The case behind the P13-T04b contract defect: two active movements retained, physical cause only.
-        assert len({s['vehicle_id'] for s in pending}) >= 2
-        assert receipt['status'] == 'SAFE_STOP_FAILED' and 'VEHICLE_COLLISION' in text
+    with pytest.raises(ValueError, match='plan is not executable.*ARM_SEPARATION'):
+        run_plan(instance, plan, {'seed': seed, 'transport': {'distribution': 'uniform', 'minimum': 0, 'maximum': 3}})
diff --git a/tests/unit/test_spacetime_enumeration.py b/tests/unit/test_spacetime_enumeration.py
index 0f00dfa..8d20b89 100644
--- a/tests/unit/test_spacetime_enumeration.py
+++ b/tests/unit/test_spacetime_enumeration.py
@@ -301,7 +301,8 @@ def test_complete_decimal_inputs_define_geometry_ticks_without_float_quotient_lo
     plan=solve(instance,graphs=graphs,root=ROOT)
     assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==expected
     from fms.simulation.spacetime_replay import verify_bundle
-    assert verify_bundle(instance,plan)['report']['executable']
+    report=verify_bundle(instance,plan)['report']
+    assert not report['executable'] and any(d.get('code')=='ARM_SEPARATION' for d in report['diagnostics'])
 
 @pytest.mark.parametrize('small_angle',[5e-11,5e-10])
 def test_oriented_automata_have_same_declared_angular_resolution(small_angle):
@@ -329,7 +330,8 @@ def test_service_yaw_uses_declared_orientation_tolerance(required_yaw,expected):
     plan=solve(instance,graphs=graphs,root=ROOT)
     assert plan.status=='OPTIMAL' and (plan.objective,plan.movement_objective)==expected
     from fms.simulation.spacetime_replay import verify_bundle
-    assert verify_bundle(instance,plan)['report']['executable']
+    report=verify_bundle(instance,plan)['report']
+    assert not report['executable'] and any(d.get('code')=='ARM_SEPARATION' for d in report['diagnostics'])
 
 
 def two_jobs(horizon,jobs=2):
```

## Rutas no cubiertas

Medido sobre el árbol de esta tarea (y la base con `git stash` de `src/`) con
`instances/perturbations/portable_cell.json`, que incumple D-05 (R0–R_source y R0–R_sink: 2,022 < 3,00000001,
registrada pre_rule):

- **custodia** (P14-T00g4e-NF1; `fms.simulation.controller.run` + `verify_custody_deadlock`): con 4 copias del
  trabajo de portable_cell.json el controlador certifica `DEADLOCK` con `executable=false`, `plan=None` y sin
  bundle, tanto en portable_cell.json como en portable_cell_d05.json. La ruta de custodia solo certifica
  DEADLOCK, nunca executable=true; cuando la ejecución se completa, el recibo sale de `verify_execution`, que ya
  es bloqueante. **No puede declararse executable=true sobre una instancia que incumple.** Sin hallazgo.
- **replan** (P14-T00g2-NF2; `simulate --replan` sobre portable_cell.json, `tests/integration/test_physical_audit.py`):
  `fms simulate --instance instances/perturbations/portable_cell.json --replan --perturbations {"seed": 3}` daba en
  la base `FEASIBLE`, `executable: true`, exit 0; con esta tarea da `INVALID`, `executable: false`, exit 4 (y
  `nominal_status` INVALID en `receipt.json`). `controller.run` sobre portable_cell.json con `{}`, `{"seed":3}`
  y `{"seed":3,"process":uniforme 0..2}` da `INVALID`, executable false, diagnostics solo ARM_SEPARATION; sobre
  portable_cell_d05.json, `FEASIBLE` executable true. El modo replan certifica con `verify_execution`, que ahora
  es bloqueante. **No puede declararse executable=true sobre una instancia que incumple.** Sin hallazgo.

Otras rutas observadas: `run_plan` (hold y shift) pasa por `validate_input`, que exige `verify_bundle`
executable, y se rechaza antes de ejecutar; `fms solve --profile spatial-portfolio` sobre cell.yaml no retiene
ningún candidato (los validados se rechazan con ARM_SEPARATION) y sale con 4 sin `plan.json`; `fms spatial-replay` usa `spatial_replay` o
`verify_bundle`; `portability` usa `verify_execution`. No se ha encontrado ninguna ruta que declare
executable=true sobre una instancia que incumple.

## Suite completa

`~/fms_prompts/fms/tools/run_suite.sh -p no:cacheprovider -q` desde la raíz del árbol, sobre el commit de código
6f26530 (el commit final solo añade este informe): 1907 tests pasados, ningún F/E/s/x en la barra de progreso
(con `-q` doble no se imprime la línea de resumen; el recuento sale de los caracteres de progreso), exit 0.

SUITE COMPLETA (run_suite.sh): 1907 passed, 0 failed, exit 0
