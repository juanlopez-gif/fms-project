# ARCHITECTURE

Arquitectura actual del código en `main` (paquete `src/fms`), resumida de la §6 de
`docs/audit/AUDIT_FMS_PROJECT_2026-12-02.md` y contrastada con el árbol real. Es un proceso por lotes:
cada comando lee ficheros y escribe ficheros, sin estado entre invocaciones.

```text
                  fichero de instancia (YAML/JSON, trabajos fijos)
                                   │
                       domain/  (schemas.py: pydantic estricto, hash de contenido;
                                 soluciones, spatial, trace, units, observed_state)
                                   │
     ┌──────────────────────────── cli.py ────────────────────────────┐
     │  18 subcomandos (validate-instance, solve, verify,             │
     │  certify-missions, simulate, portability, verify-perturbation, │
     │  spatial-replay, visualize, route, optimize-layout, benchmark, │
     │  analyze-benchmark, status, snapshot, export-schemas,          │
     │  orchestrate, acceptance)                                      │
     └──┬──────────────┬─────────────────────┬──────────────┬─────────┘
        │              │                     │              │
  scheduling/      routing/               layout/       experiments/
  CP-SAT relajado  espacial               búsqueda      campañas A/B/C
  ├ model_builder  ├ graph, geometry,     exterior      ├ runner, scenarios, config
  ├ handling_model │ pathfinding          ├ search      ├ baselines
  ├ fleet_model    ├ reservations         ├ evaluator   ├ local (despacho voraz)
  └ replan (sin    ├ spacetime_model      ├ candidates  ├ analysis (bootstrap)
    llamador)      │   (referencia)       ├ cache       └ report
                   ├ decomposed (serial)  ├ geometry
                   ├ parallel*            └ config
                   ├ parallel_missions, mission_*        (post-P10)
                   ├ portfolio*
                   ├ parallel_bounds, mission_bounds,
                   │ mission_dock_bounds  (cotas)
                   └ spatial_export
        │              │                     │              │
        └──────────────┴──────────┬──────────┴──────────────┘
                                  │ plan exportado (JSON)
                  ┌───────────────┴────────────────┐
             validation/                     simulation/
             (independiente del CP)          ├ engine (eventos, transaccional), state
             ├ jobshop, handling, fleet      ├ replay, spatial_replay, spacetime_replay
             ├ spatial, spacetime, yaw       ├ policies (despacho temporal)
             ├ perturbations                 ├ controller ──► adapters/ (SIMULADOS:
             └ *enumeration (solo tests)     │                 interfaces, simulated)
                                             ├ perturbations, portability, diagnostics
                  └───────────────┬────────────────┘
                           visualization/
                           spatial (animation.html, snapshot.png), gantt, timeline, metrics

  ───────────────────── lateral: proceso de desarrollo heredado (P10), LEGACY-FROZEN ─────────────────────
  orchestration/  supervisor (puertas + recibos), acceptance, snapshot, state, schemas,
                  solver_budget (libro persistente bajo <root>/state/), backend,
                  codex_backend + runtime_cycle (fixture), requirement_baseline,
                  historical_findings
```

No existen: servidor, API REST/WebSocket, frontend, base de datos de aplicación, broker, bus de
eventos, workers, hilos, asyncio, ROS 2, MQTT, OPC UA, Modbus, serie, sockets, ML/RL, LLM en el camino
de planificación. Dependencias de ejecución: pydantic, PyYAML, ortools, matplotlib (fijadas en
`requirements.lock`). Lo que el sistema **no** es: tabla "Qué no es" de `README.md` (`AGENTS.md` §1).

## Notas de estado

- Las demos `instances/demo/cell.yaml` y `expanded.yaml` declaran `spatial-portfolio` (método de
  producción de D-02, estrategia `portfolio`); `alvik_bottleneck.yaml` declara `spatial-missions`.
  La línea base histórica LEGACY `spatial-decomposed` (serial) sigue disponible con `--profile`. Clasificación
  completa en «Clasificación de planificadores».
- `simulate --replan` es un despachador voraz serial; la replanificación real es objetivo de P13.
- `src/fms/orchestration/` y los subcomandos `fms status|orchestrate|acceptance` son **LEGACY-FROZEN**
  desde P11-T11d: se conservan sin cambios de comportamiento por compatibilidad
  (`docs/requirements.yaml`, `tests/orchestration/`), no se desarrollan, y el desarrollo se gobierna con
  `AGENTS.md` + Git (controlador verified-agent-loop). Su `--help` lo indica. El journal (P-08) es
  WONTFIX mientras sigan congelados (D-01 §3).

## Clasificación de planificadores

Clases de `AGENTS.md` §9; la elección del método de producción está registrada en
`docs/decisions/D-02-metodo-produccion.md` (D-02). Identificadores = choices de `--profile`
(`src/fms/cli.py:68`) más las estrategias de `--portfolio-strategy` (`cli.py:81`) y el despacho voraz.

| Planificador | Clase | Nota |
|---|---|---|
| `spatial-reference` | REFERENCE | Referencia espacio-temporal (según D-02). |
| `spatial-decomposed` | LEGACY | Línea base histórica serial (según D-02). |
| `spatial-portfolio` | PRODUCTION RESEARCH METHOD | Con `portfolio_strategy=portfolio` (D-02). |
| `spatial-parallel` | ABLATION | Ablación según D-02. |
| `spatial-missions` | ABLATION | Ablación según D-02; es el `default_solver_profile` de `alvik_bottleneck`. |
| `processing` | ABLATION | Relajación CP-SAT sin ruteo espacial; §9 «ABLATION: el resto». |
| `handling` | ABLATION | Relajación CP-SAT sin ruteo espacial; §9 «ABLATION: el resto». |
| `fleet` | ABLATION | Relajación CP-SAT sin ruteo espacial; §9 «ABLATION: el resto». |
| `arm_repair` | ABLATION | Estrategia alternativa de `--portfolio-strategy`. |
| `missions_first` | ABLATION | Estrategia alternativa de `--portfolio-strategy`. |
| Despacho voraz (`simulate --mode policy`) | BASELINE | Despachador voraz serial (`cli.py:298`). |

- `auto` no es un planificador: resuelve a `default_solver_profile` de la instancia (`cli.py:312`):
  `cell` y `expanded` → `spatial-portfolio`; `alvik_bottleneck` → `spatial-missions`.
- `--portfolio-strategy` (`portfolio_strategy` en D-02) solo aplica a `spatial-portfolio`
  (`cli.py:325`); su valor por defecto es `portfolio`.
- Los umbrales de no regresión congelados de D-02 (cell ≤ 165, expanded ≤ 285) son guardrails, no
  objetivos; fuente: `docs/decisions/D-02-metodo-produccion.json`.

## Dependencia del framework

El proceso de desarrollo (roles, contratos, verificación, integración) lo gobierna el núcleo
**verified-agent-loop versión 1.2.2**, fijado en `~/fms_prompts/core/verified-agent-loop` junto con el
perfil FMS en `~/fms_prompts/fms`. El núcleo **no se copia** a este repo: la dependencia es
FMS → framework, nunca al revés, y el código de `src/fms` no lo importa.

Huella de la configuración fijada:

```text
sha256(~/fms_prompts/manifest.json) = ffa571759fa850a711232a402ec125ede10881212703ea26fae1c3bcaa01f230
```

Copias byte-idénticas del perfil en este repo: `AGENTS.md`, `INVARIANTS.md`, `docs/BUZON.md`,
`docs/phases/P11–P14`, `docs/audit/AUDIT_FMS_PROJECT_2026-12-02.md`. Si el perfil cambia, se vuelven
a copiar mediante una tarea.

## Legado

- `docs/requirements.yaml`: **legado**. Matriz mecánica de P10 (una fila por línea no vacía del
  blueprint); no verifica nada. Se conserva sin modificar porque la leen
  `src/fms/orchestration/acceptance.py` y `tests/orchestration/test_final_contract.py`. No es
  evidencia de cumplimiento.
- `docs/legacy/prompts/`: prompts históricos de roles anteriores a P11; ningún código los carga.
  Véase `docs/legacy/README.md`.
- `fms_agent_blueprint/` y `orchestration.yaml`: especificación y preset del proceso de P10.
- `tools/campaigns/legacy/`: conductores de campaña post-P10 sin modificar (sus cifras no se citan;
  véase `EXPERIMENTS.md`).
