# P16-T07 — Página del editor: plano, arrastre, Compare y panel A/B

## Qué se añade
- `src/fms/editor/page.py`: `render_page()` genera en Python un único documento HTML+CSS+JS en línea, sin
  recursos externos y sin ningún `://` (el `<svg>` en línea no lleva `xmlns`; las figuras se crean con
  `innerHTML`). Los textos visibles vienen de `src/fms/editor/strings.py` (`EDITOR_*`, inglés, D-09).
- Elementos: título `strings.EDITOR_TITLE`; `<svg id="plan">` dibujado desde `GET /api/instance` (máquinas,
  buffers, muelles, brazos con su alcance, fuente/sumidero, plazas de aparcamiento); `#move-status` con los
  motivos (`code: detail`) de un movimiento rechazado; botón Reset; campo de presupuesto (s), `<button id="compare">`,
  botón de cancelar y estado del trabajo; `<section id="ab-panel">` donde se carga, al terminar el trabajo con
  estado DONE, `<iframe src="/api/jobs/<id>/report?token=…">`.
- Arrastre: al soltar una máquina o un brazo se envía `POST /api/move {kind, id, x, y}` y se vuelve a pedir
  `GET /api/instance` para redibujar (ACCEPTED: la máquina con sus buffers y su muelle en el sitio que dio
  `fms.layout.move`; REJECTED: vuelve a su sitio y aparecen los motivos). El JS no valida nada ni calcula
  métricas ni veredictos; la página no contiene códigos ni frases de veredicto ni `ub_*`/`lb_*`.
- `src/fms/editor/server.py`: `PAGE = render_page()`; el argv de cada trabajo termina en `--html` (el trabajo
  escribe también `comparison.html` con `fms.editor.report`; `command.json` graba el argv exacto); ruta nueva
  `GET /api/jobs/<job_id>/report` (mismo control de acceso por token y Host, vale `?token=`): 200 `text/html`
  con los bytes exactos de `<out del trabajo>/compare/comparison.html` si el trabajo está DONE; 409 si existe y
  no está DONE (RUNNING, FAILED, CANCELLED); 404 si el fichero no existe o el id es desconocido o mal formado.
  La ruta del fichero sale solo del trabajo registrado bajo un id validado por `JOB_PATH`. El resto de la
  interfaz de P16-T06 no cambia.

## Tests
- `tests/unit/test_editor_page.py`: estructura, sin URL externa ni lógica de veredicto, página igual con
  cabecera o `?token=`, `/report` (404 desconocido/traversal/mal formado, 200 bytes exactos, 403 sin token,
  `?token=`, 409 en RUNNING/FAILED/CANCELLED, 404 sin fichero), argv con `--html`.
- `tests/integration/test_editor_page_flow.py`: humo por HTTP con `fms editor` como proceso sobre
  `instances/demo/cell_d05.yaml` (abrir, mover M0 a (3.5, 10.0), rechazo de M2 → (11, 11) con motivos,
  Compare con presupuesto 1 → DONE, `/report` = `comparison.html` con la frase de `comparison.json`, shutdown 0).

## Lista de comprobación manual (navegador)
- [ ] `fms editor instances/demo/cell_d05.yaml --out artifacts/editor_demo` y abrir la URL impresa (`url`) en un navegador de la misma máquina.
- [ ] Ver el plano: máquinas M0–M2 con sus buffers y muelles, brazos con el círculo de alcance, fuente, sumidero y plazas de aparcamiento.
- [ ] Arrastrar M0 un poco a la derecha (p. ej. a x≈3.5) y comprobar que sus dos buffers y su muelle le siguen y que `#move-status` dice "Move accepted".
- [ ] Arrastrar M2 a una posición no admisible (p. ej. arriba a la derecha, ≈(11, 11)) y comprobar que vuelve a su sitio y que aparecen los motivos (ARM_REACH, ENDPOINT_BLOCKED…).
- [ ] Pulsar Compare con presupuesto 1–5 s y ver el estado del trabajo (RUNNING → DONE, código de salida); probar también Cancel con un presupuesto largo.
- [ ] En el panel A/B ver las dos animaciones, la última entrega, las esperas por muelle, los viajes en vacío, las cotas y la frase del veredicto.
- [ ] Pulsar Reset y comprobar que el plano vuelve al layout original.
- [ ] Cerrar el servidor (Ctrl+C en la terminal) y comprobar que termina con código 0 y que solo ha escrito bajo `--out`.

## Salida del oráculo
```
$ ~/fms_venv/bin/python /home/iselenovo/fms_agent_runs/tasks/P16-T07/check_t07.py
ORACLE PASS
```
