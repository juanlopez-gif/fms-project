# Demo de P15 — motor `auto` con cota certificada

## Qué muestra la demo

Sobre la instancia **simulada** `instances/stress/two_alviks_high_load.yaml` (célula de fabricación flexible
**simulada**, con dos AMR; el proyecto es un prototipo de investigación solo en simulación, AGENTS.md §1) la demo
ejecuta de punta a punta el motor de P15:

1. valida la instancia;
2. resuelve con `fms solve --profile auto` (selección por presupuesto, tabla `p15-t10a-v1`) y publica el plan, la
   cota certificada y `budget_selection.json`;
3. comprueba el plan con el validador independiente (`fms verify`);
4. comprueba el certificado de la cota (`fms verify-bound`) y la brecha que nombra;
5. regenera con un comando las tablas de `results/p15_*` y las compara con las versionadas (`regenerate.py`).

## Preparar un clon limpio

Fuera del bloque de la demo (una sola vez):

```sh
git clone <url-del-repositorio> fms_project && cd fms_project
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock --require-hashes
pip install -e . --no-deps
```

## Comandos

El bloque se ejecuta con `/bin/sh -e` desde la raíz del clon, con `fms` y `python` en el PATH. Todo lo que
escribe va bajo `artifacts/` (ignorado por Git).

<!-- demo:begin -->
```sh
fms validate-instance --instance instances/stress/two_alviks_high_load.yaml
fms solve --profile auto --budget-seconds 30 --decision both --instance instances/stress/two_alviks_high_load.yaml --out artifacts/p15_demo/solve
fms verify --instance instances/stress/two_alviks_high_load.yaml --plan artifacts/p15_demo/solve/plan.json > artifacts/p15_demo/verify.json
fms verify-bound --instance instances/stress/two_alviks_high_load.yaml --certificate artifacts/p15_demo/solve/bound_certificate.json --makespan 1258
python tools/p15_analysis/regenerate.py artifacts/p15_demo/regen
```
<!-- demo:end -->

Nota: `--makespan 1258` es el makespan del plan ganador de esta ejecución (ver «Resultado»); si el plan
cambiase, el valor debe leerse de `artifacts/p15_demo/solve/budget_selection.json` (`gap.makespan_ticks`).

## Qué mirar

- `artifacts/p15_demo/solve/budget_selection.json`: las etapas (`spatial_portfolio`, `certified_bound`,
  `analytic_relaxation`), el presupuesto de cada una (`budget_wall_seconds`), su clase (`stage_class`), el
  ganador (`winner`: plan `spatial_portfolio`, cota `certified_bound`), la cota con nombre (`bound_name`) y su
  certificado (`bound_certificate.json`).
- `artifacts/p15_demo/verify.json`: el plan validado por `fms verify` (`"valid": true`).
- Salida de `fms verify-bound`: `"valid": true` y la brecha que nombra la cota (`gap`).
- Salida de `regenerate.py`: `"all_match": true`, sin `mismatches` ni `script_failures`.
- Las tres magnitudes de P15 (primer plan válido, mejor plan, cota y brecha) van por separado en
  `results/p15_final/summary.md` (motor final) y `results/p15_baseline/summary.md` (línea base).

## Resultado

Ejecución del bloque sobre `main` (110e770), un solo proceso, OR-Tools de `requirements.lock`:

- `fms validate-instance`: instancia válida.
- Plan ganador: etapa `spatial_portfolio`, estado FEASIBLE (mejor plan encontrado, **no** demostrado óptimo),
  makespan **1258**, `plan_hash` `dc4be901874b79aa1d7f90458c32ddd6c7400d46dea8ab0c110eba2cb9c4e37d`
  (el que escribe `stages[0].plan_hash` de `budget_selection.json` en esta ejecución; es estable entre repeticiones
  del mismo entorno, pero otro entorno produjo `c4231b1e…` con el mismo makespan 1258, así que no lo uses como
  identificador entre máquinas: compara con tu propio `budget_selection.json`).
- Cota certificada: nombre `machine_window`, valor **182**. La relajación sin certificado `analytic_route_mode_dp`
  (160) se publica aparte y no cuenta como cota demostrada.
- Brecha: (1258 − 182) / 1258 = 1076/1258 = 0,8553 (`makespan_respects_bound: true`).
- `fms verify`: `valid: true`. `fms verify-bound`: `valid: true`, cota `machine_window` = 182.
- `regenerate.py`: `all_match: true`.
- Tiempo de pared: unos 20 s para `fms solve` (presupuesto 30 s) y menos de 1 s para `regenerate.py`.

Estas cifras coinciden con la referencia del Decisor (makespan 1258, cota `machine_window` 182).

Resultado científico de P15 (EXPERIMENTS.md, P15-T12, citado tal cual, sin recalcular): H15-1 NEGATIVE
(a W = 300 s, 21 casos: 0 victorias, 0 derrotas, 21 empates) y H15-2 NEGATIVE (mediana de gap_base − gap_final
= −0,040609, porque la cota certificada es más débil que la relajación sin certificado de la línea base). La
brecha de la demo es grande porque la cota certificada es débil, no porque el plan sea necesariamente malo.
