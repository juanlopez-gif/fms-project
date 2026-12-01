# ADR 0004 — Presupuesto local finito para el proyecto completo

Decisor: /root. Autorización: petición explícita de ejecutar P0–P10 con dos rondas
independientes y continuar automáticamente; no se autoriza gasto monetario extra.

El presupuesto inicial de arranque (3600 s, 40 llamadas) no cubría siquiera las
44 revisiones mínimas A/B de once fases, además de planificación y ejecución.
Se revisa explícitamente el presupuesto técnico a 14400 s de tiempo total,
96 llamadas y 3600 s de solver. Se mantienen backend host, integración serial y
monetary_limit=0. No hay llamadas a un proveedor de API externo ni permisos nuevos.
La revisión es finita y no habilita un bucle ilimitado; cuota/runtime reales del
anfitrión siguen siendo límites externos y deben producir checkpoint si se agotan.

La API revise_budget conserva started_at, consumo y todo el journal; registra la
decisión, presupuesto anterior y nuevo. No admite aumentar presupuesto monetario
ni cambiar proveedor/concurrencia. No altera ninguna puerta de aceptación.
Los tests y revisiones de P0 se repetirán junto a P2 sobre el snapshot resultante.
