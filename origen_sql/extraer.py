#!/usr/bin/env python3
"""Paso 1 del pipeline: saca los CSV del sistema de origen (la base SQLite que hace de
SQL Server de la institución inventada), como el export nocturno de un sistema real.

- Escribe origen/*.csv con las mismas columnas y el mismo formato de siempre.
- Si un archivo no cambió, queda byte por byte igual y bronce no lo vuelve a cargar
  (lo reconoce por su huella). Si el DBA corrigió algo, el archivo cambia, bronce lo
  guarda como una entrega nueva (sin pisar la anterior) y plata usa la última.
- Escribe también origen/errores_sembrados.json con los errores sembrados que quedan
  (el DBA los descuenta al corregir): es contra lo que compara validar_plata.

Si no existe la base (origen_sql/crear_base.py), no hace nada: se usan los CSV que
ya están en origen/.

Uso: .venv/bin/python origen_sql/extraer.py
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crear_base import BASE, BD, ORIGEN, TABLAS  # noqa: E402

sys.path.insert(0, str(BASE / "gobierno"))
import circuito  # noqa: E402


def contenido_csv(columnas: list[str], filas: list[tuple]) -> bytes:
    """Mismo formato que generar_datos.py (csv.DictWriter por defecto: \\r\\n)."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(columnas)
    w.writerows(filas)
    return buf.getvalue().encode("utf-8")


def main() -> int:
    if not BD.exists():
        print(f"No hay sistema de origen ({BD.relative_to(BASE)}): se usan los CSV de origen/ tal cual.")
        print("Para armarlo: .venv/bin/python origen_sql/crear_base.py")
        circuito.anotar("extraer_origen", base=False)
        return 0
    cambiaron, iguales = [], []
    with sqlite3.connect(BD) as con:
        for tabla, archivos in TABLAS.items():
            for archivo, cols in archivos:
                donde = "WHERE _archivo = ?" if len(archivos) > 1 else ""
                filas = con.execute(f"SELECT {', '.join(cols)} FROM {tabla} {donde} ORDER BY _fila",
                                    [archivo] if donde else []).fetchall()
                nuevo = contenido_csv(cols, filas)
                destino = ORIGEN / archivo
                viejo = destino.read_bytes() if destino.exists() else b""
                if hashlib.sha256(nuevo).digest() == hashlib.sha256(viejo).digest():
                    iguales.append(archivo)
                else:
                    destino.write_bytes(nuevo)
                    cambiaron.append(archivo)
                print(f"  {archivo:<18} {len(filas):>6} filas  {'CAMBIÓ' if archivo in cambiaron else 'igual'}")
        sembrados = json.loads(con.execute("SELECT documento FROM control_sembrados").fetchone()[0])
    (ORIGEN / "errores_sembrados.json").write_text(json.dumps(sembrados, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    print(f"Extraído del sistema de origen: {len(cambiaron)} archivo(s) con cambios, {len(iguales)} igual(es).")
    circuito.anotar("extraer_origen", base=True, cambiaron=len(cambiaron), iguales=len(iguales))
    return 0


if __name__ == "__main__":
    sys.exit(main())
