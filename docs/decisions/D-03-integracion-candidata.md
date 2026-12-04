# D-03 — Integración por grupos de la candidata 851f0d1

- **Estado:** aprobado; G1 aplicado por P11-T12b4 (merge 4cce3b8 construido en P11-T12b, padres 6681d18 y 0335d82; evidencias de P11-T12b2 en 8ec1ac0 y de P11-T12b3 en ce056b0; ~/fms_venv sincronizado con el lock fusionado); G2/G3 pendientes de P11-T12c/d.
- **Contexto:** P11-T12 dio VEREDICTO GLOBAL FAIL para `851f0d1` (SUITE PASS, ORACLE JUSTIFIED, GATE
  NOT_EQUIVALENT por M10, hallazgo P11-T12-NF1). D-01 §1.3 obliga a fusionar por tareas separadas los
  grupos que no dependan del punto fallido y a dejar el resto en BACKLOG.
- **Evidencia:** `results/p11_t12a/*.json`, informe `docs/tasks/P11-T12a_plan_integracion.md`,
  herramienta `tools/audit/p11_t12a/run_trials.sh` (reproduce todo desde cero en su temporal).

## Grupos y veredicto

Regla (contrato P11-T12a, AC8): un grupo es INTEGRABLE solo si su suite con venv nuevo tiene
`failed == 0` y `errors == 0` y su puerta es EQUIVALENT a la de `c56bc8b`.

- G1: INTEGRABLE
- G2: NO_INTEGRABLE
- G3: NO_INTEGRABLE

| Grupo | Commits | Conflictos | Suite venv nuevo (p/f/e/s) | Suite `~/fms_venv`+PYTHONPATH | Puerta | Oráculo |
|---|---|---|---|---|---|---|
| G1 = `c56bc8b..0335d82` | 36 | `README.md` (contenido), `docs/backlog.yaml` (modify/delete) | 1280/0/0/0, OR-Tools 9.15.6755 | 1280/0/0/0, OR-Tools 9.14.6206 (informativa, ver nota) | EQUIVALENT | (13,5) y (14,6), replay ejecutable: igual que 851f0d1 |
| G2 = `3ca5854` | 1 | — | — | — | NOT_EQUIVALENT (P11-T12, M10) | — |
| G3 = `43161b6 d79a7c9 5d83202 b24ed8c 7eec271 c790fa9 7143daa 851f0d1` | 8 | 8/8 CONFLICT sin `3ca5854` | no ejecutada (no hay serie limpia) | — | no ejecutada | — |

Detalle:

- **G1.** Fusión `main` (`e4ec928`) + `merge --no-ff 0335d82`: conflictos exactamente los de
  `git merge-tree` (`README.md`, `docs/backlog.yaml`); árbol fusionado `6c8164e3925647f98b1ca2aa2389031ee9bbf5ae`.
  Puerta: las 13 manipulaciones dan en G1 el mismo resultado que en `c56bc8b` en ambos modos (M1–M12
  REJECTED, M13 ACCEPTED en los dos árboles = P11-T12-NF4, preexistente; control ACCEPTED en ambos modos).
  El caso adversarial (¿aceptaba ya G1 M10 por `4677a25`/`1740471`?) se comprobó: los seis commits medidos de G1 (de siete que tocan `report.py`/`acceptance.py`; `6ebe208` también toca `report.py`)
  que tocan `report.py`/`acceptance.py` (`932e9fd 8e6b454 50682ab 4677a25 28e5d85 1740471`) rechazan M10
  en ambos modos. El oráculo de G1 coincide con `results/p11_t12/oracle.json` (851f0d1): la semántica de
  tolerancia declarada y el replay ejecutable ya están en G1 (commits de G1 que tocan el enumerador, el
  modelo espacio-temporal o `validation/yaw.py`: `6ebe208 8daad86 8e4c11e 14eaab4 0335d82`); no
  dependen de `43161b6`/`d79a7c9`/`5d83202`. El `graph_sha256` del grafo serializado difiere del de
  851f0d1 (G3 cambia la construcción/validación del grafo), sin efecto en (objective, movement).
- **G2.** No se vuelve a medir: P11-T12 (`results/p11_t12/gate.json`) ya mostró que `851f0d1` acepta M10 en
  modo recibo (P11-T12-NF1, P11-T12-VF1). Como G1 es EQUIVALENT y 851f0d1 no, la regresión de M10 está en
  `3ca5854` o en G3; `3ca5854` es el único commit del rango que cambia `_portability` en ese sentido
  (`report.py`, 8 líneas) — **no** se ha medido aisladamente aquí.
- **G3.** Ninguno de los 8 commits aplica con `cherry-pick -x` sobre G1 sin `3ca5854`. El primero, `43161b6`,
  choca solo en `src/fms/orchestration/acceptance.py`, el fichero que reescribe `3ca5854`; además
  `43161b6` también modifica la puerta (añade la exigencia de recibo que captura el informe de portabilidad
  y los artefactos de experimentos, origen del rechazo del control en «modo contrato» de 851f0d1), aunque
  su asunto es de rumbos. Los siete siguientes chocan en ficheros de `43161b6`/commits previos de G3
  (`perturbations.py`, `spatial.py`, `test_physical_audit.py`, …): la serie G3 es una cadena dependiente
  de G2. CLEAN no se alcanzó para ninguno; no hay serie limpia sobre la que medir suite ni puerta.

Nota sobre `~/fms_venv`: la suite G1 también pasa con `~/fms_venv` (OR-Tools 9.14.6206, pytest 8.3.5) y
`PYTHONPATH=<clon>/src`, pero los tests de subproceso quitan `PYTHONPATH` y ejecutan el `fms` **instalado**
en `~/fms_venv` (P11-T11e-NF1), no el árbol G1; además el `requirements.lock` y el `pyproject.toml`
fusionados fijan `ortools==9.15.6755` y `pytest==9.2.0`. Por tanto esa ejecución no acredita G1 con 9.14
y la integración de G1 exige reconstruir el entorno (paso de entorno de P11-T12b).

## Resolución de conflictos de G1 (bloque por bloque)

- `docs/backlog.yaml` (modify/delete): **sigue borrado** (`git rm`). P11-T11c lo eliminó por falso; el
  backlog canónico es `docs/BACKLOG.md`. Lo que G1 añade (bloque `remediacion_2026_12_02`, +42/−1 líneas) es
  el registro de la remediación de la candidata en el formato heredado, no hallazgos del ciclo actual.
- `README.md` (contenido): **se conserva el de `main` sin cambios** (`git checkout --ours`). Lo que G1
  aporta y por qué no se añade:
  - Nueva cabecera y tabla «Decisión del usuario / Dónde se configura», «Elegir el perfil»: solapa con la
    introducción y la tabla «Qué no es» de P11-T11c y describe el portfolio y `simulate --replan` sin las
    salvedades de AGENTS.md §1 (despachador voraz serial); reescribirlo es tarea documental, no de fusión.
  - «Instalar y reproducir» (venv `.venv`, wheel): contradice el entorno único `~/fms_venv` (AGENTS.md §10;
    P11-T11c-NF1 abierto).
  - «Ejecutar un ejemplo»: afirma «óptimo 12 ticks hasta entrega y 4 de movimiento» para el caso espacial;
    es el caso de oráculo abierto de AGENTS.md §8, no se reafirma sin evidencia.
  - «Evidencia y estado»: remite a `fms status` (LEGACY-FROZEN desde P11-T11d) y enlaza
    `artifacts/…/matriz.json` (ignorado, no versionado), `docs/backlog.yaml` (borrado) y
    `fms_agent_blueprint/ACCEPTANCE_CONTRACT.md`.
  - Degradación de los títulos de P1–P10 a `###` bajo «Cronología»: cosmético.
  Ninguno se añade; cualquiera que siga siendo cierto puede entrar después por una tarea documental.

## Tareas de integración propuestas (en orden)

1. **P11-T12b — Integrar G1 (`c56bc8b..0335d82`) en `main`.** Riesgo CRITICAL (toca la puerta de
   aceptación, el replay espacial y un oráculo del enumerador; cambia el lock).
   - Rango: `git merge --no-ff 0335d82` sobre `main` (36 commits; `0335d82` es el único padre de `3ca5854`).
   - Conflictos: exactamente `README.md` → versión de `main`; `docs/backlog.yaml` → borrado. Árbol esperado
     `6c8164e3925647f98b1ca2aa2389031ee9bbf5ae` si `main` sigue en `e4ec928` (si `main` avanzó, repetir
     `git merge-tree` y documentar cualquier conflicto nuevo).
   - Entorno: reconstruir `~/fms_venv` desde el `requirements.lock` fusionado
     (`pip install --require-hashes -r requirements.lock`, OR-Tools 9.15.6755, pytest 9.2.0) y reinstalar
     `fms` desde el árbol integrado (P11-T11e-NF1), con copia/registro previo del entorno anterior; el
     controlador debe usar ese entorno en su `full_test_command`. Es un paso con efectos sobre todas las
     sesiones: lo autoriza la tarea, no se hace a escondidas.
   - Criterios: suite completa 1280 passed / 0 failed / 0 errors con el entorno nuevo, `fms.__file__` en el
     árbol bajo prueba; `gate_check.py` EQUIVALENT frente a `c56bc8b` (M1–M12 REJECTED en ambos modos);
     `oracle_check.py` (13,5)/(14,6) ejecutables; `docs/backlog.yaml` ausente; README de `main` intacto.
   - Consecuencia de oráculo: el cambio `(12,4)→(13,5)` de `tests/unit/test_spacetime_enumeration.py`
     (`8daad86`) entra con G1; su justificación independiente es la de P11-T12 (ORACLE JUSTIFIED) y debe
     citarse en la tarea (AGENTS.md §8). Corrige P11-T12-NF2 en `main`.
2. **P11-T12c — Corrección mínima de P11-T12-NF1 (propuesta, no decidida aquí).** Tras P11-T12b: medir
   `3ca5854` aislado sobre G1 (puerta en ambos modos) para confirmar que es el causante de M10, y decidir
   entre (a) un commit nuevo encima de `3ca5854` que restaure el rechazo de una fila negativa sin
   diagnósticos (y añada M10 como test), o (b) dejar G2 fuera. Riesgo CRITICAL (validador).
3. **P11-T12d — G2 + G3 (`0335d82..851f0d1`, 9 commits) solo si P11-T12c aprueba la corrección.** Fusión
   del resto de la candidata más la corrección; mismos criterios (suite con venv nuevo, puerta
   EQUIVALENT con M10 rechazado, oráculo). Sin P11-T12c, G2 y G3 quedan en BACKLOG.

Orden relativo con P11-T13/T14/T15: **P11-T12b antes** de P11-T13–T15, que tocan el mismo código; G1 ya
contiene parte de lo que esas tareas atacarían (p. ej. `8daad86` saca las comprobaciones de
`initial_location_ref`/`terminal_parking_id` del bloque `fleet_transport`, avance parcial sobre P-12; los
cambios de `src/fms/orchestration/solver_budget.py` de `4e1820b`/`8c1a224` y el plazo de aceptación de
`932e9fd` tocan el ámbito de AI-08 y de P11-T13). Lo que AI-08 y P-12 corrigen por completo en 851f0d1 y no está en G1 (p. ej. `schemas.py` de
`7143daa`/`851f0d1`) depende de G3 y por tanto de P11-T12c/d; T13–T15 deben partir de `main` con G1 y
no reimplementar lo que G1 ya trae. La identificación commit a commit de AI-08 es heurística por fichero
(no medida aquí).

## Queda en BACKLOG

- G2 (`3ca5854`) y todo G3 (8 commits), dependientes de G2 por conflicto real (no solo heurístico).
- P11-T12-NF1 (M10) con la propuesta P11-T12c; P11-T12-NF4 (M13 aceptada también por `c56bc8b` y G1).
- Hallazgos nuevos de P11-T12a (ver el informe): `43161b6` mezcla un cambio de puerta con uno de rumbos.
