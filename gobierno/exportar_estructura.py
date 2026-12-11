#!/usr/bin/env python3
"""Exporta la estructura de la UNRE para cargarla en Vigía datos (herramienta propia de gobernanza).

Genera dos archivos en gobierno/exportes/, con el formato exacto que Vigía datos espera:

    consulta1_estructura.xlsx    tablas, vistas, columnas y tipos (Consulta 1)
    consulta2_dependencias.xlsx  de qué tabla sale cada vista: el linaje (Consulta 2)
    consulta3_relaciones.xlsx    claves y relaciones (Consulta 3), sacadas de las
                                 pruebas de dbt (unique = clave, relationships = relación)

Van en Excel y no en CSV a propósito: la librería con la que Vigía datos lee planillas
confunde un CSV que empieza con la palabra "TABLE" (como TABLE_SCHEMA) con otro
formato (DIF) y lo lee vacío. La guía de Vigía datos también pide Excel.

Cómo:
1. Registra en DuckDB (piloto_medallon.duckdb) una vista por cada tabla Delta del
   lakehouse, en tres esquemas: bronce, plata y cuarentena. Así DuckDB (y después
   dbt) leen lo mismo que escribió Spark. Si dbt ya armó oro (esquema oro de
   esta misma base), también lo exporta.
2. Lee information_schema de DuckDB, que tiene las mismas columnas que la Consulta 1
   de SQL Server, y la escribe con los mismos encabezados.

Solo exporta estructura (nombres y tipos), nunca filas de datos: igual que en Vigía datos.

En DuckDB todo queda registrado como vista, pero en el lakehouse bronce y cuarentena
son tablas (de origen y de registro) y plata es la capa curada. TABLE_TYPE se exporta
según esa capa, porque Vigía datos decide con él qué es origen (tabla) y qué es plata (vista).

Uso:
    .venv/bin/python gobierno/exportar_estructura.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
from openpyxl import Workbook

BASE = Path(__file__).resolve().parent.parent
LAKEHOUSE = BASE / "lakehouse"
DB = BASE / "piloto_medallon.duckdb"
SALIDA = BASE / "gobierno" / "exportes"
MANIFIESTO_DBT = BASE / "target" / "manifest.json"
ENCABEZADOS_3 = ["TABLE_NAME", "CONSTRAINT_TYPE", "CONSTRAINT_NAME", "COLUMN_NAME",
                 "tabla_referida", "columna_referida"]

# carpeta del lakehouse -> (prefijo de las tablas, esquema en DuckDB, TABLE_TYPE para Vigía datos)
CAPAS = [
    ("bronce", "bronce_", "bronce", "BASE TABLE"),
    ("plata", "plata_", "plata", "VIEW"),
    ("plata", "cuarentena_", "cuarentena", "BASE TABLE"),
]

# Linaje: de qué tablas sale cada vista de plata (lo que lee spark/plata.py).
DEPENDENCIAS = {
    "plata_carreras": ["bronce_carreras"],
    "plata_alumnos": ["bronce_alumnos", "plata_carreras"],
    "plata_facturas": ["bronce_facturas"],
    "plata_pagos": ["bronce_pagos", "bronce_facturas"],
    # oro (dbt, etapa 7): lo que leen los modelos de models/oro/
    "oro_deuda_vencida_por_alumno": ["plata_alumnos", "plata_facturas", "plata_pagos"],
    "oro_deuda_excluida": ["plata_alumnos", "plata_facturas", "plata_pagos"],
    "oro_metrica_deuda_vencida": ["oro_deuda_vencida_por_alumno", "oro_deuda_excluida"],
    "oro_historico_deuda_vencida": ["oro_metrica_deuda_vencida"],
}

ENCABEZADOS_1 = ["TABLE_SCHEMA", "TABLE_NAME", "TABLE_TYPE", "COLUMN_NAME", "DATA_TYPE",
                 "CHARACTER_MAXIMUM_LENGTH", "ORDINAL_POSITION"]
ENCABEZADOS_2 = ["esquema", "vista", "depende_de"]


def tablas_delta(carpeta: str, prefijo: str) -> list[Path]:
    raiz = LAKEHOUSE / carpeta
    return sorted(p for p in raiz.glob(f"{prefijo}*") if (p / "_delta_log").is_dir())


def guardar_excel(ruta: Path, encabezados: list[str], filas: list[list]) -> None:
    libro = Workbook()
    hoja = libro.active
    hoja.title = "resultado"
    hoja.append(encabezados)
    for fila in filas:
        hoja.append(fila)
    libro.save(ruta)


def registrar(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[str, str]]:
    """Crea una vista DuckDB por tabla Delta. Devuelve nombre -> (esquema, TABLE_TYPE)."""
    objetos = {}
    for carpeta, prefijo, esquema, tipo in CAPAS:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
        for ruta in tablas_delta(carpeta, prefijo):
            nombre = ruta.name
            con.execute(f"CREATE OR REPLACE VIEW {esquema}.{nombre} AS "
                        f"SELECT * FROM delta_scan('{ruta.as_posix()}')")
            objetos[nombre] = (esquema, tipo)
    # Oro no está en el lakehouse: lo arma dbt como tablas dentro de esta misma
    # base (esquema oro). Para Vigía son objetos de reporte: se exportan como
    # VIEW y Vigía los reconoce como oro por el prefijo oro_ (Reglas → prefijos
    # de reporte).
    for (nombre,) in con.execute("""SELECT table_name FROM information_schema.tables
                                    WHERE table_schema = 'oro' ORDER BY table_name""").fetchall():
        objetos[nombre] = ("oro", "VIEW")
    return objetos


def relaciones_de_dbt(objetos: dict) -> list[list]:
    """Claves y relaciones a partir de las pruebas de dbt (target/manifest.json).

    En SQL Server la consulta 3 lee las restricciones de la base. Acá no hay
    restricciones: lo que garantiza las claves y las relaciones son las pruebas
    de dbt. Una prueba unique (que frena) = clave; una relationships = relación.
    Las que solo avisan (severity warn) como unique no se cuentan: hoy no se cumplen.
    Solo entran tablas que también van en la consulta 1 (las que Vigía conoce); si
    una tabla tiene dos columnas únicas, la segunda va como UNIQUE.
    """
    if not MANIFIESTO_DBT.is_file():
        return []
    nodos = json.loads(MANIFIESTO_DBT.read_text(encoding="utf-8")).get("nodes", {})
    nombre = lambda texto: (re.findall(r"'([^']+)'", str(texto)) or [""])[-1]
    filas = set()
    for n in nodos.values():
        meta = n.get("test_metadata") or {}
        kw = meta.get("kwargs", {})
        tabla, col = nombre(kw.get("model")), kw.get("column_name")
        if tabla not in objetos or not col:
            continue
        if meta.get("name") == "unique" and n.get("config", {}).get("severity", "error").lower() != "warn":
            filas.add((tabla, "PRIMARY KEY", f"pk_{tabla}_{col}", col, None, None))
        elif meta.get("name") == "relationships" and nombre(kw.get("to")) in objetos:
            filas.add((tabla, "FOREIGN KEY", f"fk_{tabla}_{col}", col, nombre(kw.get("to")), kw.get("field")))
    salida, con_clave = [], set()
    for f in sorted(filas, key=lambda f: (f[0], f[1] != "PRIMARY KEY", f[3])):
        f = list(f)
        if f[1] == "PRIMARY KEY":
            if f[0] in con_clave:
                f[1], f[2] = "UNIQUE", f[2].replace("pk_", "uq_", 1)
            con_clave.add(f[0])
        salida.append(f)
    return salida


def main() -> None:
    if not LAKEHOUSE.is_dir():
        raise SystemExit("No existe lakehouse/: corré antes spark/bronce.py y spark/plata.py")
    SALIDA.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB))
    try:
        con.execute("INSTALL delta; LOAD delta")
        objetos = registrar(con)
        if not objetos:
            raise SystemExit("No encontré tablas en lakehouse/bronce ni lakehouse/plata")

        filas = con.execute("""
            SELECT table_schema, table_name, column_name, data_type,
                   character_maximum_length, ordinal_position
            FROM information_schema.columns
            WHERE table_schema IN ('bronce', 'plata', 'cuarentena', 'oro')
            ORDER BY table_schema, table_name, ordinal_position
        """).fetchall()
        guardar_excel(SALIDA / "consulta1_estructura.xlsx", ENCABEZADOS_1, [
            [esquema, tabla, objetos[tabla][1], columna, tipo.lower(), largo, pos]
            for esquema, tabla, columna, tipo, largo, pos in filas
        ])
        guardar_excel(SALIDA / "consulta2_dependencias.xlsx", ENCABEZADOS_2, [
            [objetos[vista][0], vista, o]
            for vista, origenes in DEPENDENCIAS.items() if vista in objetos for o in origenes
        ])

        relaciones = relaciones_de_dbt(objetos)
        if relaciones:
            guardar_excel(SALIDA / "consulta3_relaciones.xlsx", ENCABEZADOS_3, relaciones)

        print(f"{'objeto':<30} {'esquema':<11} {'tipo':<11} {'columnas':>8} {'filas':>7}")
        for nombre, (esquema, tipo) in sorted(objetos.items(), key=lambda x: (x[1][0], x[0])):
            ncol = sum(1 for f in filas if f[1] == nombre)
            n = con.execute(f"SELECT count(*) FROM {esquema}.{nombre}").fetchone()[0]
            print(f"{nombre:<30} {esquema:<11} {tipo:<11} {ncol:>8} {n:>7}")
        print(f"\nConsulta 1: {len(filas)} columnas -> {SALIDA / 'consulta1_estructura.xlsx'}")
        print(f"Consulta 2: linaje de {len(DEPENDENCIAS)} vistas -> {SALIDA / 'consulta2_dependencias.xlsx'}")
        if relaciones:
            claves = sum(1 for r in relaciones if r[1] != "FOREIGN KEY")
            print(f"Consulta 3: {claves} claves y {len(relaciones) - claves} relaciones (de las pruebas de dbt) "
                  f"-> {SALIDA / 'consulta3_relaciones.xlsx'}")
        else:
            print("Consulta 3: no hay target/manifest.json (corré dbt antes) -> no se exporta")
    finally:
        con.close()


if __name__ == "__main__":
    main()
