#!/usr/bin/env python3
"""Último paso del pipeline: publica oro para el tablero (Looker Studio).

Copia cada tabla de oro, en la versión del rol que se publica (por defecto "tablero",
ver gobierno/politica_acceso.yml), a publicado/<tabla>.csv. Esa versión no tiene datos
personales: los saca dbt (esquema acceso_tablero) según la clasificación de Vigía.
Solo oro: el número certificado. Nunca bronce ni plata. Y nunca oro sin enmascarar.

Si se define PUBLICAR_EN (por ejemplo, una carpeta de Google Drive sincronizada en
la computadora), deja también una copia ahí. Desde Drive: una hoja de Google Sheets
la toma y Looker Studio lee la hoja. También se puede subir el CSV a mano con el
conector "Carga de archivos" de Looker Studio.

Uso: .venv/bin/python gobierno/publicar_oro.py
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import duckdb

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "gobierno"))
import circuito  # noqa: E402
import yaml  # noqa: E402

BD = BASE / "piloto_medallon.duckdb"
SALIDA = BASE / "publicado"


def main() -> int:
    if not BD.exists():
        print("No está la base de dbt: corré antes dbt run.")
        return 1
    SALIDA.mkdir(exist_ok=True)
    destino_extra = Path(os.environ["PUBLICAR_EN"]).expanduser() if os.environ.get("PUBLICAR_EN") else None
    rol = yaml.safe_load((BASE / "gobierno" / "politica_acceso.yml").read_text(encoding="utf-8"))["publicar"]
    esquema = f"acceso_{rol}"
    con = duckdb.connect(str(BD), read_only=True)
    tablas = [t for (t,) in con.execute(
        "select table_name from information_schema.tables where table_schema = ? order by 1", [esquema]).fetchall()]
    if not tablas:
        print(f"No está el esquema {esquema}: corré gobierno/leer_clasificacion.py y dbt run. "
              "No se publica oro sin enmascarar.")
        return 1
    # Lo publicado antes que ya no corresponde (por ejemplo, de antes del enmascarado) se borra.
    for viejo in SALIDA.glob("*.csv"):
        if viejo.stem not in tablas:
            viejo.unlink()
    publicadas = {}
    for t in tablas:
        archivo = SALIDA / f"{t}.csv"
        con.execute(f"COPY (select * from {esquema}.{t}) TO '{archivo}' (HEADER, DELIMITER ',')")
        filas = con.execute(f"select count(*) from {esquema}.{t}").fetchone()[0]
        publicadas[t] = filas
        print(f"  {t:<32} {filas:>6} filas -> {archivo.relative_to(BASE)}")
        if destino_extra:
            destino_extra.mkdir(parents=True, exist_ok=True)
            shutil.copy2(archivo, destino_extra / archivo.name)
    print(f"Oro publicado para el tablero (rol {rol}): {len(tablas)} tablas en publicado/"
          + (f" y en {destino_extra}" if destino_extra else "") + ".")
    circuito.anotar("publicar_oro", tablas=len(tablas), filas=sum(publicadas.values()),
                    en_drive=bool(destino_extra), rol=rol)
    return 0


if __name__ == "__main__":
    sys.exit(main())
