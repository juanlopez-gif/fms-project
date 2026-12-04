# CHANGELOG

Solo lo integrado en `main` (un merge `--no-ff` por tarea, hecho por el controlador). El trabajo no
integrado no aparece aquí. Detalle de cada tarea: `docs/BACKLOG.md` y `git log --first-parent main`.

## P11 — Saneamiento

- **P11-GATE** — 2026-12-04 — (pendiente de merge): puerta de la fase P11 (T21): clon limpio del remoto en venv nuevo desde el lock con hashes, 1300 passed, demos cell 483 / expanded 1163, REPO PASS, CI PASS (run 47327070582), NAS VERIFIED; `STATE.md` al estado real e informe `docs/tasks/P11-GATE_verificacion.md`.
- **P11-S6** — 2026-12-04 — merge `c950f9b`: borrado por lotes de la raíz heredada (45 722 810 727 B) según `docs/inventory/DELETE_PLAN.tsv`; `~/fms_project` → `~/fms_project_legacy_2026-12-02` y `~/fms_canonical` → `~/fms_project`; hallazgos P11-S6-NF1..NF4.
- **P11-S5b** — 2026-12-04 — merge `fff3fec`: suplemento de archivo `~/fms_archive/2026-12-02-supplement` (6 507 ficheros no cubiertos), copia NAS `archive_supplement` VERIFIED.
- **P11-S5** — 2026-12-04 — merge `a6f1146`: archivo deduplicado por SHA-256 `~/fms_archive/2026-12-02` (37 880 contenidos únicos), copia NAS `archive` VERIFIED; informe `docs/tasks/P11-S5_archivo.md`.
- **P11-T16** — 2026-12-04 — merge `f6d99e8`: CI reescrita (`.github/workflows/ci.yml`: push a main y workflow_dispatch, permisos de solo lectura) y 34 avisos ruff F corregidos sin cambio de comportamiento.
- **P11-T15** — 2026-12-04 — merge `d051a4f`: comprobación de clases de carga duplicadas sacada de la rama `fleet_transport` (P-12); oráculo diferencial sobre 720 mutaciones sin cambios no previstos.
- **P11-T14** — 2026-12-04 — merge `e0be326`: `fms status` de solo lectura (`Supervisor.inspect()`); no crea ni modifica nada bajo `state/` (P-02); hallazgo P11-T14-NF1.
- **P11-T13** — 2026-12-04 — merge `b7fc8d6`: libro global de solver solo por opt-in explícito; agotamiento → `SOLVER_BUDGET_EXHAUSTED` y salida 6 (P-03).
- **P11-T12b4** — 2026-12-04 — merge `36241c9`: integración del grupo G1 (c56bc8b..0335d82) en `main`: puerta GATE EQUIVALENT, oráculo (13,5)/(14,6) confirmado por enumerador independiente.
- **P11-T12a** — 2026-12-03 — merge `6681d18`: plan de integración por grupos (D-03 propuesto): G1 integrable, G2 y G3 no integrables; resultado científico POSITIVE.
- **P11-FLAKY1** — 2026-12-03 — merge `e4ec928`: test de barrera de lanzamiento (`test_launch_barrier.py`) estabilizado; `src/` intacto.
- **P11-T12** — 2026-12-03 — merge `bb98246`: evaluación de la candidata `851f0d1`: resultado científico NEGATIVE (GATE NOT_EQUIVALENT, caso M10) → D-01 §1.3; línea base de demos `results/p11_t12/demo_baseline.json`.
- **P11-T11f** — 2026-12-03 — merge `16a87fc`: publicación de 17 ramas `legacy/*` en el remoto privado y registro de la operación; P11-S1b-NF1 VERIFIED_FIXED.
- **P11-T11d** — 2026-12-03 — merge `cb387eb`: `orchestration/` y `fms status|orchestrate|acceptance` marcados LEGACY-FROZEN (solo texto de ayuda y documentación).
- **P11-T11c** — 2026-12-03 — merge `14048a9`: 17 documentos del repo canónico actualizados (reglas, fases, auditoría, STATE, CHANGELOG, ROADMAP, ARCHITECTURE, EXPERIMENTS, README).
- **P11-T11b2** — 2026-12-03 — merge `8e089be`: conductores de campaña post-P10 copiados sin modificar
  en `tools/campaigns/legacy/`; P-11 VERIFIED_FIXED en `docs/BACKLOG.md`.
- **P11-T11a2** — 2026-12-03 — merge `3269505`: layout del repo (`.gitignore`, `results/`, `tools/`,
  `prompts` → `docs/legacy/prompts`); NF-T11a2-1 registrado.
- **P11-T11e** — 2026-12-03 — merge `217b945`: entorno único `~/fms_venv` verificado (PASS ciclo 2);
  estado y NF-T11e-1 en `docs/BACKLOG.md`.
- **P11-S2** — 2026-12-03 — merge `3915366`: inventario de `~/fms_project`
  (`docs/inventory/`), decisión `docs/decisions/D-01-version-canonica.md` (versión canónica, ramas,
  semilla de hallazgos) y semilla de 68 hallazgos en `docs/BACKLOG.md`.
- **P11-S1b** — 2026-12-03 — merge `d745846`: salvaguarda verificada (equivale a P11-S1); hallazgos
  NF1–NF4 de su verificación registrados en `docs/BACKLOG.md`.

## Base

- `main` del repo canónico parte de **`c56bc8b`** (2026-12-02, versión desplegada en la raíz heredada;
  historia anterior heredada del repo M). Etiquetas inmutables publicadas en el remoto privado:
  `p10-accepted` (`ff8f5dd`), `post-p10/parallel` (`686128f`), `post-p10/missions` (`65d60f2`),
  `post-p10/alvik` (`7de81a9`), `post-p10/portfolio` (`b5b8944`), `deployed-2026-12-02` (`c56bc8b`),
  `candidate-corregida11` (`851f0d1`).
