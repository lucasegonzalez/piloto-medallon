#!/usr/bin/env python3
"""Carga los CSV de origen/ en tablas Delta de la capa BRONCE.

Reglas de la capa bronce:
- Append-only: nunca borra ni pisa datos.
- Todas las columnas de origen quedan como texto (string), tal cual vienen.
- Columnas técnicas agregadas: _ingested_at, _source_file, _file_sha256, _batch_id.
- Manifiesto Delta en lakehouse/bronce/_manifiesto.
- Idempotente por sha256: si el archivo ya se cargó, se saltea (no duplica).
- pagos.csv y pagos_2025_12.csv comparten la tabla bronce_pagos (batches distintos).

Uso:
    .venv/bin/python spark/bronce.py
    SPARK_MASTER=local[1] .venv/bin/python spark/bronce.py   # si falta memoria
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

# Spark lanza los workers con el intérprete de PYSPARK_PYTHON. Si no se fija,
# usa el `python3` del PATH (en macOS Monterey = 3.9) y choca con el driver 3.12.
# Forzamos que workers y driver usen el mismo intérprete del venv.
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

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


def tabla_destino(fname: str) -> str:
    stem = Path(fname).stem
    return "bronce_pagos" if stem.startswith("pagos") else f"bronce_{stem}"


def sha_cargados(spark: SparkSession) -> set[str]:
    if DeltaTable.isDeltaTable(spark, str(MANIFIESTO)):
        return {r["sha256"] for r in spark.read.format("delta").load(str(MANIFIESTO)).select("sha256").collect()}
    return set()


def cargar(spark: SparkSession, fname: str, sha: str, ya_cargados: set[str]) -> bool:
    """Carga un archivo si su sha256 no fue cargado. Devuelve True si cargó."""
    path = ORIGEN / fname
    destino = tabla_destino(fname)
    if sha in ya_cargados:
        print(f"SALTEADO  {fname:<22} (sha256 ya cargado) -> {destino}")
        return False

    df = (spark.read
          .option("header", "true")
          .option("inferSchema", "false")   # todas las columnas como string
          .csv(str(path)))
    filas = df.count()

    batch = datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    ingested_at = datetime.now()
    df_out = (df
              .withColumn("_ingested_at", F.lit(ingested_at))
              .withColumn("_source_file", F.lit(fname))
              .withColumn("_file_sha256", F.lit(sha))
              .withColumn("_batch_id", F.lit(batch)))

    df_out.coalesce(1).write.format("delta").mode("append").save(str(BRONCE / destino))

    man = spark.createDataFrame(
        [(fname, sha, filas, os.path.getsize(path), ingested_at, batch)],
        schema=MANIF_SCHEMA,
    )
    man.coalesce(1).write.format("delta").mode("append").save(str(MANIFIESTO))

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

        for fname in presentes:
            cargar(spark, fname, sha256_of(ORIGEN / fname), ya_cargados)

        print("\n--- conteos capa bronce ---")
        for t in TABLAS:
            p = BRONCE / t
            if DeltaTable.isDeltaTable(spark, str(p)):
                print(f"  {t:<18} {spark.read.format('delta').load(str(p)).count():>7} filas")
    finally:
        espera = int(os.environ.get("SPARK_UI_ESPERA", "0"))
        if espera:
            print(f"Interfaz en http://localhost:4040 durante {espera} s...", flush=True)
            time.sleep(espera)
        spark.stop()


if __name__ == "__main__":
    main()
