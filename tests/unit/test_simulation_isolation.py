"""Importar el motor de simulación no debe cargar validador, planificador ni ortools.

Usa el src/ bajo prueba (PYTHONPATH explícito), no el fms instalado.
"""
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'src'
CODE = """
import sys, importlib.abc
class G(importlib.abc.MetaPathFinder):
    def find_spec(self, n, p=None, t=None):
        if n.startswith(('fms.scheduling', 'fms.validation', 'ortools')):
            raise SystemExit('forbidden import ' + n)
sys.meta_path.insert(0, G())
import fms.simulation, fms.simulation.engine
assert fms.simulation.__file__.startswith(sys.argv[1]), fms.simulation.__file__
"""


def test_engine_import_does_not_load_validator():
    r = subprocess.run([sys.executable, '-c', CODE, str(SRC)], env={'PYTHONPATH': str(SRC)},
                       cwd=str(SRC.parent), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
