# P15-T13 — Regeneración con un comando de results/p15_*

Comando: `python tools/p15_analysis/regenerate.py OUT_DIR [--results DIR]`.

Salida JSON del caso limpio (última línea de stdout, exit 0):

    {"all_match": true, "mismatches": [], "script_failures": []}

Oráculo (`check_t13.py`): `ORACLE PASS`.

Tests (`run_suite.sh tests/unit/test_p15_regenerate.py`): 5 passed.
pyflakes sin avisos. Los 17 ficheros derivados se regeneran idénticos byte a byte.
