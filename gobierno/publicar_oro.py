#!/usr/bin/env python3
"""Último paso del pipeline: publica oro para el tablero (Looker Studio).

Copia cada tabla de oro, en la versión del rol que se publica (por defecto "tablero",
ver gobierno/politica_acceso.yml), a publicado/<tabla>.csv. Esa versión no tiene datos
personales: los saca dbt (esquema acceso_tablero) según la clasificación de Vigía.
Solo oro: el número certificado. Nunca bronce ni plata. Y nunca oro sin enmascarar.

Solo se publica lo CERTIFICADO (gobierno/certificacion.py). Si la métrica de esta corrida
no queda certificada, las tablas publicadas no se tocan (el tablero sigue con el último
número bueno) y _estado_publicacion.csv lo dice: de cuándo es el dato, si está
certificado y por qué no. Looker muestra ese estado arriba del tablero.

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
import certificacion  # noqa: E402
import circuito  # noqa: E402
import yaml  # noqa: E402

ESTADO_CSV = "_estado_publicacion.csv"
COLUMNAS_ESTADO = ["publicado_en", "dato_certificado_al", "certificada", "motivo", "fecha_corte",
                   "deuda_vencida_total", "alumnos_con_deuda", "alumnos_validados", "rol_publicado"]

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
    from datetime import datetime
    ahora = datetime.now().astimezone().isoformat(timespec="seconds")
    # Se lee de la misma copia que se publica (acceso_<rol>), no de oro directo.
    fila = con.execute("select estado_en_glosario, fecha_corte, deuda_vencida_total, alumnos_con_deuda, "
                       f"alumnos_validados from {esquema}.oro_metrica_deuda_vencida").fetchone()
    cert = certificacion.evaluar(fila[0], certificacion.leer_resultados())
    anterior = leer_estado(SALIDA / ESTADO_CSV)
    if not cert["certificada"]:
        con.close()
        # No se pisa lo publicado: el tablero sigue con el último número certificado.
        estado = {**anterior, "publicado_en": ahora, "certificada": "no",
                  "motivo": f"Esta corrida no quedó certificada: {cert['motivo']}. "
                            "El tablero sigue mostrando el último dato certificado.",
                  "rol_publicado": rol}
        escribir_estado(estado, destino_extra)
        print(f"NO se publica: {cert['motivo']}. Lo publicado sigue siendo el último certificado "
              f"({anterior.get('dato_certificado_al') or 'ninguno todavía'}).")
        circuito.anotar("publicar_oro", tablas=0, filas=0, en_drive=bool(destino_extra), rol=rol,
                        certificada=False, controles=[{
                            "nombre": "publicado_certificado", "sobre": "publicado",
                            "que_revisa": "Que solo se publique un dato certificado",
                            "estado": "warn", "severidad": "warn",
                            "mensaje": f"no se publicó: {cert['motivo']}"}])
        return 0
    # Lo publicado antes que ya no corresponde (por ejemplo, de antes del enmascarado) se borra.
    for viejo in SALIDA.glob("*.csv"):
        if viejo.stem not in tablas and viejo.name != ESTADO_CSV:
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
    escribir_estado({"publicado_en": ahora, "dato_certificado_al": ahora, "certificada": "si",
                     "motivo": cert["motivo"], "fecha_corte": str(fila[1]), "deuda_vencida_total": fila[2],
                     "alumnos_con_deuda": fila[3], "alumnos_validados": fila[4], "rol_publicado": rol},
                    destino_extra)
    print(f"Oro CERTIFICADO publicado para el tablero (rol {rol}): {len(tablas)} tablas en publicado/"
          + (f" y en {destino_extra}" if destino_extra else "") + ".")
    circuito.anotar("publicar_oro", tablas=len(tablas), filas=sum(publicadas.values()),
                    en_drive=bool(destino_extra), rol=rol, certificada=True,
                    controles=[{"nombre": "publicado_certificado", "sobre": "publicado",
                                "que_revisa": "Que solo se publique un dato certificado",
                                "estado": "pass", "severidad": "warn",
                                "mensaje": f"{len(tablas)} tablas certificadas publicadas"}])
    return 0


def leer_estado(archivo: Path) -> dict:
    import csv
    if not archivo.is_file():
        return {}
    with archivo.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    return filas[0] if filas else {}


def escribir_estado(estado: dict, destino_extra: Path | None) -> None:
    """Una fila: de cuándo es el dato, si está certificado y por qué. Lo lee el tablero."""
    import csv
    archivo = SALIDA / ESTADO_CSV
    with archivo.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS_ESTADO, extrasaction="ignore")
        w.writeheader()
        w.writerow({k: estado.get(k, "") for k in COLUMNAS_ESTADO})
    if destino_extra:
        destino_extra.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archivo, destino_extra / ESTADO_CSV)


if __name__ == "__main__":
    sys.exit(main())
