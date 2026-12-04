# concurrency_detour_audit (conductores de campaña post-P10, legado)

Origen: ~/fms_salvage_2026-12-02/campaign_scripts.tgz, artifacts/concurrency_detour_audit/ (sha256 1c20854749d86ea46378374fdb0dfbbd484e5c04b655b3a3bc39fdbae8d3fe13)
Commit: NO DETERMINADO — solo hay snapshot c9bc137477b1…; no hay SHA de git en los scripts
OR-Tools: NO DETERMINADO — se buscó ortools/solver_version en los .py/.sh/.yaml de la etapa en el tgz (no hay JSON); solo aparece ortools.__version__ dinámico o nada
Estado: no mantenido

Auditoría de concurrencia y desvíos. Solo aparece el snapshot c9bc1374… (hash de código, no un commit).
Los scripts (.py/.sh de profundidad 1–2) se conservan sin modificar, byte-idénticos, como evidencia histórica.
Pueden referenciar rutas absolutas de ~/fms_project (o /root/...) que ya no existirán, así que no se garantiza que se ejecuten.
Sus cifras no se citan hasta remedirlas en P12 (AGENTS.md §7).
