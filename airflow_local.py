#!/usr/bin/env python3
"""Airflow en tu computadora, para el circuito del piloto (etapa 8).

    .venv/bin/python airflow_local.py levantar   # pantalla de Airflow en http://localhost:8080
    .venv/bin/python airflow_local.py correr     # corre el circuito entero en la terminal, sin pantalla
    .venv/bin/python airflow_local.py clave      # muestra el usuario y la clave de la pantalla

"levantar" deja Airflow prendido (cortás con Ctrl+C). Adentro, el DAG
"piloto_medallon" se dispara a mano con el botón ▶ (Trigger DAG): no tiene
horario, a propósito.

"correr" es lo mismo que el botón ▶ pero en la terminal (airflow dags test):
sirve para probar sin abrir el navegador. Mientras "levantar" está prendido, usá
el botón y no "correr": dos corridas a la vez se pisarían el lakehouse.

Usa el Airflow de .venv-airflow (separado del .venv del pipeline: Airflow trae
sus propias versiones de librerías y chocaría con dbt). Todo lo de Airflow
(base SQLite, logs, clave) queda en .airflow/, que no se sube a git.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
AIRFLOW = os.environ.get("AIRFLOW_BIN", str(BASE / ".venv-airflow" / "bin" / "airflow"))
HOME = BASE / ".airflow"
PUERTO = os.environ.get("AIRFLOW_PUERTO", "8080")


def entorno() -> dict:
    env = dict(os.environ)
    env.update({
        # "standalone" abre sus partes llamando a "airflow" por nombre: tiene que
        # encontrar el de .venv-airflow primero.
        "PATH": str(Path(AIRFLOW).parent) + os.pathsep + os.environ.get("PATH", ""),
        "AIRFLOW_HOME": str(HOME),
        "AIRFLOW__CORE__DAGS_FOLDER": str(BASE / "dags"),
        "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
        # Sin horario no hay riesgo: el DAG solo corre cuando lo disparás.
        "AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION": "False",
        "AIRFLOW__WEBSERVER__WEB_SERVER_PORT": PUERTO,
        "PILOTO_BASE": str(BASE),
        # Liviano para una máquina de 8 GB: por defecto la pantalla abre 4 procesos
        # y el planificador relee los DAG cada 30 s. Con una sola corrida a la vez,
        # alcanza con uno de cada uno.
        "AIRFLOW__WEBSERVER__WORKERS": "1",
        "AIRFLOW__WEBSERVER__WORKER_REFRESH_BATCH_SIZE": "0",
        "AIRFLOW__CORE__PARALLELISM": "1",
        "AIRFLOW__SCHEDULER__PARSING_PROCESSES": "1",
        "AIRFLOW__SCHEDULER__MIN_FILE_PROCESS_INTERVAL": "120",
        "AIRFLOW__SCHEDULER__DAG_DIR_LIST_INTERVAL": "300",
        # macOS: sin estas dos, los procesos que Airflow abre pueden cerrarse solos.
        "OBJC_DISABLE_INITIALIZE_FORK_SAFETY": "YES",
        "NO_PROXY": "*",
    })
    return env


def airflow(*args: str, silencioso: bool = False) -> int:
    salida = subprocess.DEVNULL if silencioso else None
    return subprocess.call([AIRFLOW, *args], env=entorno(), stdout=salida)


def main() -> int:
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if not Path(AIRFLOW).exists():
        print(f"No encontré Airflow en {AIRFLOW}. Ver README, sección Airflow.")
        return 1
    HOME.mkdir(exist_ok=True)

    if orden == "levantar":
        print(f"Airflow en http://localhost:{PUERTO}  (Ctrl+C para apagarlo)")
        print("Usuario y clave: .venv/bin/python airflow_local.py clave\n")
        return airflow("standalone")

    if orden == "correr":
        if airflow("db", "migrate", silencioso=True) != 0:
            print("No pude preparar la base de Airflow (.airflow/airflow.db).")
            return 1
        codigo = airflow("dags", "test", "piloto_medallon")
        print("\nResultado por tarea: arriba, una línea 'Marking task as SUCCESS/FAILED' por paso.")
        return codigo

    if orden == "clave":
        archivo = HOME / "standalone_admin_password.txt"
        if archivo.exists():
            print(f"Usuario: admin\nClave:   {archivo.read_text().strip()}")
            return 0
        print("Todavía no hay clave: se crea la primera vez que corrés 'levantar'.")
        return 1

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
