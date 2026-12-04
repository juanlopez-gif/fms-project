# tools/p12_seed — ablación de la búsqueda de la semilla de producción (P12-T07, P12-T07b)

`run_seed_ablation.py` compara los dos brazos de `fms.routing.decomposed.production_seed`
(`first_solution` y `to_limit`, este con límite determinista `min(límite actual, SEED_LIMIT_SECONDS=5.0)`)
sobre el método D-02 (`solve --profile spatial-portfolio --portfolio-strategy portfolio
--routing-seconds 60 --max-iterations 8 --bound-seconds 10`, presupuesto determinista, timeout 1200 s).

```bash
cd <raíz del árbol de la rama, sin state/>
~/fms_venv/bin/python tools/p12_seed/run_seed_ablation.py --python ~/fms_venv/bin/python
```

- El brazo se fija en proceso (`python -c` que asigna `decomposed.SEED_SEARCH` y llama a `fms.cli.main`);
  no hay flag de CLI ni campo de configuración.
- Diseño: cell y expanded × 2 brazos × semillas 0–4 (`repeat=0`) + `repeat=1` de la semilla 0 = 24 ejecuciones.
  La semilla 0 usa `instances/demo/<n>.yaml` sin reescribir; las semillas 1–4, copias en un temporal fuera
  del repo con `solver_config.random_seed` y `seeds.solver` = semilla.
- Se niega a correr con `state/` o con cambios sin commitear en `src/`, `instances/` o `tools/p12_seed/`.
- Escribe `results/p12_seed/manifest.json` (schema `p12-seed-v1`) con filas, presupuesto, procedencia,
  resumen (mediana/mín/máx) y la decisión de la regla congelada del contrato.
- Solo stdlib + pyyaml.
- Identidad del plan por fila (P12-T07b): `plan_hash` = `plan_digest(plan.json)` (definición sin cambios;
  incluye `code_snapshot`, que es el hash de **todos** los ficheros del árbol —también `results/`, `docs/`
  y ficheros no versionados—, así que no es comparable entre el árbol de la campaña y el árbol final que ya
  contiene el manifiesto) y `plan_hash_nocode` = `digest(V)` con `V = logical_plan(plan.json)` tras
  eliminar recursivamente (dicts anidados y listas) las claves `code_snapshot` y `source_plan_hash`. Ninguna
  otra clave se elimina: acciones, trayectorias, asignaciones y metadata de búsqueda siguen dentro. Ambas se
  calculan en el mismo subproceso (`PYTHONPATH=<árbol>/src`). `plan_hash_nocode` es la identidad que se
  compara con una ejecución en otro árbol; `plan_hash` solo se compara entre ejecuciones del mismo árbol.
