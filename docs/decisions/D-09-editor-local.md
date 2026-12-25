# D-09 — P16: arquitectura del editor local y decisión sobre P16-T00

- **Estado:** decidido (P16-T01). Fecha: 2026-12-25.
- **Alcance:** decisión documental. No cambia código, tests, instancias, herramientas, experimentos,
  resultados, esquema ni oráculos. No implementa el editor, `fms compare` ni P16-T00.
- **Entradas:** `main` en `6c2179e` (Merge P15-GATE); plan `docs/phases/P16_EDITOR_COMPARACION.md`;
  `AGENTS.md` §1 y §13; `EXPERIMENTS.md` (sección P15-T12, hipótesis H15-2); `results/p15_final/analysis.md`;
  `docs/decisions/0011-layout-search.md`; `src/fms/validation/arm_separation.py`; propuesta del usuario del
  2026-12-24 (`INSTRUCTIONS.md` del buzón).
- **Numeración:** D-01…D-08 están ocupados; este ADR es D-09.
- **Invariantes:** ninguno cambia ni se ejerce.

## Contexto

P16 añade un editor de célula y la comparación de layouts. `AGENTS.md` §1 declara fuera de alcance toda
interfaz de red salvo una excepción única: el editor local, un servidor de la biblioteca estándar que el
usuario lanza a mano (`fms editor`), que escucha solo en `127.0.0.1`, exige token de sesión, escribe solo en
su directorio de salida y termina al cerrarlo. Esta ADR concreta esa excepción sin ampliarla.

Las semánticas de movimiento y búsqueda de layouts son las de ADR 0011 (`docs/decisions/0011-layout-search.md`);
el editor no define otras. Además, el usuario propuso una tarea P16-T00 (cotas con precedencias y transporte)
y pidió que su decisión quede escrita aquí; se trata en la sección correspondiente.

## Decisión

1. El servidor usa `http.server` (biblioteca estándar, sin dependencias nuevas). Se lanza a mano con
   `fms editor <instancia> --out <dir>`, escucha solo en `127.0.0.1` y termina limpio al cerrarlo.
2. La página es un único HTML con CSS y JavaScript embebidos, sin recursos externos.
3. La lógica vive en Python: validar movimientos con la semántica de ADR 0011 y calcular el veredicto. El
   JavaScript solo dibuja y envía. Un veredicto calculado en JavaScript está prohibido.
4. Cada cálculo es un subproceso de la CLI (`fms compare`) con presupuesto, uno cada vez y cancelable.
5. Un único preset de evaluación para A y B: mismas semillas, límites y núcleos.
6. La separación entre robots (P16-T02b) usa la comprobación del validador
   `fms.validation.arm_separation.check_arm_separation`, no una segunda definición.
7. El módulo de textos de la interfaz es `src/fms/editor/strings.py`.
8. El invariante COMPARISON HONESTY lo añade P16-T04 a `INVARIANTS.md`; esta ADR solo lo anuncia.

## Seguridad del servidor local

- Solo `127.0.0.1`; nunca otra interfaz.
- Token de sesión aleatorio (módulo `secrets`) exigido en cada petición.
- Comprobación de la cabecera `Host` en cada petición.
- Escribe únicamente bajo `--out` y rechaza rutas fuera de él (resolución de rutas antes de escribir).
- Nunca modifica ficheros de `instances/`.
- Sin autenticación de usuarios, sin usuarios y sin base de datos (prohibidos por el plan).
- Es la excepción única de `AGENTS.md` §1; cualquier otra interfaz de red sigue fuera de alcance.

## Reproducibilidad desde la CLI

Toda comparación del editor se reproduce con `fms compare` y da el mismo `comparison.json` salvo campos de
tiempo. El editor guarda bajo `--out` la línea de comando exacta de cada trabajo. Un editor sin CLI
equivalente queda descartado.

## Idioma de la interfaz

Inglés por defecto. Todos los textos están centralizados en `src/fms/editor/strings.py`; ningún texto de
interfaz queda disperso en el HTML ni en la lógica.

## Cotas para el veredicto (P16-T00)

**Decisión: ADOPTED.** Motivo: H15-2 salió NEGATIVE (`EXPERIMENTS.md`: 63 pares, mediana
gap_base − gap_final = −0,040609; la brecha empeora porque la cota certificada es más débil) y las cotas de
P15-T07 solo suman carga. Con cotas débiles el veredicto casi nunca puede dar PROVEN_BETTER ni
PROVEN_NOT_BETTER.

Alcance orientativo de P16-T00 (FEATURE, riesgo CRITICAL):

- cotas por máquina con cabeza y cola;
- camino crítico de cada trabajo con los viajes mínimos obligatorios;
- certificado entero comprobado por `verify-bound` o un verificador equivalente;
- la cota nunca supera el óptimo conocido de las instancias de oráculo ni el mejor makespan validado de la
  batería;
- pruebas que manipulan certificados;
- nombre propio para cada cota;
- sin componentes aprendidos.

P16-T04 añade el invariante COMPARISON HONESTY a `INVARIANTS.md`.

## Orden de las tareas de P16

P16-T01, P16-T00 y luego T02, T02b, T03, T04, T05, T06, T07, T08. Es válido cualquier orden que respete:
T01 primero; T02 antes de T02b; T02b antes de T03; T03 y T00 antes de T04; T04 antes de T05 y de T07; T02 y
T03 antes de T06; T06 antes de T07; T07 antes de T08.

## Alternativas descartadas

- Framework web externo: añade dependencias sin necesidad.
- Escuchar en 0.0.0.0: expone el editor fuera de la máquina; contradice `AGENTS.md` §1.
- Veredicto en JavaScript: no sería reproducible desde la CLI ni verificable.
- Editor sin CLI equivalente: rompe la reproducibilidad.
- Descartar P16-T00: dejaría el veredicto casi siempre sin cota suficiente (H15-2).

## Consecuencias

- P16-T00 pasa a ser tarea del plan, antes de P16-T04.
- Las tareas T02…T08 deben respetar esta ADR; un cambio de ella requiere una nueva decisión.
- Ninguna cifra de esta ADR se presenta como óptimo ni como demostración.

<!-- D09-DECISIONS-BEGIN -->
```json
{
  "decision_id": "D-09",
  "plan_task": "P16-T01",
  "bind_host": "127.0.0.1",
  "server_library": "http.server",
  "launch_command": "fms editor",
  "session_token": true,
  "host_header_check": true,
  "writes_only_under_out": true,
  "modifies_instances": false,
  "external_resources": false,
  "compute_jobs": "cli_subprocess",
  "concurrent_jobs": 1,
  "jobs_have_budget": true,
  "jobs_cancellable": true,
  "verdict_computed_in": "python",
  "evaluation_preset": "shared",
  "cli_reproducible": true,
  "ui_default_language": "en",
  "comparison_artifact": "comparison.json",
  "arm_separation_check": "fms.validation.arm_separation.check_arm_separation",
  "ui_strings_module": "src/fms/editor/strings.py",
  "p16_t00": {
    "decision": "ADOPTED",
    "reason": "H15-2 salió NEGATIVE y las cotas de P15-T07 solo suman carga: sin cotas más fuertes el veredicto casi nunca podrá decir PROVEN_BETTER ni PROVEN_NOT_BETTER.",
    "evidence": ["EXPERIMENTS.md", "results/p15_final/analysis.md", "AGENTS.md"]
  },
  "task_order": ["P16-T01", "P16-T00", "P16-T02", "P16-T02b", "P16-T03", "P16-T04", "P16-T05", "P16-T06", "P16-T07", "P16-T08"]
}
```
<!-- D09-DECISIONS-END -->
