#!/usr/bin/env python3
"""Verifica la capa plata contra origen/errores_sembrados.json.

Comprueba tres cosas:
1. Conservación: filas de bronce (último batch) = plata + cuarentena, por tabla.
2. Cada error sembrado aparece en cuarentena exactamente las veces esperadas,
   atrapado por la regla que corresponde (de Vigía datos o mecánica). Si falta
   una regla en Vigía, su conteo da 0 y el control falla.
3. Ningún otro código de error aparece (si aparece, una regla atrapó filas
   buenas: es un falso positivo).
Además, los duplicados "tipo Splink" tienen que seguir en plata (mismo DNI
normalizado, dos legajos).

Sale con código 1 si algo no coincide (Airflow lo va a usar en la etapa 7).

Uso:
    .venv/bin/python spark/validar_plata.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import entorno  # noqa: E402,F401  (PYSPARK_PYTHON y JAVA_HOME del proyecto)

from pyspark.sql import functions as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plata import BASE, PLATA, build_spark, leer_bronce  # noqa: E402

ERRORES_JSON = BASE / "origen" / "errores_sembrados.json"

# (tabla, código de regla en plata) -> clave en errores_sembrados.json
ESPERADOS = {
    # reglas de negocio, definidas en Vigía datos
    ("alumnos", "vigia:apellido:condicion"): "vacios_en_campos_obligatorios",
    ("alumnos", "vigia:email:formato"): "emails_mal_formados",
    ("facturas", "vigia:monto:condicion"): "montos_negativos",
    # reglas mecánicas, en spark/plata.py
    ("alumnos", "fecha_nacimiento_no_convertible"): "fechas_mal_formateadas",
    ("alumnos", "carrera_inexistente"): "alumnos_carrera_inexistente",
    ("facturas", "duplicado_exacto"): "filas_duplicadas_exactas",
    ("pagos", "factura_inexistente"): "pagos_factura_inexistente",
}
TABLAS = ["carreras", "alumnos", "facturas", "pagos"]


def main() -> int:
    sembrados = json.loads(ERRORES_JSON.read_text(encoding="utf-8"))["errores_sembrados"]
    spark = build_spark()
    fallas = 0
    incrementales = repetidos = None

    def linea(ok: bool, texto: str) -> None:
        nonlocal fallas
        fallas += 0 if ok else 1
        print(f"  [{'OK' if ok else 'FALLA'}] {texto}")

    try:
        leer = lambda n: spark.read.format("delta").load(str(PLATA / n))  # noqa: E731

        print("1) Conservación de filas (bronce = plata + cuarentena)")
        conteos = {}
        for t in TABLAS:
            b = leer_bronce(spark, f"bronce_{t}").count()
            p, c = leer(f"plata_{t}").count(), leer(f"cuarentena_{t}").count()
            conteos[t] = {"bronce": b, "plata": p, "cuarentena": c}
            linea(b == p + c, f"{t:<9} bronce {b:>6} = plata {p:>6} + cuarentena {c:>5}")

        print("2) Errores sembrados vs. cuarentena")
        encontrados = {}
        for t in TABLAS:
            for r in (leer(f"cuarentena_{t}")
                      .select(F.explode("dq_errors").alias("e"))
                      .groupBy("e").count().collect()):
                encontrados[(t, r["e"])] = r["count"]
        # Para el registro del circuito: cuántas filas por motivo (solo conteos).
        motivos = [{"tabla": t, "motivo": e, "filas": n} for (t, e), n in sorted(encontrados.items())]
        for (t, codigo), clave in ESPERADOS.items():
            esperado = sembrados[clave]["filas"]
            hallado = encontrados.pop((t, codigo), 0)
            linea(hallado == esperado,
                  f"{t:<9} {codigo:<26} esperado {esperado:>4} | en cuarentena {hallado:>4}")

        print("3) Códigos inesperados (falsos positivos)")
        if not encontrados:
            linea(True, "ninguno")
        for (t, codigo), n in sorted(encontrados.items()):
            linea(False, f"{t:<9} {codigo:<26} {n:>4} filas")

        print("4) Duplicados tipo Splink siguen en plata (resolver en la etapa 8)")
        esperado = sembrados["alumno_duplicado_splink"]["filas"]
        pares = (leer("plata_alumnos").groupBy("dni").count()
                 .where("count > 1").count())
        linea(pares == esperado, f"DNI repetidos en plata_alumnos: {pares} (esperado {esperado})")

        print("5) Ingesta incremental: ningún pago dos veces en plata")
        pagos = leer("plata_pagos")
        repetidos = pagos.groupBy("nro_pago").count().where("count > 1").count()
        incrementales = pagos.where(F.col("_source_file").startswith("pagos_inc_")).count()
        linea(repetidos == 0, f"nro_pago repetidos en plata_pagos: {repetidos} (esperado 0); "
                              f"pagos que entraron por incremental: {incrementales}")
    finally:
        spark.stop()

    print("\nRESULTADO:", "todo coincide" if fallas == 0 else f"{fallas} control(es) fallaron")
    entorno.anotar_paso("validar_plata", ok=fallas == 0, fallas=fallas,
                        tablas=conteos, cuarentena_por_motivo=motivos,
                        pagos_incrementales=incrementales, claves_repetidas=repetidos)
    return 0 if fallas == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
