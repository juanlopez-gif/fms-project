# CHANGELOG

Solo lo integrado en `main` (un merge `--no-ff` por tarea, hecho por el controlador). El trabajo no
integrado no aparece aquí. Detalle de cada tarea: `docs/BACKLOG.md` y `git log --first-parent main`.

## P11 — Saneamiento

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
