# P12-T06 — Topes silenciosos (P-25)

BUGFIX, riesgo HIGH. Solo cambia `src/fms/cli.py` (validación de argumentos); cotas y planificadores intactos.

## Reglas

Se **rechaza** (salida 2; mensaje con el flag, el valor, `max_time_seconds` y el tope) antes de `claim_output`,
de leer el plan y de llamar a planificadores o cotas:
- `solve --bound-seconds X` y `certify-missions --solver-seconds X` (ordered y closed-docks) con
  X > `instance.solver_config.max_time_seconds`;
- `solve --max-iterations N` explícito con un perfil (resuelto desde `auto`) que no sea spatial-decomposed,
  spatial-parallel, spatial-missions ni spatial-portfolio.

Se **respeta**: el valor igual al tope; sin `--max-iterations` no se pasa `max_iterations` y cada planificador
usa su propio defecto (portfolio 8, missions 8, parallel 4, decomposed 3; la CLI no duplica constantes); con
el flag, exactamente N; N < 1, NaN y negativos siguen rechazándose. La ayuda documenta el tope y el defecto del
planificador (planner).

| Flag | Antes (main 5925a20) | Después |
|---|---|---|
| `--bound-seconds` > tope | exit 0, recorte silencioso (`parallel_bounds.py`) | exit 2, sin salidas |
| `--solver-seconds` > tope | exit 0, recorte silencioso (`mission_bounds.py`) | exit 2, `--out` no se crea |
| `--bound-seconds`/`--solver-seconds` = tope | aceptado | aceptado (igual) |
| `--max-iterations` con perfil no iterativo | aceptado e ignorado | exit 2 |
| sin `--max-iterations` | la CLI imponía 3 | defecto del planificador |
| `--max-iterations N` / `0` | N / exit 2 | N / exit 2 (igual) |

## Compatibilidad

Búsqueda en `tests/` y `tools/`: ningún llamador pasa por la CLI valores por encima del tope ni
`--max-iterations` con perfiles no iterativos. `tools/p12_selection/run_selection.py` usa `--max-iterations 8`
solo con perfiles iterativos y `--bound-seconds 10` sobre demos con tope 30.0: sin cambio.
`test_coherent_labels.py` y `test_spatial_portfolio.py` usan `--bound-seconds 1` con tope 60.0 y, sin
`--max-iterations`, ahora reciben el defecto del planificador (suite en verde). Los que dependían del 3 por
defecto vía `auto` → spatial-decomposed (`tools/audit/p11_t12/demo_baseline.py`) reciben 3, su defecto.
El `min()` interno de los módulos de cota queda como defensa para llamadas de librería.

## Fallo previo fuera de alcance: p5_spatial

Según el Decisor (no reproducido aquí), `solve --profile spatial-portfolio --instance
instances/tiny/p5_spatial.yaml` falla en main con `TypeError` en `parallel_timing._build_model`
(`Domain(0.0, 0)`). No se corrige; los tests usan p5_spatial solo con spatial-reference (rechazo previo).

## Oráculo (`check_caps.py` sobre `git archive` de la rama, sin state/)

```text
PASS B1 exit=2 t=0.9s outputs=[] msg_has_flag=True msg_has_cap=True
PASS B2 exit=0 requested_seconds=1.0
PASS B3 exit=0
PASS S1 exit=2 t=0.8s out_exists=False msg_has_flag=True
PASS S2 exit=0 total_requested_solver_seconds=1.0
PASS M1 exit=2 t=0.8s
PASS M2 exit=2 t=0.8s
PASS M3 exit=2
PASS M4[spatial-portfolio,[]] {"default": 8, "code": 2, "passed": false, "value": 8}
PASS M4[spatial-portfolio,['--max-iterations', '2']] {"default": 8, "code": 2, "passed": true, "value": 2}
PASS M4[spatial-missions,[]] {"default": 8, "code": 2, "passed": false, "value": 8}
PASS M4[spatial-missions,['--max-iterations', '2']] {"default": 8, "code": 2, "passed": true, "value": 2}
PASS M4[spatial-parallel,[]] {"default": 4, "code": 2, "passed": false, "value": 4}
PASS M4[spatial-parallel,['--max-iterations', '2']] {"default": 4, "code": 2, "passed": true, "value": 2}
PASS M4[spatial-decomposed,[]] {"default": 3, "code": 2, "passed": false, "value": 3}
PASS M4[spatial-decomposed,['--max-iterations', '2']] {"default": 3, "code": 2, "passed": true, "value": 2}
PASS D[cell] exit=0 makespan=144 guard=165 lb=51 executable=True
PASS D[expanded] exit=0 makespan=282 guard=285 lb=74 executable=True
RESULT PASS
```
