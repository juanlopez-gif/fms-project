# Demo de P16 — mover una máquina y comparar A/B con veredicto honesto

## Qué muestra la demo

Sobre la instancia **simulada** `instances/stress/two_alviks_high_load.yaml` (célula de fabricación flexible
**simulada**, 8 máquinas y 2 AMR; el proyecto es un prototipo de investigación solo en simulación, AGENTS.md §1)
la demo recorre el flujo de P16 desde la CLI, el mismo que usa el editor:

1. valida la instancia;
2. mueve la máquina M3 a (16.0, 13.0) con `fms move-machine` (la validación de la posición vive en Python;
   los buffers y el muelle de M3 se trasladan con ella, ADR 0011);
3. compara el layout A (la instancia) con el layout B (A con M3 movida) con `fms compare --html`, con el mismo
   pedido, el mismo modelo y un único preset para ambos lados (`--budget-seconds 30`);
4. comprueba ambos planes con el validador independiente (`fms verify`) y la cota certificada con
   `fms verify-bound`.

El editor (`fms editor`) es una herramienta local de análisis: lee una instancia y lanza cálculos por lotes; no
controla ninguna célula. Es interactivo, por eso va en la lista manual y no en el bloque de comandos.

Veredictos de la comparación (los calcula `fms.layout.verdict`, INV-014; la demo los cita sin recalcularlos).
UB = última entrega del mejor plan validado de cada lado; LB = mayor cota certificada de ese lado:

| Veredicto | Regla (en este orden) |
|---|---|
| `NOT_COMPARABLE` | falta algo (plan no validado, movimiento rechazado, cota…): la frase dice qué |
| `PROVEN_BETTER` | UB_B < LB_A |
| `PROVEN_NOT_BETTER` | LB_B ≥ UB_A |
| `BEST_KNOWN_BETTER` | UB_B < UB_A |
| `BEST_KNOWN_EQUAL` | UB_B = UB_A |
| `BEST_KNOWN_WORSE` | en otro caso |

«Demostrado» (AGENTS.md §13.4) significa cota con nombre, certificado verificable y mismo pedido y modelo en
ambos lados; solo `PROVEN_BETTER` permite hablar de mejora demostrada. Lo demás es «mejor plan conocido».
Ningún plan o layout se llama óptimo: los planes son `FEASIBLE`.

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
escribe va bajo `artifacts/` (ignorado por Git). Tarda unos 50 s (30 s de pared por lado) y usa unos 360 MB.

<!-- demo:begin -->
```sh
fms validate-instance --instance instances/stress/two_alviks_high_load.yaml
mkdir -p artifacts/p16_demo
fms move-machine --instance instances/stress/two_alviks_high_load.yaml --machine M3 --x 16.0 --y 13.0 --out artifacts/p16_demo/B_moved.json
fms compare --a instances/stress/two_alviks_high_load.yaml --move-machine M3 --x 16.0 --y 13.0 --budget-seconds 30 --out artifacts/p16_demo/compare --html
fms verify --instance artifacts/p16_demo/compare/A_instance.json --plan artifacts/p16_demo/compare/A/plan.json > artifacts/p16_demo/verify_A.json
fms verify --instance artifacts/p16_demo/compare/B_instance.json --plan artifacts/p16_demo/compare/B/plan.json > artifacts/p16_demo/verify_B.json
fms verify-bound --instance artifacts/p16_demo/compare/A_instance.json --certificate artifacts/p16_demo/compare/A/bound_certificate.json --makespan "$(python -c 'import json;print(json.load(open("artifacts/p16_demo/compare/comparison.json"))["verdict"]["ub_a"])')" > artifacts/p16_demo/verify_bound_A.json
fms verify-bound --instance artifacts/p16_demo/compare/B_instance.json --certificate artifacts/p16_demo/compare/B/bound_certificate.json --makespan "$(python -c 'import json;print(json.load(open("artifacts/p16_demo/compare/comparison.json"))["verdict"]["ub_b"])')" > artifacts/p16_demo/verify_bound_B.json
```
<!-- demo:end -->

## Qué mirar

- `artifacts/p16_demo/compare/comparison.json`:
  - `sides.A` y `sides.B`: `status` `VALIDATED`, `last_delivery_ticks`, `dock_waits` por muelle,
    `empty_trips` y `loaded_trips`, y `bounds` (cada cota con `name`, `certified` y `scope`); en B,
    `move` con `status` `ACCEPTED`;
  - `preset` común a ambos lados (presupuesto 30 s, semillas de la instancia, un worker);
  - `verdict`: `verdict`, `ub_a`, `ub_b`, `lb_a`, `lb_b`, `delta_ticks` y la frase.
- `artifacts/p16_demo/compare/comparison.html`: el mismo informe, se abre en el navegador sin servidor y sin
  URLs externas.
- `artifacts/p16_demo/verify_A.json` y `verify_B.json`: `"valid": true` en ambos planes.
- `artifacts/p16_demo/verify_bound_A.json` y `verify_bound_B.json`: `"valid": true` para la cota certificada.
- Una cota sin certificado (`analytic_route_mode_dp`) se muestra aparte y no cuenta como demostrada.

## Comprobación manual del editor

Sobre la instancia simulada de carga alta (no la ejecuta el bloque; requiere navegador):

- [ ] Lanzar `fms editor instances/stress/two_alviks_high_load.yaml --out artifacts/p16_editor` y abrir en la
  misma máquina la URL que imprime (escucha solo en 127.0.0.1 y lleva un token de sesión).
- [ ] Comprobar que el plano SVG muestra las 8 máquinas con sus buffers y muelles.
- [ ] Arrastrar M3 a (16, 13): se acepta (ACCEPTED) y sus buffers y su muelle se trasladan con ella.
- [ ] Intentar M3 en (15, 13): se rechaza con el motivo ARM_REACH y la máquina vuelve a su sitio.
- [ ] Volver a dejar M3 en (16, 13), pulsar Compare y esperar a que termine el cálculo por lotes.
- [ ] Leer el panel A/B (UB, LB, cota con nombre, esperas por muelle) y la frase del veredicto, y comprobar
  que coincide con la de `comparison.json`.
- [ ] Cerrar el servidor (Ctrl+C) y comprobar que solo se ha escrito bajo `artifacts/p16_editor`.

## Resultado

Ejecución del bloque sobre `main` (a25e8f7), un proceso, OR-Tools de `requirements.lock`, preset común
`--budget-seconds 30` (semillas de la instancia: scenario 0, solver 0, un worker), unos 48 s de pared:

- `fms move-machine` y la comparación: M3 → (16.0, 13.0) `ACCEPTED`; A y B `VALIDATED`.
- Veredicto: **BEST_KNOWN_WORSE**.
- UB A (`ub_a`) = **1258**; UB B (`ub_b`) = **1259**; diferencia −1 tick (B tarda 1 tick más).
- LB A (`lb_a`) = **210**; LB B (`lb_b`) = **210**. Cota certificada: `machine_window_travel`. La relajación
  sin certificado `analytic_route_mode_dp` (160) no cuenta como cota demostrada.
- Frase: «B's best known plan is worse; it is not proven that B cannot improve (1 ticks worse in last
  delivery).»
- Esperas en `dock_M3`: A = 160, B = 160 ticks. Viajes: 47 vacíos y 104 cargados en ambos lados.
- `fms verify` de A y de B: `valid: true`. `fms verify-bound` de A y de B: `valid: true`.

Resultado de H16-D («mover M3 a (16.0, 13.0) reduce la última entrega de la instancia de carga alta»), por la
regla mecánica fijada de antemano: **INCONCLUSIVE**. No hay mejora ni demostrada ni siquiera conocida: el mejor
plan conocido de B es 1 tick peor que el de A, y la cota certificada (210) está muy lejos de ambos UB, así que
tampoco se demuestra que B no pueda mejorar.

El resultado vale solo para esta posición, este presupuesto y este preset; no se probaron otras posiciones. No
bloquea la puerta (AGENTS.md §13.2).
