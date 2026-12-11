#!/usr/bin/env python3
"""Corre el circuito completo, en orden, y al final muestra el estado.

    .venv/bin/python pipeline.py            # todo
    .venv/bin/python pipeline.py --mostrar  # solo lista los pasos, no corre nada

Pasos:
  1. Reglas de Vigía   gobierno/leer_reglas.py (solo lee la carpeta de Vigía)
  2. Bronce            spark/bronce.py
  3. Plata             spark/plata.py
  4. Validación        spark/validar_plata.py
  5. dbt: medir        dbt run
  6. dbt: probar       dbt test
  7. Excel para Vigía  gobierno/exportar_calidad.py

Si un paso falla, se detiene ahí, salvo las pruebas de dbt: si fallan, igual se
exporta el Excel (Vigía tiene que enterarse justamente cuando la calidad es
mala) y el comando termina con error.

Lo único que no hace es cargar el Excel en Vigía: eso es tuyo, con
"Cargar archivo". Es a propósito: Vigía no se conecta con el pipeline.

Este script es el antecesor de Airflow (etapa 8): la misma cadena de pasos,
pero corrida a mano. En Airflow cada paso va a ser una tarea con su estado.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
PY = str(BASE / ".venv" / "bin" / "python")
DBT = str(BASE / ".venv" / "bin" / "dbt")
VIGIA_PRIVADO = Path(os.environ.get("VIGIA_PRIVADO",
                                    Path.home() / "Developer" / "vigia-prueba" / "privado")).expanduser()

# (nombre, comando, si falla: "frena" o "sigue")
PASOS = [
    ("Reglas de Vigía", [PY, "gobierno/leer_reglas.py"], "frena"),
    ("Bronce", [PY, "spark/bronce.py"], "frena"),
    ("Plata", [PY, "spark/plata.py"], "frena"),
    ("Validación de plata", [PY, "spark/validar_plata.py"], "frena"),
    ("dbt: medir", [DBT, "run"], "frena"),
    ("dbt: probar", [DBT, "test"], "sigue"),
    ("Excel para Vigía", [PY, "gobierno/exportar_calidad.py"], "frena"),
]


def main() -> int:
    if "--mostrar" in sys.argv:
        for i, (nombre, cmd, _) in enumerate(PASOS, 1):
            print(f"{i}. {nombre:<20} {' '.join(Path(c).name if c in (PY, DBT) else c for c in cmd)}")
        return 0

    pasos = list(PASOS)
    if not (VIGIA_PRIVADO / "metadatos.json").is_file():
        print(f"(No encontré la carpeta de Vigía en {VIGIA_PRIVADO}: uso las reglas que ya están "
              "en gobierno/reglas_plata.json.)")
        pasos = pasos[1:]

    fallo_que_sigue = None
    inicio = time.time()
    for i, (nombre, cmd, si_falla) in enumerate(pasos, 1):
        print(f"\n{'=' * 70}\nPaso {i} de {len(pasos)}: {nombre}\n{'=' * 70}", flush=True)
        t = time.time()
        codigo = subprocess.call(cmd, cwd=BASE)
        print(f"--> {nombre}: {'OK' if codigo == 0 else 'FALLÓ'} ({time.time() - t:.0f} s)", flush=True)
        if codigo != 0:
            if si_falla == "frena":
                print(f"\nSe detuvo en el paso {i} ({nombre}). Arreglá eso y volvé a correr.")
                return codigo
            fallo_que_sigue = nombre

    print(f"\nCircuito terminado en {(time.time() - inicio) / 60:.1f} minutos.")
    print("Falta lo tuyo: en Vigía, \"Cargar archivo\" con gobierno/exportes/consulta5_calidad.xlsx.\n")
    subprocess.call([PY, "estado.py"], cwd=BASE)
    return 1 if fallo_que_sigue else 0


if __name__ == "__main__":
    sys.exit(main())
