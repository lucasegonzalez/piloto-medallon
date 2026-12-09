# Pipeline medallón (Spark, Delta Lake, dbt, Airflow) con datos ficticios

Proyecto de portafolio: pipeline de datos medallón (bronce → plata → oro) sobre
datos ficticios de la Universidad Nacional de Río Esperanza (UNRE).

## Requisitos

- Java 17 (Temurin) — `JAVA_HOME` apuntando al JDK del proyecto (`.jdk/...`).
- Python 3.12 en `.venv` con `pyspark 3.5.10` y `delta-spark 3.3.3`.
- Generar los datos primero: `python generar_datos.py` (crea los CSV en `origen/`).

## Capa bronce

`spark/bronce.py` carga los CSV de `origen/` en tablas Delta append-only bajo
`lakehouse/bronce/`.

- **Tablas**: `bronce_carreras`, `bronce_alumnos`, `bronce_facturas`, `bronce_pagos`.
  `pagos.csv` y `pagos_2025_12.csv` comparten `bronce_pagos` (cada uno su batch).
- **Columnas técnicas**: `_ingested_at`, `_source_file`, `_file_sha256`, `_batch_id`.
- **Columnas de origen**: todas como `string` (sin inferencia de tipos).
- **Idempotencia**: manifiesto Delta en `lakehouse/bronce/_manifiesto` con el
  `sha256` de cada archivo; si un archivo ya se cargó, se saltea (no duplica).
- **Append-only**: nunca pisa ni borra; el dato tardío entra como nueva versión.

### Ejecutar

```bash
export JAVA_HOME="$PWD/.jdk/jdk-17.0.21.1+2/Contents/Home"
.venv/bin/python spark/bronce.py
# si falta memoria (8 GB): SPARK_MASTER=local[1] .venv/bin/python spark/bronce.py
```

El script fija `PYSPARK_PYTHON`/`PYSPARK_DRIVER_PYTHON` al intérprete del venv
(evita el choque con el `python3` 3.9 del sistema en macOS).

### Interfaz web de Spark (opcional)

La UI está apagada por defecto. Para verla mientras corre la carga:

```bash
SPARK_UI=true SPARK_UI_ESPERA=600 .venv/bin/python spark/bronce.py
```

Abrí <http://localhost:4040> mientras el proceso sigue vivo. Guía completa
(pestañas, métricas y videos): [`docs/spark-ui.md`](docs/spark-ui.md).

### Verificar (time travel)

```bash
# histórico de la tabla
spark.sql("DESCRIBE HISTORY delta.`lakehouse/bronce/bronce_pagos`")
# leer una versión anterior
spark.read.format("delta").option("versionAsOf", 0) \
     .load("lakehouse/bronce/bronce_pagos").count()
```

Con `pagos.csv` (19.788) y luego `pagos_2025_12.csv` (1.774) cargados en dos
batches: `bronce_pagos` tiene la versión 0 con 19.788 filas y la versión 1 con
21.562.
