#!/usr/bin/env python3
"""Arma la capa PLATA (y su CUARENTENA) a partir de la capa bronce.

Reglas de la capa plata:
- Se rearma completa en cada corrida desde bronce (overwrite). Delta guarda las
  versiones anteriores, así que el historial no se pierde.
- De bronce se toma solo el último batch de cada archivo de origen.
- Conversión segura de tipos: un valor que no se puede convertir queda en null
  y la regla correspondiente marca la fila; nunca rompe la corrida.
- Cada fila termina en UNO de dos lugares:
    plata_<tabla>       filas válidas, con tipos correctos
    cuarentena_<tabla>  filas inválidas, tal cual vinieron, con dq_errors
                        (lista de reglas que fallaron) e is_valid = false
  Las dos conservan el origen de cada fila (_source_file, _batch_id,
  _file_sha256, _ingested_at).
- Los alumnos duplicados "tipo Splink" (mismo DNI, nombre mal escrito) quedan en
  plata: acá solo se normaliza el DNI. Se resuelven en la etapa 8.

Uso:
    .venv/bin/python spark/plata.py
    SPARK_MASTER=local[1] .venv/bin/python spark/plata.py   # si falta memoria
    SPARK_UI=true SPARK_UI_ESPERA=900 .venv/bin/python spark/plata.py  # interfaz en :4040
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

from delta import configure_spark_with_delta_pip
from pyspark import StorageLevel
from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F

BASE = Path(__file__).resolve().parent.parent
LAKEHOUSE = BASE / "lakehouse"
BRONCE = LAKEHOUSE / "bronce"
PLATA = LAKEHOUSE / "plata"

TECNICAS = ["_source_file", "_batch_id", "_file_sha256", "_ingested_at"]

# Email: algo@dominio.tld, sin espacios ni dos @, dominio sin puntos al borde.
RE_EMAIL = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
RE_FECHA_ISO = r"^\d{4}-\d{2}-\d{2}$"
RE_PERIODO = r"^\d{4}-(0[1-9]|1[0-2])$"
RE_DNI = r"^\d{7,8}$"


def build_spark() -> SparkSession:
    master = os.environ.get("SPARK_MASTER", "local[2]")
    builder = (
        SparkSession.builder
        .appName("plata-medallon")
        .master(master)
        .config("spark.driver.memory", "1g")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.warehouse.dir", str(LAKEHOUSE / "spark-warehouse"))
        .config("spark.ui.enabled", os.environ.get("SPARK_UI", "false"))
        # Fechas imposibles (31/02) -> null en vez de excepción.
        .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
        .config("spark.sql.ansi.enabled", "false")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


# --------------------------------------------------------------------------- #
# Conversión segura de tipos
# --------------------------------------------------------------------------- #
def a_entero(c: str) -> Column:
    return F.expr(f"try_cast(`{c}` AS INT)")


def a_decimal(c: str) -> Column:
    return F.expr(f"try_cast(`{c}` AS DECIMAL(12,2))")


def a_fecha(c: str) -> Column:
    """Solo acepta ISO yyyy-MM-dd y una fecha que exista; si no, null."""
    return F.when(F.col(c).rlike(RE_FECHA_ISO), F.to_date(F.col(c), "yyyy-MM-dd"))


# --------------------------------------------------------------------------- #
# Pasos comunes
# --------------------------------------------------------------------------- #
def leer_bronce(spark: SparkSession, tabla: str) -> DataFrame:
    """Lee la tabla bronce quedándose con el último batch de cada archivo."""
    df = spark.read.format("delta").load(str(BRONCE / tabla))
    ultimos = df.groupBy("_source_file").agg(F.max("_ingested_at").alias("_ingested_at"))
    return df.join(F.broadcast(ultimos), ["_source_file", "_ingested_at"])


def limpiar_texto(df: DataFrame, cols: list[str]) -> DataFrame:
    """trim y '' -> null en cada columna; guarda la fila original en _original."""
    return df.select(
        *[F.when(F.trim(c) == "", None).otherwise(F.trim(c)).alias(c) for c in cols],
        F.struct(*cols).alias("_original"),
        *TECNICAS,
    )


def marcar_duplicados(df: DataFrame) -> DataFrame:
    """_dup = True en la 2.ª, 3.ª... copia de una fila idéntica (la 1.ª queda)."""
    w = (Window.partitionBy(F.sha2(F.to_json("_original"), 256))
         .orderBy("_ingested_at", "_batch_id"))
    return df.withColumn("_dup", F.row_number().over(w) > 1)


def aplicar_reglas(df: DataFrame, reglas: list[tuple[str, Column]]) -> DataFrame:
    """Agrega dq_errors (códigos de las reglas que fallan) e is_valid."""
    fallas = [F.when(cond, F.lit(codigo)) for codigo, cond in reglas]
    return (df
            .withColumn("dq_errors", F.array_compact(F.array(*fallas)))
            .withColumn("is_valid", F.size("dq_errors") == 0))


def escribir(df: DataFrame, nombre: str) -> int:
    (df.coalesce(1).write.format("delta")
       .mode("overwrite").option("overwriteSchema", "true")
       .save(str(PLATA / nombre)))
    return df.count()


def separar_y_escribir(df: DataFrame, tabla: str, cols_plata: list[Column],
                       procesado: datetime) -> DataFrame:
    """Escribe plata_<tabla> y cuarentena_<tabla>. Devuelve la parte válida."""
    df = df.persist(StorageLevel.MEMORY_AND_DISK)
    ts = F.lit(procesado).alias("_processed_at")

    validas = df.where("is_valid").select(*cols_plata, *TECNICAS, ts)
    invalidas = df.where(~F.col("is_valid")).select(
        "_original.*", "dq_errors", "is_valid", *TECNICAS, ts)

    leidas = df.count()
    n_ok = escribir(validas, f"plata_{tabla}")
    n_cu = escribir(invalidas, f"cuarentena_{tabla}")
    estado = "OK" if leidas == n_ok + n_cu else "ERROR: se perdieron filas"
    print(f"{tabla:<9} leídas {leidas:>6} | plata {n_ok:>6} | cuarentena {n_cu:>5} | {estado}")

    df.unpersist()
    return leer_plata(df.sparkSession, f"plata_{tabla}")


def leer_plata(spark: SparkSession, nombre: str) -> DataFrame:
    return spark.read.format("delta").load(str(PLATA / nombre))


def falta(c: str) -> Column:
    return F.col(c).isNull()


# --------------------------------------------------------------------------- #
# Tablas
# --------------------------------------------------------------------------- #
def procesar_carreras(spark: SparkSession, procesado: datetime) -> DataFrame:
    cols = ["id", "nombre", "facultad", "duracion_anios", "cuota_mensual"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_carreras"), cols))
    df = (df.withColumn("id_t", a_entero("id"))
            .withColumn("duracion_t", a_entero("duracion_anios"))
            .withColumn("cuota_t", a_decimal("cuota_mensual")))
    df = aplicar_reglas(df, [
        ("id_invalido", falta("id_t")),
        ("nombre_vacio", falta("nombre")),
        ("duracion_invalida", falta("duracion_t") | (F.col("duracion_t") <= 0)),
        ("cuota_invalida", falta("cuota_t") | (F.col("cuota_t") <= 0)),
        ("duplicado_exacto", F.col("_dup")),
    ])
    return separar_y_escribir(df, "carreras", [
        F.col("id_t").alias("carrera_id"), "nombre", "facultad",
        F.col("duracion_t").alias("duracion_anios"),
        F.col("cuota_t").alias("cuota_mensual"),
    ], procesado)


def procesar_alumnos(spark: SparkSession, carreras: DataFrame, procesado: datetime) -> None:
    cols = ["legajo", "dni", "nombre", "apellido", "email", "fecha_nacimiento",
            "carrera", "sede", "fecha_ingreso"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_alumnos"), cols))
    catalogo = carreras.select(F.col("nombre").alias("carrera"), "carrera_id")
    df = (df.withColumn("dni_t", F.regexp_replace("dni", r"[^0-9]", ""))  # 20.123.456 -> 20123456
            .withColumn("nac_t", a_fecha("fecha_nacimiento"))
            .withColumn("ingreso_t", a_fecha("fecha_ingreso"))
            .join(F.broadcast(catalogo), "carrera", "left"))
    df = aplicar_reglas(df, [
        ("legajo_vacio", falta("legajo")),
        ("dni_invalido", falta("dni_t") | ~F.col("dni_t").rlike(RE_DNI)),
        ("nombre_vacio", falta("nombre")),
        ("apellido_vacio", falta("apellido")),
        ("email_invalido", falta("email") | ~F.col("email").rlike(RE_EMAIL)),
        ("fecha_nacimiento_invalida", falta("nac_t")),
        ("fecha_ingreso_invalida", falta("ingreso_t")),
        ("carrera_vacia", falta("carrera")),
        ("carrera_inexistente", F.col("carrera").isNotNull() & falta("carrera_id")),
        ("duplicado_exacto", F.col("_dup")),
    ])
    separar_y_escribir(df, "alumnos", [
        "legajo", F.col("dni_t").alias("dni"), "nombre", "apellido",
        F.lower("email").alias("email"),
        F.col("nac_t").alias("fecha_nacimiento"),
        "carrera_id", F.col("carrera").alias("carrera_nombre"), "sede",
        F.col("ingreso_t").alias("fecha_ingreso"),
    ], procesado)


def procesar_facturas(spark: SparkSession, procesado: datetime) -> DataFrame:
    """Devuelve el catálogo de TODOS los nro_factura vistos (válidos o no)."""
    cols = ["nro_factura", "legajo", "periodo", "fecha_emision", "vencimiento", "monto"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_facturas"), cols))
    df = (df.withColumn("emision_t", a_fecha("fecha_emision"))
            .withColumn("venc_t", a_fecha("vencimiento"))
            .withColumn("monto_t", a_decimal("monto")))
    df = aplicar_reglas(df, [
        ("nro_factura_vacio", falta("nro_factura")),
        ("legajo_vacio", falta("legajo")),
        ("periodo_invalido", falta("periodo") | ~F.col("periodo").rlike(RE_PERIODO)),
        ("fecha_emision_invalida", falta("emision_t")),
        ("vencimiento_invalido", falta("venc_t")),
        ("monto_invalido", falta("monto_t")),
        ("monto_no_positivo", F.col("monto_t") <= 0),
        ("duplicado_exacto", F.col("_dup")),
    ])
    # Un pago es "huérfano" si su factura no existe en absoluto. Si la factura
    # existe pero quedó en cuarentena (ej. monto negativo), el pago no es
    # huérfano: ese cruce se prueba en dbt (etapa 5).
    todas = df.where(F.col("nro_factura").isNotNull()).select("nro_factura").distinct()
    separar_y_escribir(df, "facturas", [
        "nro_factura", "legajo", "periodo",
        F.col("emision_t").alias("fecha_emision"),
        F.col("venc_t").alias("vencimiento"),
        F.col("monto_t").alias("monto"),
    ], procesado)
    return todas


def procesar_pagos(spark: SparkSession, facturas: DataFrame, procesado: datetime) -> None:
    cols = ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_pagos"), cols))
    existentes = facturas.withColumn("_factura_existe", F.lit(True))
    df = (df.withColumn("fecha_t", a_fecha("fecha"))
            .withColumn("monto_t", a_decimal("monto"))
            .join(F.broadcast(existentes), "nro_factura", "left"))
    df = aplicar_reglas(df, [
        ("nro_pago_vacio", falta("nro_pago")),
        ("nro_factura_vacio", falta("nro_factura")),
        ("fecha_invalida", falta("fecha_t")),
        ("monto_invalido", falta("monto_t")),
        ("monto_no_positivo", F.col("monto_t") <= 0),
        ("medio_pago_vacio", falta("medio_pago")),
        ("factura_inexistente", F.col("nro_factura").isNotNull() & falta("_factura_existe")),
        ("duplicado_exacto", F.col("_dup")),
    ])
    separar_y_escribir(df, "pagos", [
        "nro_pago", "nro_factura",
        F.col("fecha_t").alias("fecha"),
        F.col("monto_t").alias("monto"),
        "medio_pago",
    ], procesado)


def main() -> None:
    spark = build_spark()
    try:
        procesado = datetime.now()
        print(f"--- capa plata (procesado {procesado:%Y-%m-%d %H:%M:%S}) ---")
        carreras = procesar_carreras(spark, procesado)
        procesar_alumnos(spark, carreras, procesado)
        facturas = procesar_facturas(spark, procesado)
        procesar_pagos(spark, facturas, procesado)
        print("Listo. Verificá contra los errores sembrados: spark/validar_plata.py")
    finally:
        espera = int(os.environ.get("SPARK_UI_ESPERA", "0"))
        if espera:
            print(f"Interfaz en http://localhost:4040 durante {espera} s...", flush=True)
            time.sleep(espera)
        spark.stop()


if __name__ == "__main__":
    main()
