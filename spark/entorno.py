"""Prepara el entorno de los scripts de Spark antes de crear la sesión.

- PYSPARK_PYTHON: Spark lanza los workers con ese intérprete; si no se fija,
  puede usar otro Python sin las librerías del .venv.
- JAVA_HOME: si no está definido y el proyecto tiene su propio JDK en .jdk/,
  lo usa. Así no hace falta exportarlo en cada terminal (cada comando de un
  asistente corre en una terminal nueva y lo pierde). Si ya está definido, no
  se toca.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def jdk_del_proyecto() -> Path | None:
    # macOS: .jdk/jdk-17.../Contents/Home/bin/java · Linux: .jdk/jdk-17.../bin/java
    for home in sorted(BASE.glob(".jdk/*/Contents/Home")) + sorted(BASE.glob(".jdk/*")):
        if (home / "bin" / "java").is_file():
            return home
    return None


def preparar() -> None:
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    if not os.environ.get("JAVA_HOME"):
        home = jdk_del_proyecto()
        if home:
            os.environ["JAVA_HOME"] = str(home)


preparar()


def anotar_paso(paso: str, **datos) -> None:
    """Deja constancia de que un paso terminó, para estado.py.

    Escribe lakehouse/_estado/<paso>.json con la fecha y los datos que se pasen.
    No es un dato del pipeline: solo sirve para saber qué se corrió y cuándo.
    """
    import json
    from datetime import datetime, timezone
    destino = BASE / "lakehouse" / "_estado" / f"{paso}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({"fecha": datetime.now(timezone.utc).isoformat(), **datos},
                                  ensure_ascii=False), encoding="utf-8")
