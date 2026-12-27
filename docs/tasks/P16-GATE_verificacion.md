# P16-GATE — verificación de la puerta de fase P16

- Fecha: 2026-12-27
- SHA verificado de origin/main (= main local): `d9a9638f9c178b366b8d5831edc0b33f6252b6ee` (Merge P16-T08)
- Oráculo: `check_p16_gate.py` del Decisor (hash fijado en SHA256SUMS, AC0 OK), ejecutado tal cual:
  `cd /tmp && python3 -I check_p16_gate.py gate_logs > gate_logs/gate_result.json` → exit 0
  (clon limpio del remoto en `/tmp/p16gate.rjdm2sgp`, venv nuevo con `/usr/bin/python3.12`, lock con
  `--require-hashes`, `pip install -e . --no-deps`).
- Entorno del venv nuevo: Python 3.12.3, OR-Tools 9.15.6755.

## Línea JSON final de check_p16_gate.py (literal)

```json
{"D": "/tmp/p16gate.rjdm2sgp", "head": "d9a9638f9c178b366b8d5831edc0b33f6252b6ee", "python": "3.12.3", "ortools": "9.15.6755", "editor": {"listen": [["tcp", "0100007F"]], "no_token": 403, "bad_host": 403, "exit": 0, "verdict": "BEST_KNOWN_BETTER", "argv_ok": true}, "repro_equal": true, "independent": {"A": {"verify": true, "verify_bound": true}, "B": {"verify": true, "verify_bound": true}}, "external": {"page": [], "report": []}, "demo_exit": 0, "demo_valid": {"verify_A": true, "verify_B": true, "verify_bound_A": true, "verify_bound_B": true}, "pytest": "3219 passed in 2041.21s (0:34:01)", "pytest_gate_files": "======================= 1096 passed in 95.90s (0:01:35) ========================", "state_or_ledger": [], "fails": []}
```

## Resultados de los criterios

| AC | Comprobación | Resultado |
|----|--------------|-----------|
| AC0 | `sha256sum -c --quiet --strict SHA256SUMS` | OK (exit 0) |
| AC1 | `check_gate_result.py` | `GATE RESULT PASS head=d9a9638f9c178b366b8d5831edc0b33f6252b6ee verdict=BEST_KNOWN_BETTER pytest=3219 passed in 2041.21s (0:34:01)` |
| AC2 | `check_ci.py` | `CI PASS sha=d9a9638f9c178b366b8d5831edc0b33f6252b6ee run=52057755177 conclusion=success` |
| AC3 | `check_repo.py` | `worktrees=4 extra_tmp=3 du_bytes=2185031843` / `REPO PASS` |
| AC4 | `start_fms.sh backup status` | ver abajo: salvage, archive y archive_supplement VERIFIED |
| AC5 | `check_state.py` sobre la rama | `STATE PASS` |

Salida de `backup status`:

```
VERIFIED salvage /volume1/homes/juan_fms_project/20261203-182816_salvage at 2026-12-04T06:07:46
VERIFIED archive /volume1/homes/juan_fms_project/20261204-044310_archive at 2026-12-04T06:10:27
VERIFIED archive_supplement /volume1/homes/juan_fms_project/20261204-053635_archive_supplement at 2026-12-04T06:10:56
```

## Puntos de la GATE P16 y demo

| Punto | Resultado | Evidencia |
|-------|-----------|-----------|
| P16-GATE-1 Flujo completo del editor por script (abrir, mover, comparar, veredicto) | PASS | G1: `fms editor` sobre copia de `cell_d05.yaml` desde un cwd vacío; GET / 200; M2→(11,11) REJECTED con las mismas razones que `fms.layout.move` y layout intacto; M0→(3.5,10.0) ACCEPTED con el mismo instance_hash que move_machine; POST /api/compare DONE exit 0, veredicto `BEST_KNOWN_BETTER` con frase; informe servido = comparison.html; shutdown 200 y `editor.exit` 0. Tests: `tests/integration/test_editor_page_flow.py`, `tests/integration/test_editor_cli.py`, `tests/unit/test_layout_move.py`, `tests/integration/test_move_machine_cli.py`. |
| P16-GATE-2 Servidor solo en la propia máquina y escritura solo bajo --out | PASS | G2: `editor.listen` = `[["tcp", "0100007F"]]` (ningún tcp6 ni 0.0.0.0); sin token 403; Host ajeno 403; rutas de trabajo con '..' o malformadas 404; instancia intacta, cwd vacío, nada fuera de --out, clon sin cambios. Tests: `tests/unit/test_editor_server.py`. |
| P16-GATE-3 Reproducción con fms compare (mismo comparison.json) | PASS | G3: `repro_equal` true; `fms compare` con el argv del trabajo, otro --out y otro cwd (exit 0, 9,0 s, veredicto BEST_KNOWN_BETTER). Tests: `tests/unit/test_layout_compare.py`, `tests/integration/test_compare_cli.py`. |
| P16-GATE-4 Veredicto con test exhaustivo; ambos planes validados de forma independiente | PASS | G4: A y B VALIDATED; `independent` = `fms verify` y `fms verify-bound` valid true en A y B. Veredicto: `tests/unit/test_verdict.py` (exhaustivo, dentro de los 1096 tests de P16 PASSED); cotas con viaje `tests/unit/test_travel_bounds.py`, `tests/adversarial/test_travel_distance.py`. |
| P16-GATE-5 Página e informe sin recursos externos | PASS | G5: `external` = `{"page": [], "report": []}`; la página sin códigos de veredicto. Tests: `tests/unit/test_editor_page.py`, `tests/unit/test_compare_html.py`, `tests/integration/test_compare_html_cli.py`. |
| AGENTS.md §13.5 demo docs/demos/P16_DEMO.md desde un clon limpio | PASS | G6: bloque demo de `docs/demos/P16_DEMO.md` exit 0 (54,5 s), `demo_valid` verify_A/B y verify_bound_A/B true; resultado de la demo `BEST_KNOWN_WORSE` (M3 → (16, 13) en two_alviks_high_load). |
| Suite y ficheros de P16 | PASS | G7: suite completa `3219 passed` sin skips (34 min); 15 ficheros de test de P16 `1096 passed`. G8: results/ e instances/ intactos, `state_or_ledger` vacío. G0: ci.yml ejecuta la suite sin filtros. |

## Demo P16 y H16-D

La demo (`docs/demos/P16_DEMO.md`, P16-T08) mueve M3 → (16, 13) en two_alviks_high_load y compara A/B:
veredicto `BEST_KNOWN_WORSE`; la hipótesis H16-D queda INCONCLUSIVE tal como la registró P16-T08. H16-D no es
parte de la puerta y no la bloquea; no se ha repetido la demo para cambiar su resultado.

## Veredicto

AC0, AC1, AC2, AC3 y AC4 pasan; STATE PASS.

GATE PASS
