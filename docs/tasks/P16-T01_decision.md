# P16-T01 — ADR D-09: editor local y P16-T00

## Resumen de la decisión

- Editor: servidor `http.server` solo en `127.0.0.1`, lanzado a mano con `fms editor <instancia> --out <dir>`,
  token de sesión, comprobación de `Host`, escritura solo bajo `--out`, sin tocar `instances/`.
- Página única sin recursos externos; veredicto calculado solo en Python; cálculos como subprocesos de
  `fms compare`, uno cada vez, con presupuesto y cancelables; un preset de evaluación para A y B.
- Todo reproducible desde la CLI; interfaz en inglés con textos en `src/fms/editor/strings.py`.
- P16-T00 (cotas con precedencias y transporte): ADOPTED (H15-2 NEGATIVE; cotas de P15-T07 solo de carga).
- Orden: T01, T00, T02, T02b, T03, T04, T05, T06, T07, T08.

## Oráculo

Comando: `/home/iselenovo/fms_venv/bin/python -I /home/iselenovo/fms_agent_runs/tasks/P16-T01/check_t01.py`

Salida: ORACLE PASS D-09 adr_sha256=d7a52dea583fb30dafa0d561dbdc4b806b6174d777c7aff6dbe33b4195ff5b1e

## SHA-256 del ADR final

`sha256sum docs/decisions/D-09-editor-local.md`: d7a52dea583fb30dafa0d561dbdc4b806b6174d777c7aff6dbe33b4195ff5b1e
