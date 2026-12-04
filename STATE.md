# STATE

Resumen corto del estado del proyecto. La fuente de verdad del avance de tareas es el controlador
(`~/fms_agent_runs/tasks/*/state.json`); este fichero lo resume para quien lea el repo.

## Fase activa

**P11 — Saneamiento** (`docs/phases/P11_SANEAMIENTO.md`). La fase activa la determina el controlador:
es la primera cuya tarea de cierre (`PXX-GATE`) no está DONE. Etapa en curso: S3 REORDENAR.

## Repositorio

- Repo canónico `~/fms_canonical` (pasa a `~/fms_project` en P11-S6), tronco `main`.
- `main` parte de `c56bc8b` (versión desplegada; decisión `docs/decisions/D-01-version-canonica.md`).
  Último merge integrado al redactar este fichero: `8e089be` (Merge P11-T11b2).
- Remoto privado `origin` (`AGENTS.md` §5) con `main`, `candidate/audit-2026-12-02` y 7 etiquetas:
  `p10-accepted` (`ff8f5dd`), `post-p10/parallel` (`686128f`), `post-p10/missions` (`65d60f2`),
  `post-p10/alvik` (`7de81a9`), `post-p10/portfolio` (`b5b8944`), `deployed-2026-12-02` (`c56bc8b`),
  `candidate-corregida11` (`851f0d1`).
- Ramas `legacy/*` decididas en D-01 §2: 17 publicadas en origin por P11-T11f (verificada PASS, commit `8db58d7`; pendiente de integrar en `main`). Detalle: `docs/tasks/P11-T11f_legacy_refs.md`.

## Tareas de P11 integradas en main (DONE)

| Tarea | Etapa | Qué dejó |
|---|---|---|
| P11-S1b | S1 SALVAR | Salvaguarda, repo canónico, remoto privado y etiquetas (equivale a P11-S1 por instrucción del usuario) |
| P11-S2 | S2 CLASIFICAR | Inventario de `~/fms_project`, decisión D-01 y semilla de hallazgos en `docs/BACKLOG.md` |
| P11-T11e | S3 | Entorno único `~/fms_venv` (Python 3.12.3, pines de `requirements.lock`, fms instalado); sin cambios de ficheros del repo salvo el estado en `docs/BACKLOG.md` |
| P11-T11a2 | S3 | Layout: `.gitignore`, `results/`, `tools/`, `prompts` → `docs/legacy/prompts` |
| P11-T11b2 | S3 | Conductores de campaña post-P10 sin modificar en `tools/campaigns/legacy/` |

En curso: **P11-T11c** (este conjunto de documentos; aún no integrado).

## Tareas abortadas y su rediseño

| Abortada | Rediseño | Estado del rediseño |
|---|---|---|
| P11-S1 | P11-S1b | DONE |
| P11-T11a | P11-T11a2 | DONE |
| P11-T11b | P11-T11b2 | DONE |

## Pendiente en P11

- S3: `P11-T11d` (congelar `orchestration/` y `fms status|orchestrate|acceptance` como LEGACY-FROZEN).
- S4 CORREGIR: `P11-T12` (oráculo; decide si entra la candidata `851f0d1`), `P11-T13`, `P11-T14`,
  `P11-T15`, `P11-T16`.
- S5 ARCHIVAR: `P11-S5`. S6 ELIMINAR: `P11-S6`. S7 VERIFICAR: `P11-GATE`.

Hallazgos abiertos: `docs/BACKLOG.md`. Plan de fases: `ROADMAP.md`. Cambios integrados: `CHANGELOG.md`.

## Regla de seguridad

No ejecutar `fms`, `python -m fms.cli` ni `pytest` en un directorio que contenga
`state/project_state.json` (la raíz heredada `~/fms_project` antes de P11-S6). Probar en un clon o
worktree temporal sin `state/`, con `~/fms_venv/bin/python`.
