# P13-CI3 — Reparación de main: carrera checkpoint/SIGINT

## Diagnóstico
CI de GitHub, run 47545832121 (merge 73c702a de P13-T03b): `test_interrupt_four_job_actual_and_nominal_then_resume`
falla en `finish(process, {-signal.SIGINT, 130})` con returncode 0. El observador sondeaba el checkpoint cada 5 ms y
enviaba SIGINT al ver `state.completed`; en un host rápido el subproceso terminó antes de la señal. Es una carrera
dependiente de la velocidad del host, no una regresión de P13-T03b. `src/` no cambia.

## Diseño de la barrera (solo test)
`interrupt_after_checkpoint` lanza el subproceso mediante un envoltorio (`BARRIER_WRAPPER`, `python -c`) que envuelve
`RunOutput.checkpoint`: tras escribir con el método original el checkpoint de la ruta vigilada con `state.completed`
no vacío, el proceso queda bloqueado en `signal.pause()` hasta SIGINT. Espera acotada: `SIGALRM` a 120 s y salida 3.
Otras rutas (p. ej. `actual/` al vigilar `comparison/nominal/`) y checkpoints sin finalización no bloquean. La
reanudación y verify-perturbation usan `start()` sin barrera. La interrupción sigue siendo `send_signal(SIGINT)` real.

## Regresión
`test_interrupt_barrier_survives_slow_observer`: el observador espera 2 s tras ver el checkpoint; salida en {-2, 130},
checkpoint válido y sin `receipt.json`. En la base el test no existe (AC1 FAILS_ON_BASE).

## Salida AC1/AC2
AC1: 1 passed (2,9 s). AC2: el test original pasa 5/5 (~18 s cada uno).
