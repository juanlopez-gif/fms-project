# Instancias de clase estrés

## two_alviks_high_load.yaml

Instancia simulada de carga alta: 8 máquinas, 2 vehículos simulados, 24 piezas (trabajos) y 80 operaciones.
No hay robots ni hardware; «Alvik» es solo un nombre.

- Fichero: `instances/stress/two_alviks_high_load.yaml` (`instance_id` `two_alviks_high_load`).
- Clase: estrés (sirve para medir el motor bajo carga; no pertenece a la batería congelada de P14).
- `content_hash`: `de03bfa9de821c80052177802f2f22947bc26c3697dae7ca56874a19587f275f`.
- Procedencia: buzón de entrada (`~/fms_agent_runs/inbox/p15_alvik/instance.yaml`, material no verificado),
  incorporada byte a byte en P15-T01 con su test de validación.

### Comando

```sh
fms solve --profile auto --instance instances/stress/two_alviks_high_load.yaml --out <dir>
```

### Presupuesto

- `solver_config` de la propia instancia: 16 s de CP, 1 worker, semilla 0; resto de parámetros por defecto.
- Límite de reloj de la ejecución: 900 s.

El resultado de la línea base de esta instancia se mide y publica en P15-T03, no aquí.
