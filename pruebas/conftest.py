"""Configuración común de las pruebas unitarias (pytest).

Se corren con:  .venv/bin/python -m pytest pruebas
No necesitan Java, Spark corriendo, Vigía ni datos: cada prueba arma lo mínimo en una
carpeta temporal. La clave de los seudónimos se fija para no crear archivos en tu máquina.
"""
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
for carpeta in (BASE, BASE / "gobierno", BASE / "spark", BASE / "origen_sql"):
    sys.path.insert(0, str(carpeta))
os.environ.setdefault("CLAVE_SEUDONIMO", "clave-de-prueba")
