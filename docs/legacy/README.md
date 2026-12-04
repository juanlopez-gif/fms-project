# docs/legacy — material heredado

- `prompts/`: prompts históricos de los roles del proceso de desarrollo anterior a P11
  (planner, executor, verificadores, auditor final, decisor). Ningún código los carga; se
  conservan solo como historia.
- `docs/requirements.yaml` (fuera de esta carpeta) es **LEGADO**: matriz mecánica de P10, una
  fila por línea no vacía del blueprint; no verifica nada. No modificarlo y no usarlo como
  evidencia de cumplimiento. Se conserva sin cambios porque lo leen el código congelado
  (`src/fms/orchestration/acceptance.py`, que comprueba su hash) y
  `tests/orchestration/test_final_contract.py`.
- El `docs/backlog.yaml` de P10 (11 fases `pending`, falso) se borró en P11-T11c; su historial
  queda en Git. Los hallazgos vivos están en `docs/BACKLOG.md`.
