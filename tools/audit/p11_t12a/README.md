# tools/audit/p11_t12a — pruebas de integración por grupos de la candidata 851f0d1 (P11-T12a)

Herramienta de auditoría de la tarea P11-T12a. **No se mantiene**: está fijada a los árboles `main`
(`e4ec928`), `c56bc8b`, `0335d82` (fin de G1), `3ca5854` (G2, excluido) y `851f0d1`, y a sus APIs
internas de ese momento. El informe está en `docs/tasks/P11-T12a_plan_integracion.md`; la decisión
propuesta, en `docs/decisions/D-03-integracion-candidata.md`; los resultados, en `results/p11_t12a/`.

## Ejecución

```bash
bash tools/audit/p11_t12a/run_trials.sh ~/fms_canonical                  # solo en su temporal
bash tools/audit/p11_t12a/run_trials.sh ~/fms_canonical --write-results  # copia los JSON a results/p11_t12a/
KEEP_RAW=<dir> bash tools/audit/p11_t12a/run_trials.sh ~/fms_canonical   # conserva además los logs brutos
```

`run_trials.sh` crea `/tmp/p11t12a.XXXX` con `mktemp`, clona el repositorio (`git clone --no-local`) y:

1. **G1**: en el clon, `git switch -c trial <main>` y `git merge --no-ff --no-commit 0335d82`; resuelve
   `README.md` con la versión de `main` (`git checkout --ours`) y deja `docs/backlog.yaml` borrado
   (`git rm`); registra conflictos, salida de `git merge-tree` y el hash del árbol. Autor, committer y
   fechas fijos: el commit de prueba también es reproducible.
2. **Entorno**: venv nuevo con `pip install --require-hashes -r requirements.lock` del árbol fusionado y
   `pip install --no-deps -e <clon>`; `~/fms_venv` solo se lee.
3. **Suite** del árbol G1 con el venv nuevo y con `~/fms_venv` + `PYTHONPATH=<clon>/src`.
4. **Puerta**: `gate_check.py` sobre `c56bc8b` (`~/fms_venv`) y sobre G1 (venv nuevo); además sobre los
   commits de G1 que tocan `report.py`/`acceptance.py` (búsqueda lineal para señalar un causante).
5. **Oráculo**: `oracle_check.py` sobre G1 (yaw 5e-11 y 5e-10; enum, solve y replay).
6. **G3**: `git cherry-pick -x` de los 8 commits posteriores a `3ca5854`, en orden y sin él; un conflicto
   se aborta y se sigue; sobre la serie limpia resultante, suite, puerta y oráculo.
7. `summarize.py` ensambla los JSON y aplica las reglas del contrato.

Se niega a ejecutarse si existe `state/` en el cwd, el repositorio o un clon; borra solo su temporal
(`trap`). Tarda ~20 min (tres suites completas).

| Script | Qué hace |
|---|---|
| `gate_check.py` | Copia sin cambios de `tools/audit/p11_t12/gate_check.py` (la API del árbol G1 no exigió adaptarlo). |
| `oracle_check.py` | Copia sin cambios de `tools/audit/p11_t12/oracle_check.py`. |
| `summarize.py` | Ensambla `environment`, `merge_g1`, `suite_g1`, `gate_g1`, `oracle_g1`, `g3_trials` y `summary`. |
| `run_trials.sh` | Todo lo anterior desde cero. |
