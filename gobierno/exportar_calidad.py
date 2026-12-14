#!/usr/bin/env python3
"""Exporta la calidad que midió dbt en el formato de la Consulta 5 de Vigía datos.

dbt deja la planilla armada en la tabla calidad.consulta5_vigia (dentro de
piloto_medallon.duckdb). Este script:

1. Comprueba que dbt midió las reglas vigentes: la huella de
   gobierno/reglas_plata.json tiene que ser la misma que la de
   macros/generado_reglas_vigia.sql. Si no, frena.
2. Escribe gobierno/exportes/consulta5_calidad.xlsx (Excel y no CSV, igual que
   la estructura: así Vigía lo lee sin problemas).
   Y gobierno/exportes/errores_para_dba.xlsx: qué filas corregir en el origen,
   con su clave, columna y regla, sin el valor. Ese NO va a Vigía: va al DBA.
3. Muestra un resumen: cada regla contra su umbral, los cruces y cómo salieron
   los tests de la última corrida de dbt.

Después, en Vigía: "Cargar archivo" (arriba a la derecha) y elegir el Excel.
Solo viajan conteos: ningún valor de ninguna fila.

Uso (después de `dbt run` y `dbt test`):
    .venv/bin/python gobierno/exportar_calidad.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb
from openpyxl import Workbook

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "gobierno"))
from generar_dbt import REGLAS, SALIDA as MACRO, huella  # noqa: E402
import circuito  # noqa: E402

BASE_DUCKDB = BASE / "piloto_medallon.duckdb"
EXPORTE = BASE / "gobierno" / "exportes" / "consulta5_calidad.xlsx"
LISTADO_DBA = BASE / "gobierno" / "exportes" / "errores_para_dba.xlsx"
COLUMNAS_DBA = ["vista", "columna_clave", "valor_clave", "columna", "que_fallo",
                "quien_define_la_regla", "codigo", "archivo_origen", "carga", "cargado_en"]
RESULTADOS_DBT = BASE / "target" / "run_results.json"
COLUMNAS = ["tipo", "objeto", "columna", "referencia", "clave", "filas", "vacios",
            "distintos", "ilegibles", "huerfanos", "dias_sin_carga", "fallan"]


def comprobar_huella() -> None:
    m = re.search(r"huella_reglas_vigia\(\) %\}([0-9a-f]{64})", MACRO.read_text(encoding="utf-8"))
    if not m or m.group(1) != huella(REGLAS):
        sys.exit("Las reglas de dbt no son las de gobierno/reglas_plata.json.\n"
                 "Corré .venv/bin/python gobierno/generar_dbt.py y después dbt run y dbt test.")


def leer(con, sql: str) -> list[tuple]:
    try:
        return con.execute(sql).fetchall()
    except duckdb.CatalogException:
        sys.exit("No está la tabla calidad.consulta5_vigia: corré antes `dbt run`.")


def escribir_excel(filas: list[tuple], ruta: Path = EXPORTE, columnas: list[str] = COLUMNAS,
                   hoja_nombre: str = "consulta5") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    libro = Workbook()
    hoja = libro.active
    hoja.title = hoja_nombre
    hoja.append(columnas)
    for f in filas:
        hoja.append(list(f))
    libro.save(ruta)


def resumen_tests() -> str:
    if not RESULTADOS_DBT.is_file():
        return "  (no hay resultados de dbt: corré `dbt test`)"
    datos = json.loads(RESULTADOS_DBT.read_text(encoding="utf-8"))
    if datos.get("args", {}).get("which") not in ("test", "build"):
        return "  (la última corrida de dbt no fue `dbt test`)"
    cuenta: dict[str, int] = {}
    for r in datos["results"]:
        cuenta[r["status"]] = cuenta.get(r["status"], 0) + 1
    frenan = [r["unique_id"].split(".")[2] for r in datos["results"] if r["status"] in ("fail", "error")]
    linea = "  " + " · ".join(f"{k}: {v}" for k, v in sorted(cuenta.items()))
    if frenan:
        linea += "\n  FRENAN: " + ", ".join(frenan)
    return linea


def main() -> None:
    comprobar_huella()
    con = duckdb.connect(str(BASE_DUCKDB), read_only=True)
    filas = leer(con, f"select {', '.join(COLUMNAS)} from calidad.consulta5_vigia "
                      "order by tipo, objeto, columna, referencia")
    escribir_excel(filas)

    print(f"Consulta 5 para Vigía: {len(filas)} filas -> {EXPORTE.relative_to(BASE)}")
    por_tipo: dict[str, int] = {}
    for f in filas:
        por_tipo[f[0]] = por_tipo.get(f[0], 0) + 1
    print("  " + " · ".join(f"{k}: {v}" for k, v in sorted(por_tipo.items())))

    print("\nReglas de Vigía sobre lo que llega (umbral = lo que pidió el área):")
    medidas = []   # para el registro del circuito: solo conteos
    for obj, col, ref, codigo, umbral, total, fallan in leer(con, """
            select objeto, columna, referencia, codigo, umbral, filas, fallan
            from calidad.calidad_reglas order by objeto, columna"""):
        pct = round(100 - fallan * 100 / total, 1) if total else None
        estado = "sin filas" if pct is None else ("OK" if pct >= umbral else "DEBAJO DEL UMBRAL")
        print(f"  {obj:<15} {col:<17} {ref:<20} fallan {fallan:>4} de {total:>6} "
              f"| cumple {pct}% (pide {umbral}%) {estado}")
        medidas.append({
            "tipo": "regla_vigia", "nombre": ref, "codigo": codigo,
            "que_revisa": f"Regla de Vigía sobre {col}", "sobre": f"entrada.{obj}", "columna": col,
            "umbral": umbral, "cumple": pct, "filas": fallan, "evaluadas": total,
            "estado": "sin_filas" if pct is None else ("ok" if pct >= umbral else "debajo"),
            "cuando": circuito.ahora(),
        })

    print("\nCruces en lo que llega (huérfanos = sin su fila en la tabla principal):")
    for obj, col, ref, total, huerfanos in leer(con, """
            select objeto, columna, referencia, filas, huerfanos
            from calidad.calidad_cruces order by objeto"""):
        print(f"  {obj}.{col} -> {ref}: {huerfanos} de {total}")

    # El listado para el DBA: qué filas corregir en el origen (no va a Vigía).
    errores = leer(con, f"select {', '.join(COLUMNAS_DBA)} from calidad.errores_para_dba "
                        "order by vista, columna, valor_clave")
    escribir_excel([[v.replace(tzinfo=None) if hasattr(v, "tzinfo") and v.tzinfo else v for v in f]
                    for f in errores], LISTADO_DBA, COLUMNAS_DBA, "errores")
    print(f"\nListado para el DBA (no va a Vigía): {len(errores)} errores -> {LISTADO_DBA.relative_to(BASE)}")
    por_grupo = []
    for vista, columna, que, n in leer(con, """
            select vista, columna, que_fallo, count(*) from calidad.errores_para_dba
            group by all order by vista, columna"""):
        print(f"  {vista:<15} {columna:<17} {n:>4}  {que}")
        por_grupo.append({"tabla": vista, "columna": columna, "motivo": que, "filas": n})
    circuito.anotar("calidad_medida", reglas=medidas, errores_para_dba=por_grupo,
                    total_errores=len(errores), consulta5_filas=len(filas))

    print("\nÚltima corrida de dbt test:")
    print(resumen_tests())
    print("\nSiguiente paso: en Vigía, \"Cargar archivo\" y elegir el Excel.")


if __name__ == "__main__":
    main()
