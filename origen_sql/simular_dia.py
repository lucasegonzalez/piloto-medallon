#!/usr/bin/env python3
"""Simula un día de trabajo en el sistema de origen: entran pagos nuevos.

Sirve para practicar la ingesta incremental (marca de agua y ventana de solape) sin
tocar nada real. Inserta pagos inventados de facturas que existen, con la hora de
registro (_alta) de ahora. Con --atrasados N, algunos se registran con una hora
anterior a la marca de agua (una transacción que se confirmó tarde): la ventana de
solape tiene que traerlos igual.

Uso:
    .venv/bin/python origen_sql/simular_dia.py                 # 30 pagos nuevos
    .venv/bin/python origen_sql/simular_dia.py --pagos 50 --atrasados 3
Después: .venv/bin/python pipeline.py (entran por "Extraer del origen").
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crear_base import BD, asegurar_alta  # noqa: E402
from extraer import MARCA  # noqa: E402


# Los mismos medios de pago que generar_datos.py.
MEDIOS = ["Efectivo", "Transferencia", "Tarjeta de crédito", "Tarjeta de débito", "Mercado Pago"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pagos", type=int, default=30)
    ap.add_argument("--atrasados", type=int, default=0, help="cuántos con hora anterior a la marca de agua")
    a = ap.parse_args()
    if not BD.exists():
        sys.exit("No hay sistema de origen: .venv/bin/python origen_sql/crear_base.py")
    ahora = datetime.now(timezone.utc)
    marca = None
    if MARCA.exists():
        m = (json.loads(MARCA.read_text(encoding="utf-8")).get("pagos") or {}).get("marca")
        marca = datetime.fromisoformat(m) if m else None
    with sqlite3.connect(BD) as con:
        asegurar_alta(con)
        facturas = con.execute("SELECT nro_factura, monto FROM facturas WHERE CAST(monto AS REAL) > 0 "
                               "ORDER BY _fila").fetchall()
        ultimo = con.execute("SELECT max(CAST(substr(nro_pago, 3) AS INTEGER)) FROM pagos").fetchone()[0] or 0
        prefijo = con.execute("SELECT substr(nro_pago, 1, 2) FROM pagos LIMIT 1").fetchone()[0]
        ancho = len(con.execute("SELECT nro_pago FROM pagos LIMIT 1").fetchone()[0]) - len(prefijo)
        azar = random.Random(int(ahora.timestamp()))
        filas = []
        for i in range(a.pagos):
            nro_factura, monto = azar.choice(facturas)
            atrasado = i < a.atrasados and marca is not None
            alta = (marca - timedelta(hours=1)) if atrasado else ahora
            filas.append((f"{prefijo}{ultimo + 1 + i:0{ancho}d}", nro_factura, "2025-12-30", monto,
                          azar.choice(MEDIOS), alta.isoformat()))
        con.executemany("INSERT INTO pagos (nro_pago, nro_factura, fecha, monto, medio_pago, _alta) "
                        "VALUES (?, ?, ?, ?, ?, ?)", filas)
        con.commit()
    print(f"Entraron {len(filas)} pagos nuevos al sistema de origen"
          + (f" ({min(a.atrasados, len(filas))} con hora anterior a la marca de agua)" if a.atrasados and marca else "")
          + ". Corré el pipeline para traerlos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
