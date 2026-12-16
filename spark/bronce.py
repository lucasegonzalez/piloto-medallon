#!/usr/bin/env python3
"""Carga los CSV de origen/ en tablas Delta de la capa BRONCE.

Reglas de la capa bronce:
- Append-only: nunca borra ni pisa datos.
- Todas las columnas de origen quedan como texto (string), tal cual vienen.
- Columnas técnicas agregadas: _ingested_at, _source_file, _file_sha256, _batch_id.
- Manifiesto Delta en lakehouse/bronce/_manifiesto.
- Idempotente por sha256: si el archivo ya se cargó, se saltea (no duplica).
- Reparación de cargas cortadas: si la tabla ya tiene filas con ese sha256 pero
  falta en el manifiesto, no se vuelve a agregar: se completa el manifiesto
  ("REPARADO").
- pagos.csv y pagos_2025_12.csv comparten la tabla bronce_pagos (batches distintos).

Uso:
    .venv/bin/python spark/bronce.py
    SPARK_MASTER=local[1] .venv/bin/python spark/bronce.py   # si falta memoria
    SPARK_UI=true SPARK_UI_ESPERA=900 .venv/bin/python spark/bronce.py  # interfaz en :4040
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

# Spark lanza los workers con el intérprete de PYSPARK_PYTHON (si no, usaría el
# python3 del sistema, 3.9 en Monterey). entorno.py lo fija y, si existe .jdk/,
# también JAVA_HOME.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import entorno  # noqa: E402,F401  (PYSPARK_PYTHON y JAVA_HOME del proyecto)

from delta import configure_spark_with_delta_pip
from delta.tables import DeltaTable
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (LongType, StringType, StructField, StructType,
                               TimestampType)

BASE = Path(__file__).resolve().parent.parent
ORIGEN = BASE / "origen"
LAKEHOUSE = BASE / "lakehouse"
BRONCE = LAKEHOUSE / "bronce"
MANIFIESTO = BRONCE / "_manifiesto"

# Orden de carga (pagos antes que pagos_2025_12 para que el "dato tardío" sea el último).
ORDEN = ["carreras.csv", "alumnos.csv", "facturas.csv", "pagos.csv", "pagos_2025_12.csv"]

MANIF_SCHEMA = StructType([
    StructField("archivo", StringType(), False),
    StructField("sha256", StringType(), False),
    StructField("filas", LongType(), False),
    StructField("tamano_bytes", LongType(), False),
    StructField("fecha_carga", TimestampType(), False),
    StructField("batch", StringType(), False),
])

TABLAS = ["bronce_carreras", "bronce_alumnos", "bronce_facturas", "bronce_pagos"]


def build_spark() -> SparkSession:
    master = os.environ.get("SPARK_MASTER", "local[2]")
    BRONCE.mkdir(parents=True, exist_ok=True)
    builder = (
        SparkSession.builder
        .appName("bronce-medallon")
        .master(master)
        .config("spark.driver.memory", "1g")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.warehouse.dir", str(LAKEHOUSE / "spark-warehouse"))
        .config("spark.ui.enabled", os.environ.get("SPARK_UI", "false"))
        # Fechas en Parquet como instante UTC explícito (no el INT96 viejo, que otros lectores,
        # como la extensión Delta de DuckDB, interpretan como hora local). Ver docs/estandares.md.
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CONTRATO = BASE / "gobierno" / "contrato_origen.yml"


def leer_contrato() -> dict:
    import yaml
    return yaml.safe_load(CONTRATO.read_text(encoding="utf-8"))


def revisar_contrato(fname: str, contrato: dict) -> str | None:
    """None si el encabezado coincide con el contrato; si no, qué está mal (en criollo)."""
    import csv
    import fnmatch
    regla = next((a for a in contrato["archivos"] if fnmatch.fnmatch(fname, a["patron"])), None)
    if regla is None:
        return "no está en el contrato (gobierno/contrato_origen.yml)"
    with open(ORIGEN / fname, encoding="utf-8", newline="") as fh:
        encabezado = [c.strip() for c in next(csv.reader(fh), [])]
    esperado = list(regla["columnas"])
    if encabezado == esperado:
        return None
    faltan = [c for c in esperado if c not in encabezado]
    sobran = [c for c in encabezado if c not in esperado]
    partes = ([f"faltan {', '.join(faltan)}"] if faltan else []) + \
             ([f"sobran {', '.join(sobran)}"] if sobran else [])
    return "; ".join(partes) or "las columnas vienen en otro orden"


def filas_carga_anterior(spark: SparkSession, fname: str) -> int | None:
    if not DeltaTable.isDeltaTable(spark, str(MANIFIESTO)):
        return None
    r = (spark.read.format("delta").load(str(MANIFIESTO)).where(F.col("archivo") == fname)
         .orderBy(F.col("fecha_carga").desc()).select("filas").first())
    return r["filas"] if r else None


def tabla_destino(fname: str) -> str:
    stem = Path(fname).stem
    return "bronce_pagos" if stem.startswith("pagos") else f"bronce_{stem}"


def sha_cargados(spark: SparkSession) -> set[str]:
    if DeltaTable.isDeltaTable(spark, str(MANIFIESTO)):
        return {r["sha256"] for r in spark.read.format("delta").load(str(MANIFIESTO)).select("sha256").collect()}
    return set()


def registrar_en_manifiesto(spark: SparkSession, fname: str, sha: str, filas: int,
                            fecha: datetime, batch: str) -> None:
    man = spark.createDataFrame(
        [(fname, sha, filas, os.path.getsize(ORIGEN / fname), fecha, batch)],
        schema=MANIF_SCHEMA,
    )
    man.coalesce(1).write.format("delta").mode("append").save(str(MANIFIESTO))


def filas_ya_en_tabla(spark: SparkSession, destino: str, sha: str):
    """Cuenta las filas de la tabla destino que vinieron de este archivo (por sha256).

    Devuelve (filas, batch, fecha). Si la tabla no existe o no hay filas: (0, None, None).
    """
    p = BRONCE / destino
    if not DeltaTable.isDeltaTable(spark, str(p)):
        return 0, None, None
    r = (spark.read.format("delta").load(str(p))
         .where(F.col("_file_sha256") == sha)
         .agg(F.count("*").alias("n"),
              F.max("_batch_id").alias("batch"),
              F.max("_ingested_at").alias("fecha"))
         .first())
    return r["n"], r["batch"], r["fecha"]


def cargar(spark: SparkSession, fname: str, sha: str, ya_cargados: set[str],
           contrato: dict, controles: list) -> bool:
    """Carga un archivo si su sha256 no fue cargado. Devuelve True si cargó."""
    path = ORIGEN / fname
    destino = tabla_destino(fname)
    # El contrato se revisa en cada corrida, se cargue o no el archivo: así el Circuito
    # siempre muestra el estado de todos los archivos del origen, no solo de los nuevos.
    problema = revisar_contrato(fname, contrato)
    ya = sha in ya_cargados
    controles.append({"nombre": f"contrato_{fname}", "sobre": f"origen.{fname}",
                      "que_revisa": "Que el archivo traiga las columnas del contrato con el origen",
                      # Un archivo ya cargado (de antes del contrato) no frena: avisa.
                      "estado": ("warn" if ya else "fail") if problema else "pass",
                      "severidad": "error",
                      "mensaje": (problema + ("; ya estaba cargado: la próxima entrega tiene que cumplir"
                                              if ya else "")) if problema else "columnas como en el contrato"})
    if ya:
        print(f"SALTEADO  {fname:<22} (sha256 ya cargado) -> {destino}")
        return False
    if problema:
        print(f"RECHAZADO {fname:<22} no cumple el contrato: {problema}. No se carga.")
        return False

    df = (spark.read
          .option("header", "true")
          .option("inferSchema", "false")   # todas las columnas como string
          .csv(str(path)))
    filas = df.count()

    if not fname.startswith("pagos_inc_"):
        anterior = filas_carga_anterior(spark, fname)
        lim = contrato.get("volumen") or {}
        if anterior:
            razon = filas / anterior
            fuera = razon < lim.get("min", 0.5) or razon > lim.get("max", 2.0)
            controles.append({"nombre": f"volumen_{fname}", "sobre": f"origen.{fname}",
                              "que_revisa": "Que el archivo llegue con un volumen parecido al de la carga anterior",
                              "estado": "warn" if fuera else "pass", "severidad": "warn", "filas": filas,
                              "mensaje": f"{filas} filas; la carga anterior tenía {anterior} ({razon:.0%})"})
            if fuera:
                print(f"ATENCIÓN  {fname}: llegó con {filas} filas y la carga anterior tenía {anterior} "
                      f"({razon:.0%}). Se carga igual: revisá si el origen mandó todo.")

    # Carga cortada: las filas ya están en la tabla pero falta el manifiesto.
    # Delta escribe cada append de forma atómica (todo o nada), así que si hay
    # filas con este sha256, el archivo entró completo: solo falta registrarlo.
    en_tabla, batch_previo, fecha_previa = filas_ya_en_tabla(spark, destino, sha)
    if en_tabla > 0:
        if en_tabla != filas:
            print(f"ATENCIÓN  {fname}: la tabla tiene {en_tabla} filas de este archivo "
                  f"y el CSV tiene {filas}. Revisar a mano.")
        registrar_en_manifiesto(spark, fname, sha, en_tabla, fecha_previa, batch_previo)
        ya_cargados.add(sha)
        print(f"REPARADO  {fname:<22} {en_tabla:>6} filas ya estaban en {destino}; "
              f"se completó el manifiesto (batch {batch_previo})")
        return False

    batch = datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    ingested_at = datetime.now()
    df_out = (df
              .withColumn("_ingested_at", F.lit(ingested_at))
              .withColumn("_source_file", F.lit(fname))
              .withColumn("_file_sha256", F.lit(sha))
              .withColumn("_batch_id", F.lit(batch)))

    df_out.coalesce(1).write.format("delta").mode("append").save(str(BRONCE / destino))

    # Prueba de fallas: BRONCE_SIMULAR_CORTE=alumnos.csv corta la corrida justo
    # después de escribir la tabla y antes del manifiesto.
    if os.environ.get("BRONCE_SIMULAR_CORTE") == fname:
        raise RuntimeError(f"CORTE SIMULADO después de escribir {destino} y antes del manifiesto")

    registrar_en_manifiesto(spark, fname, sha, filas, ingested_at, batch)

    ya_cargados.add(sha)
    print(f"CARGADO   {fname:<22} {filas:>6} filas -> {destino}  (batch {batch})")
    return True


def main() -> None:
    spark = build_spark()
    try:
        ya_cargados = sha_cargados(spark)
        presentes = [f for f in ORDEN if (ORIGEN / f).exists()]
        for p in sorted(ORIGEN.glob("*.csv")):
            if p.name not in presentes:
                presentes.append(p.name)

        if not presentes:
            print("No hay CSV en origen/. Generá los datos primero (generar_datos.py).")
            return

        contrato = leer_contrato()
        controles: list[dict] = []
        cargados = sum(cargar(spark, fname, sha256_of(ORIGEN / fname), ya_cargados, contrato, controles)
                       for fname in presentes)
        rechazados = [c for c in controles if c["estado"] == "fail"]

        print("\n--- conteos capa bronce ---")
        filas = {}
        for t in TABLAS:
            p = BRONCE / t
            if DeltaTable.isDeltaTable(spark, str(p)):
                filas[t] = spark.read.format('delta').load(str(p)).count()
                print(f"  {t:<18} {filas[t]:>7} filas")
        entorno.anotar_paso("bronce", archivos=len(presentes), cargados=cargados, filas=filas,
                            rechazados=len(rechazados), controles=controles)
        if rechazados:
            raise SystemExit(f"{len(rechazados)} archivo(s) no cumplen el contrato con el origen: "
                             + ", ".join(c["sobre"].removeprefix("origen.") for c in rechazados)
                             + ". Ver gobierno/contrato_origen.yml.")
    finally:
        espera = int(os.environ.get("SPARK_UI_ESPERA", "0"))
        if espera:
            print(f"Interfaz en http://localhost:4040 durante {espera} s...", flush=True)
            time.sleep(espera)
        spark.stop()


if __name__ == "__main__":
    main()
