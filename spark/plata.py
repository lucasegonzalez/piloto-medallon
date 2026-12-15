#!/usr/bin/env python3
"""Arma la capa PLATA (y su CUARENTENA) a partir de la capa bronce.

Reglas de la capa plata:
- Se rearma completa en cada corrida desde bronce (overwrite). Delta guarda las
  versiones anteriores, así que el historial no se pierde.
- De bronce se toma solo el último batch de cada archivo de origen.
- Cada fila termina en UNO de dos lugares:
    plata_<tabla>       filas válidas, con tipos correctos
    cuarentena_<tabla>  filas inválidas, tal cual vinieron, con dq_errors
                        (lista de reglas que fallaron) e is_valid = false
  Las dos conservan el origen de cada fila (_source_file, _batch_id,
  _file_sha256, _ingested_at).

Dos clases de reglas (etapa 5):
- Reglas de NEGOCIO: se definen en Vigía datos (herramienta de gobernanza) y
  llegan en gobierno/reglas_plata.json (lo genera gobierno/leer_reglas.py). Acá
  no se escribe ninguna: si un área cambia una regla, se cambia en Vigía. En
  dq_errors aparecen como "vigia:<columna>:<tipo>".
- Reglas MECÁNICAS: las que necesita el pipeline para funcionar y no son una
  decisión de negocio. Viven en este código:
    <col>_no_convertible   un texto que no se puede convertir a fecha o número
    <col>_vacio            falta una clave sin la cual la fila no se puede procesar
    carrera_inexistente    cruce con otra tabla (integridad)
    factura_inexistente    cruce con otra tabla (integridad)
    duplicado_exacto       la 2.ª, 3.ª... copia idéntica de una fila
- Los alumnos duplicados "tipo Splink" (mismo DNI, nombre mal escrito) quedan en
  plata: acá solo se normaliza el DNI.

Uso:
    .venv/bin/python spark/plata.py
    SPARK_MASTER=local[1] .venv/bin/python spark/plata.py   # si falta memoria
    SPARK_UI=true SPARK_UI_ESPERA=900 .venv/bin/python spark/plata.py  # interfaz en :4040
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import entorno  # noqa: E402,F401  (PYSPARK_PYTHON y JAVA_HOME del proyecto)

from delta import configure_spark_with_delta_pip
from pyspark import StorageLevel
from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DateType, NumericType

BASE = Path(__file__).resolve().parent.parent
LAKEHOUSE = BASE / "lakehouse"
BRONCE = LAKEHOUSE / "bronce"
PLATA = LAKEHOUSE / "plata"
REGLAS = BASE / "gobierno" / "reglas_plata.json"

TECNICAS = ["_source_file", "_batch_id", "_file_sha256", "_ingested_at"]

RE_FECHA_ISO = r"^\d{4}-\d{2}-\d{2}$"
# Formatos de Vigía, traducidos a expresiones regulares. El email es más
# estricto que el de Vigía (que usa LIKE porque corre en SQL Server): rechaza
# también dos @ seguidos o un @ de más.
FORMATOS = {
    "email": (None, r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"),
    "dni": (r"[\s.\-]", r"^\d{7,8}$"),
    "cuil": (r"[\s.\-]", r"^\d{11}$"),
}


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
        # Fechas en Parquet como instante UTC explícito (no el INT96 viejo, que otros lectores,
        # como la extensión Delta de DuckDB, interpretan como hora local). Ver docs/estandares.md.
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        # Fechas imposibles (31/02) -> null en vez de excepción.
        .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
        .config("spark.sql.ansi.enabled", "false")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


# --------------------------------------------------------------------------- #
# Conversión segura de tipos (sobre el texto limpio, columnas _txt_<col>)
# --------------------------------------------------------------------------- #
def txt(c: str) -> Column:
    return F.col(f"_txt_{c}")


def a_entero(c: str) -> Column:
    return F.expr(f"try_cast(`_txt_{c}` AS INT)")


def a_decimal(c: str) -> Column:
    return F.expr(f"try_cast(`_txt_{c}` AS DECIMAL(12,2))")


def a_fecha(c: str) -> Column:
    """Solo acepta ISO yyyy-MM-dd y una fecha que exista; si no, null."""
    return F.when(txt(c).rlike(RE_FECHA_ISO), F.to_date(txt(c), "yyyy-MM-dd"))


# --------------------------------------------------------------------------- #
# Reglas de negocio: vienen de Vigía datos
# --------------------------------------------------------------------------- #
def cargar_reglas() -> dict:
    if not REGLAS.is_file():
        sys.exit(f"Falta {REGLAS.relative_to(BASE)}: corré antes gobierno/leer_reglas.py")
    return json.loads(REGLAS.read_text(encoding="utf-8"))["vistas"]


def condicion_de_falla(df: DataFrame, col: str, r: dict) -> Column:
    """Traduce una regla de Vigía a "esta fila NO la cumple".

    Igual que en Vigía, los vacíos no cuentan como falla (eso es completitud),
    salvo en las condiciones, que se evalúan tal cual las escribió el área.
    """
    c = F.col(col)
    tipo_col = df.schema[col].dataType
    if r["tipo"] == "rango":
        def valor(v):
            return F.to_date(F.lit(str(v))) if isinstance(tipo_col, DateType) else F.lit(float(v))
        partes = []
        if "min" in r:
            partes.append(c < valor(r["min"]))
        if "max" in r:
            partes.append(c > valor(r["max"]))
        if r.get("sin_futuro") and isinstance(tipo_col, DateType):
            partes.append(c > F.current_date())
        falla = partes[0]
        for p in partes[1:]:
            falla = falla | p
        return c.isNotNull() & falla
    if r["tipo"] == "formato":
        quitar, patron = FORMATOS[r["formato"]]
        valor = F.regexp_replace(c, quitar, "") if quitar else c
        return c.isNotNull() & ~valor.rlike(patron)
    if r["tipo"] == "conjunto":
        valores = [v.strip() for v in re.split(r"[,;\n]", r["valores"]) if v.strip()]
        return c.isNotNull() & ~F.trim(c.cast("string")).isin(valores)
    if r["tipo"] == "condicion":
        return F.expr(f"NOT ({r['condicion']})")
    raise ValueError(f"Tipo de regla desconocido: {r['tipo']}")


def reglas_de_vigia(df: DataFrame, vista: str, reglas: dict) -> list[tuple[str, Column]]:
    definidas = reglas.get(vista, {}).get("columnas", {})
    salida = []
    for col, lista in definidas.items():
        if col not in df.columns:
            sys.exit(f"Vigía tiene una regla sobre {vista}.{col}, que plata no tiene. "
                     "Revisá la regla en Vigía o el nombre de la columna.")
        for r in lista:
            salida.append((f"vigia:{col}:{r['tipo']}", condicion_de_falla(df, col, r)))
    return salida


# --------------------------------------------------------------------------- #
# Pasos comunes
# --------------------------------------------------------------------------- #
def leer_bronce(spark: SparkSession, tabla: str) -> DataFrame:
    """Lee la tabla bronce quedándose con el último batch de cada archivo."""
    df = spark.read.format("delta").load(str(BRONCE / tabla))
    ultimos = df.groupBy("_source_file").agg(F.max("_ingested_at").alias("_ingested_at"))
    return df.join(F.broadcast(ultimos), ["_source_file", "_ingested_at"])


def limpiar_texto(df: DataFrame, cols: list[str]) -> DataFrame:
    """trim y '' -> null (en _txt_<col>); guarda la fila original en _original."""
    return df.select(
        *[F.when(F.trim(c) == "", None).otherwise(F.trim(c)).alias(f"_txt_{c}") for c in cols],
        F.struct(*cols).alias("_original"),
        *TECNICAS,
    )


def marcar_duplicados(df: DataFrame) -> DataFrame:
    """_dup = True en la 2.ª, 3.ª... copia de una fila idéntica (la 1.ª queda)."""
    w = (Window.partitionBy(F.sha2(F.to_json("_original"), 256))
         .orderBy("_ingested_at", "_batch_id"))
    return df.withColumn("_dup", F.row_number().over(w) > 1)


def marcar_clave_repetida(df: DataFrame, clave: str) -> DataFrame:
    """_repetida = True si la clave ya había llegado en otro archivo o carga anterior.

    Con la ingesta incremental un mismo pago no debería llegar dos veces (la extracción
    descarta lo que la ventana de solape vuelve a traer). Si igual pasa, la segunda
    llegada va a cuarentena: plata nunca tiene dos filas con la misma clave. Las copias
    idénticas ya las marca marcar_duplicados (duplicado_exacto).
    """
    w = (Window.partitionBy(f"_txt_{clave}")
         .orderBy("_ingested_at", "_batch_id", "_source_file"))
    return df.withColumn("_repetida", F.col(f"_txt_{clave}").isNotNull()
                         & (F.row_number().over(w) > 1) & ~F.col("_dup"))


def con_columnas_plata(df: DataFrame, columnas: dict[str, Column]) -> DataFrame:
    """Agrega las columnas de plata, con su nombre y tipo finales."""
    return df.select("*", *[expr.alias(nombre) for nombre, expr in columnas.items()])


def no_convertible(df: DataFrame, columnas: dict[str, str]) -> list[tuple[str, Column]]:
    """Regla mecánica: había texto pero no se pudo convertir (o no hay valor)."""
    return [(f"{c}_no_convertible", F.col(c).isNull()) for c in columnas
            if isinstance(df.schema[c].dataType, (DateType, NumericType))]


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


def separar_y_escribir(df: DataFrame, tabla: str, cols_plata: list[str],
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


def vacia(c: str) -> tuple[str, Column]:
    """Regla mecánica: una clave sin la cual la fila no se puede procesar."""
    return (f"{c}_vacio", F.col(c).isNull())


# --------------------------------------------------------------------------- #
# Tablas
# --------------------------------------------------------------------------- #
def procesar_carreras(spark: SparkSession, reglas: dict, procesado: datetime) -> DataFrame:
    cols = ["id", "nombre", "facultad", "duracion_anios", "cuota_mensual"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_carreras"), cols))
    plata = {"carrera_id": a_entero("id"), "nombre": txt("nombre"), "facultad": txt("facultad"),
             "duracion_anios": a_entero("duracion_anios"), "cuota_mensual": a_decimal("cuota_mensual")}
    df = con_columnas_plata(df, plata)
    df = aplicar_reglas(df, [
        *no_convertible(df, plata), vacia("nombre"),
        ("duplicado_exacto", F.col("_dup")),
        *reglas_de_vigia(df, "plata_carreras", reglas),
    ])
    return separar_y_escribir(df, "carreras", list(plata), procesado)


def procesar_alumnos(spark: SparkSession, reglas: dict, carreras: DataFrame,
                     procesado: datetime) -> None:
    cols = ["legajo", "dni", "nombre", "apellido", "email", "fecha_nacimiento",
            "carrera", "sede", "fecha_ingreso"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_alumnos"), cols))
    catalogo = carreras.select(F.col("nombre").alias("_txt_carrera"), "carrera_id")
    df = df.join(F.broadcast(catalogo), "_txt_carrera", "left")
    plata = {"legajo": txt("legajo"),
             "dni": F.regexp_replace(txt("dni"), r"[^0-9]", ""),   # 20.123.456 -> 20123456
             "nombre": txt("nombre"), "apellido": txt("apellido"), "email": F.lower(txt("email")),
             "fecha_nacimiento": a_fecha("fecha_nacimiento"),
             "carrera_nombre": txt("carrera"), "sede": txt("sede"),
             "fecha_ingreso": a_fecha("fecha_ingreso")}
    df = con_columnas_plata(df, plata)
    df = aplicar_reglas(df, [
        *no_convertible(df, plata), vacia("legajo"),
        ("carrera_inexistente", F.col("carrera_id").isNull()),
        ("duplicado_exacto", F.col("_dup")),
        *reglas_de_vigia(df, "plata_alumnos", reglas),
    ])
    separar_y_escribir(df, "alumnos", ["legajo", "dni", "nombre", "apellido", "email",
                                       "fecha_nacimiento", "carrera_id", "carrera_nombre",
                                       "sede", "fecha_ingreso"], procesado)


def procesar_facturas(spark: SparkSession, reglas: dict, procesado: datetime) -> DataFrame:
    """Devuelve el catálogo de TODOS los nro_factura vistos (válidos o no)."""
    cols = ["nro_factura", "legajo", "periodo", "fecha_emision", "vencimiento", "monto"]
    df = marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_facturas"), cols))
    plata = {"nro_factura": txt("nro_factura"), "legajo": txt("legajo"), "periodo": txt("periodo"),
             "fecha_emision": a_fecha("fecha_emision"), "vencimiento": a_fecha("vencimiento"),
             "monto": a_decimal("monto")}
    df = con_columnas_plata(df, plata)
    df = aplicar_reglas(df, [
        *no_convertible(df, plata), vacia("nro_factura"),
        ("duplicado_exacto", F.col("_dup")),
        *reglas_de_vigia(df, "plata_facturas", reglas),
    ])
    # Un pago es "huérfano" si su factura no existe en absoluto. Si la factura
    # existe pero quedó en cuarentena (ej. monto negativo), el pago no es
    # huérfano: ese cruce se mide en dbt (etapa 6).
    todas = df.where(F.col("nro_factura").isNotNull()).select("nro_factura").distinct()
    separar_y_escribir(df, "facturas", list(plata), procesado)
    return todas


def procesar_pagos(spark: SparkSession, reglas: dict, facturas: DataFrame,
                   procesado: datetime) -> None:
    cols = ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"]
    df = marcar_clave_repetida(
        marcar_duplicados(limpiar_texto(leer_bronce(spark, "bronce_pagos"), cols)), "nro_pago")
    existentes = facturas.select(F.col("nro_factura").alias("_txt_nro_factura"),
                                 F.lit(True).alias("_factura_existe"))
    df = df.join(F.broadcast(existentes), "_txt_nro_factura", "left")
    plata = {"nro_pago": txt("nro_pago"), "nro_factura": txt("nro_factura"),
             "fecha": a_fecha("fecha"), "monto": a_decimal("monto"),
             "medio_pago": txt("medio_pago")}
    df = con_columnas_plata(df, plata)
    df = aplicar_reglas(df, [
        *no_convertible(df, plata), vacia("nro_pago"), vacia("nro_factura"),
        ("factura_inexistente", F.col("nro_factura").isNotNull() & F.col("_factura_existe").isNull()),
        ("duplicado_exacto", F.col("_dup")),
        ("clave_repetida", F.col("_repetida")),
        *reglas_de_vigia(df, "plata_pagos", reglas),
    ])
    separar_y_escribir(df, "pagos", list(plata), procesado)


def main() -> None:
    reglas = cargar_reglas()
    spark = build_spark()
    try:
        procesado = datetime.now()
        print(f"--- capa plata (procesado {procesado:%Y-%m-%d %H:%M:%S}) ---")
        n = sum(len(x) for v in reglas.values() for x in v["columnas"].values())
        print(f"Reglas de negocio desde Vigía datos: {n} ({REGLAS.relative_to(BASE)})")
        carreras = procesar_carreras(spark, reglas, procesado)
        procesar_alumnos(spark, reglas, carreras, procesado)
        facturas = procesar_facturas(spark, reglas, procesado)
        procesar_pagos(spark, reglas, facturas, procesado)
        print("Listo. Verificá contra los errores sembrados: spark/validar_plata.py")
        sys.path.insert(0, str(BASE / "gobierno"))
        from generar_dbt import huella
        entorno.anotar_paso("plata", reglas_vigia=n, huella_reglas=huella(REGLAS))
    finally:
        espera = int(os.environ.get("SPARK_UI_ESPERA", "0"))
        if espera:
            print(f"Interfaz en http://localhost:4040 durante {espera} s...", flush=True)
            time.sleep(espera)
        spark.stop()


if __name__ == "__main__":
    main()
