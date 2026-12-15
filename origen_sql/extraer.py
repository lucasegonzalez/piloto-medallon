#!/usr/bin/env python3
"""Paso 1 del pipeline: saca los CSV del sistema de origen (la base SQLite que hace de
SQL Server de la institución inventada), como el export nocturno de un sistema real.

- Escribe origen/*.csv con las mismas columnas y el mismo formato de siempre.
- Si un archivo no cambió, queda byte por byte igual y bronce no lo vuelve a cargar
  (lo reconoce por su huella). Si el DBA corrigió algo, el archivo cambia, bronce lo
  guarda como una entrega nueva (sin pisar la anterior) y plata usa la última.
- Escribe también origen/errores_sembrados.json con los errores sembrados que quedan
  (el DBA los descuenta al corregir): es contra lo que compara validar_plata.

Dos formas de extraer, según la tabla (ver docs/estandares.md):
- Foto completa (carreras, alumnos, facturas y la carga inicial de pagos): tablas que
  cambian o son chicas. Se exporta entera; si no cambió, queda igual y no se recarga.
- Incremental con marca de agua (los pagos nuevos): los pagos son hechos que solo se
  agregan. Se traen solo los registrados después de la marca de agua, con una ventana
  de solape (SOLAPE_HORAS, 48 por defecto) para no perder los que se confirmaron tarde.
  Lo que la ventana vuelve a traer y ya había entrado se descarta acá, comparando con
  las claves que ya están en los archivos pagos_inc_*.csv de origen/ (la "zona de
  aterrizaje"): a bronce nunca llega un pago dos veces, aunque se pierda la marca.
  La marca queda en lakehouse/_estado/marca_de_agua.json y avanza solo después de
  escribir el archivo (origen/pagos_inc_<fecha>.csv).

Si no existe la base (origen_sql/crear_base.py), no hace nada: se usan los CSV que
ya están en origen/.

Uso: .venv/bin/python origen_sql/extraer.py
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crear_base import BASE, BD, ORIGEN, TABLAS, asegurar_alta  # noqa: E402

sys.path.insert(0, str(BASE / "gobierno"))
import circuito  # noqa: E402


def contenido_csv(columnas: list[str], filas: list[tuple]) -> bytes:
    """Mismo formato que generar_datos.py (csv.DictWriter por defecto: \\r\\n)."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(columnas)
    w.writerows(filas)
    return buf.getvalue().encode("utf-8")


MARCA = BASE / "lakehouse" / "_estado" / "marca_de_agua.json"
COLS_PAGOS = TABLAS["pagos"][0][1]


def extraer_pagos_incrementales(con: sqlite3.Connection) -> dict:
    """Trae los pagos nuevos desde la marca de agua, con solape y sin repetir."""
    solape = timedelta(hours=float(os.environ.get("SOLAPE_HORAS", "48")))
    estado = json.loads(MARCA.read_text(encoding="utf-8")) if MARCA.exists() else {}
    previo = estado.get("pagos") or {}
    if previo.get("marca"):
        marca = datetime.fromisoformat(previo["marca"])
    else:
        # Primera vez: todo lo de la carga inicial ya está en los archivos de foto completa.
        inicial = con.execute("SELECT max(_alta) FROM pagos WHERE _archivo IS NOT NULL").fetchone()[0]
        marca = datetime.fromisoformat(inicial)
    # Lo que ya aterrizó en origen/ no se vuelve a extraer (aunque la marca se haya perdido).
    ya_extraidos = {fila[0] for f in sorted(ORIGEN.glob("pagos_inc_*.csv"))
                    for fila in list(csv.reader(io.StringIO(f.read_text(encoding="utf-8"))))[1:] if fila}
    desde = marca - solape
    candidatos = con.execute(
        f"SELECT {', '.join(COLS_PAGOS)}, _alta FROM pagos WHERE _archivo IS NULL AND _alta > ? "
        "ORDER BY _alta, _fila", [desde.isoformat()]).fetchall()
    nuevos = [r for r in candidatos if r[0] not in ya_extraidos]
    archivo = None
    if nuevos:
        archivo = ORIGEN / f"pagos_inc_{datetime.now():%Y%m%d-%H%M%S}.csv"
        archivo.write_bytes(contenido_csv(COLS_PAGOS, [r[:-1] for r in nuevos]))
    nueva_marca = max([marca] + [datetime.fromisoformat(r[-1]) for r in candidatos])
    resultado = {
        "marca_antes": marca.isoformat(), "marca": nueva_marca.isoformat(),
        "solape_horas": solape.total_seconds() / 3600,
        "leidos_en_la_ventana": len(candidatos), "descartados_por_solape": len(candidatos) - len(nuevos),
        "nuevos": len(nuevos), "archivo": archivo.name if archivo else None,
    }
    # La marca avanza recién ahora, con el archivo ya escrito.
    estado["pagos"] = {**resultado, "actualizado": datetime.now(timezone.utc).isoformat()}
    MARCA.parent.mkdir(parents=True, exist_ok=True)
    MARCA.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultado


def main() -> int:
    if not BD.exists():
        print(f"No hay sistema de origen ({BD.relative_to(BASE)}): se usan los CSV de origen/ tal cual.")
        print("Para armarlo: .venv/bin/python origen_sql/crear_base.py")
        circuito.anotar("extraer_origen", base=False)
        return 0
    cambiaron, iguales = [], []
    with sqlite3.connect(BD) as con:
        asegurar_alta(con)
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
        inc = extraer_pagos_incrementales(con)
        print(f"  pagos nuevos (incremental): marca de agua {inc['marca_antes'][:16]} -> {inc['marca'][:16]}, "
              f"solape {inc['solape_horas']:g} h; en la ventana {inc['leidos_en_la_ventana']}, "
              f"ya habían entrado {inc['descartados_por_solape']}, nuevos {inc['nuevos']}"
              + (f" -> {inc['archivo']}" if inc["archivo"] else ""))
        sembrados = json.loads(con.execute("SELECT documento FROM control_sembrados").fetchone()[0])
    (ORIGEN / "errores_sembrados.json").write_text(json.dumps(sembrados, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    print(f"Extraído del sistema de origen: {len(cambiaron)} archivo(s) con cambios, {len(iguales)} igual(es).")
    circuito.anotar("extraer_origen", base=True, cambiaron=len(cambiaron) + (1 if inc["archivo"] else 0),
                    iguales=len(iguales), pagos_nuevos=inc["nuevos"],
                    descartados_por_solape=inc["descartados_por_solape"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
