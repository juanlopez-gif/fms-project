# tools/audit/p11_t12 — verificación de la candidata 851f0d1 (P11-T12)

Herramienta de auditoría de la tarea P11-T12. **No se mantiene**: está fijada a los árboles
`ff8f5dd` (p10-accepted), `c56bc8b` (deployed-2026-12-02) y `851f0d1` (candidate-corregida11) y a sus
APIs internas de ese momento. El informe está en `docs/tasks/P11-T12_verificacion_candidata.md`; los
resultados, en `results/p11_t12/`.

## Ejecución

```bash
bash tools/audit/p11_t12/run_all.sh ~/fms_canonical                  # solo en su temporal
bash tools/audit/p11_t12/run_all.sh ~/fms_canonical --write-results  # copia los JSON a results/p11_t12/
```

`run_all.sh` crea `/tmp/p11t12.XXXX` con `mktemp`, clona el repositorio (`git clone --no-local`) en
cuatro copias desacopladas (ff8f5dd, c56bc8b, 851f0d1 y una copia limpia de 851f0d1 para las demos),
crea un venv nuevo con `pip install --require-hashes -r requirements.lock` de 851f0d1 (OR-Tools
9.15.6755) y usa `~/fms_venv` (OR-Tools 9.14.6206, sin modificarlo) con `PYTHONPATH=<clon>/src` para
ff8f5dd y c56bc8b. Al terminar borra solo su temporal (`trap`). Nunca se ejecuta en un directorio
con `state/`; cada script se niega a hacerlo. Tarda ~7 min (la suite de la candidata ocupa ~5).

| Script | Qué hace |
|---|---|
| `oracle_check.py` | Instancia de `test_service_yaw_uses_declared_orientation_tolerance` del árbol; (objective, movement) del enumerador del árbol, de `spacetime_model.solve` y `verify_bundle`; `--dump` serializa instancia y grafo. |
| `standalone_enum.py` | Enumerador exhaustivo propio, sin importar `fms`; semánticas de orientación `ff8f5dd` y `851f0d1`. |
| `gate_check.py` | Campaña de portabilidad real con `compare` del árbol; `_validate_portability` sobre el control y M1..M13 en modo contrato (`receipt_ids=[]`) y modo recibo. |
| `demo_baseline.py` | `fms validate-instance`, 2× `fms solve` y `fms verify` de `cell.yaml` y `expanded.yaml` con los valores por defecto de la CLI. |
| `run_all.sh` | Lo anterior más la suite completa y el ensamblado de `results/p11_t12/*.json` con los veredictos. |
