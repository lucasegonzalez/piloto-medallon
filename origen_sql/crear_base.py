#!/usr/bin/env python3
"""Arma el "sistema de origen" de mentira: una base SQLite que hace de SQL Server de
la institución inventada (UNRE), con los datos que generó generar_datos.py, errores
sembrados incluidos.

Desde acá en adelante, el origen de verdad es esta base, no los CSV:
- `origen_sql/extraer.py` saca los CSV de la base (como el export nocturno de un
  sistema real) y es el primer paso del pipeline.
- `dba/dba_imaginario.py` corrige en esta base, como haría un DBA en el sistema real.

Todo es texto, tal cual vino: el sistema de origen tiene los datos sucios. La columna
_fila es la clave interna de cada registro (como un id autonumérico).

Uso (una vez, después de generar_datos.py):
    .venv/bin/python origen_sql/crear_base.py            # si ya existe, no la toca
    .venv/bin/python origen_sql/crear_base.py --rehacer  # la vuelve a armar desde origen/
"""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ORIGEN = BASE / "origen"
BD = BASE / "origen_sql" / "sistema_origen.sqlite"

# tabla -> [(archivo CSV, columnas)]. pagos viene en dos archivos: el de diciembre
# "llega tarde"; la columna _archivo dice a cuál va cada pago al extraer.
TABLAS = {
    "carreras": [("carreras.csv", ["id", "nombre", "facultad", "duracion_anios", "cuota_mensual"])],
    "alumnos": [("alumnos.csv", ["legajo", "dni", "nombre", "apellido", "email", "fecha_nacimiento",
                                 "carrera", "sede", "fecha_ingreso"])],
    "facturas": [("facturas.csv", ["nro_factura", "legajo", "periodo", "fecha_emision", "vencimiento", "monto"])],
    "pagos": [("pagos.csv", ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"]),
              ("pagos_2025_12.csv", ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"])],
}


# Momento en que el sistema de origen registró cada pago (como un "created_at").
# Los pagos de la carga inicial tienen todos el mismo; los nuevos, la hora en que
# entraron. Es lo que usa la marca de agua para traer solo lo nuevo.
ALTA_INICIAL = "2026-01-01T00:00:00+00:00"


def asegurar_alta(con: sqlite3.Connection) -> None:
    """Agrega la columna _alta a pagos si la base es de antes (sirve para bases viejas)."""
    columnas = [r[1] for r in con.execute("PRAGMA table_info(pagos)")]
    if "_alta" not in columnas:
        con.execute("ALTER TABLE pagos ADD COLUMN _alta TEXT")
        con.execute("UPDATE pagos SET _alta = ?", [ALTA_INICIAL])
        con.commit()


def crear(con: sqlite3.Connection) -> dict[str, int]:
    cuenta = {}
    for tabla, archivos in TABLAS.items():
        columnas = archivos[0][1]
        con.execute(f"DROP TABLE IF EXISTS {tabla}")
        con.execute(f"CREATE TABLE {tabla} (_fila INTEGER PRIMARY KEY, {', '.join(f'{c} TEXT' for c in columnas)}"
                    + (", _archivo TEXT" if len(archivos) > 1 else "") + ")")
        n = 0
        for archivo, cols in archivos:
            with open(ORIGEN / archivo, newline="", encoding="utf-8") as fh:
                filas = [[r[c] for c in cols] + ([archivo] if len(archivos) > 1 else []) for r in csv.DictReader(fh)]
            marcas = ", ".join("?" * (len(cols) + (1 if len(archivos) > 1 else 0)))
            con.executemany(f"INSERT INTO {tabla} ({', '.join(cols)}{', _archivo' if len(archivos) > 1 else ''}) "
                            f"VALUES ({marcas})", filas)
            n += len(filas)
        cuenta[tabla] = n
    asegurar_alta(con)
    # El control de errores sembrados vive con los datos: el DBA lo descuenta al
    # corregir, y validar_plata compara la cuarentena contra lo que queda.
    sembrados = json.loads((ORIGEN / "errores_sembrados.json").read_text(encoding="utf-8"))
    con.execute("DROP TABLE IF EXISTS control_sembrados")
    con.execute("CREATE TABLE control_sembrados (documento TEXT)")
    con.execute("INSERT INTO control_sembrados VALUES (?)", [json.dumps(sembrados, ensure_ascii=False)])
    con.commit()
    return cuenta


def main() -> int:
    if BD.exists() and "--rehacer" not in sys.argv:
        print(f"Ya existe {BD.relative_to(BASE)}: no la toco (usá --rehacer para armarla de nuevo).")
        return 0
    if not (ORIGEN / "alumnos.csv").exists():
        print("No hay CSV en origen/: corré antes .venv/bin/python generar_datos.py")
        return 1
    BD.parent.mkdir(exist_ok=True)
    BD.unlink(missing_ok=True)
    # Una base nueva no tiene los pagos incrementales de la anterior: se va su rastro.
    viejos = sorted(ORIGEN.glob("pagos_inc_*.csv"))
    for f in viejos:
        f.unlink()
    (BASE / "lakehouse" / "_estado" / "marca_de_agua.json").unlink(missing_ok=True)
    if viejos:
        print(f"Borré {len(viejos)} archivo(s) pagos_inc_*.csv y la marca de agua de la base anterior. "
              "Para que bronce tampoco los tenga, empezá de cero (docs/guia-de-uso.md).")
    with sqlite3.connect(BD) as con:
        cuenta = crear(con)
    print(f"Sistema de origen armado: {BD.relative_to(BASE)}")
    for t, n in cuenta.items():
        print(f"  {t:<9} {n:>6} filas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
