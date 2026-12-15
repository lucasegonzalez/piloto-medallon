# Estándares de la plataforma

Qué reglas sigue el piloto en cada etapa, cómo se cumplen acá, cómo se comprueba y de
dónde sale cada una. Sirve para tres cosas: revisar un cambio antes de unir una rama
(el agente `guardian` lo usa), arrancar un proyecto nuevo con la skill `nuevo-proyecto`
sin olvidarse nada, y poder defender cada decisión con una fuente.

## Dos clases de reglas

| | Reglas de plataforma | Reglas de negocio |
|---|---|---|
| Qué son | Cómo se construye: ingesta, capas, pruebas, logs, seguridad | Qué tiene que cumplir el dato: formatos, rangos, umbrales, métricas |
| Ejemplo | "Ningún pago entra dos veces a plata" | "El email del alumno tiene formato válido en el 98 % de las filas" |
| Dónde viven | En este archivo y en el código del repositorio | En Vigía, por área, con una persona responsable |
| Quién las cambia | El equipo de datos, con una rama y la revisión de `verificador` y `guardian` | El área dueña, en Vigía; el pipeline las toma con `leer_reglas.py` y `leer_glosario.py` |
| Si cambian | Pueden cambiar números: se explica en la rama y se actualizan los esperados del verificador | No se toca código: cambia lo que mide la próxima corrida |

Si otra área necesita una práctica distinta (por ejemplo, otra frescura para sus
fuentes), no se copia el pipeline: se configura en su fuente (`models/fuentes.yml`) o en
sus reglas de Vigía. Un estándar de plataforma cambia para todos, o no cambia.

## Por etapa

| Etapa | Regla | Cómo se cumple acá | Cómo se comprueba | Fuente |
|---|---|---|---|---|
| Ingesta | Cargar de forma idempotente: reintentar no duplica | Bronce no recarga un archivo con el mismo sha256 (manifiesto) | Correr dos veces seguidas: la segunda dice SALTEADO | [Databricks, ingesta](https://docs.databricks.com/aws/en/lakehouse-architecture/deployment-guide/delta-lake) |
| Ingesta | Tablas de hechos que solo crecen: incremental con marca de agua | Pagos nuevos con `_alta` posterior a la marca, ventana de solape de 48 h | `validar_plata.py`, control 5; `simular_dia.py --atrasados 3` | [Microsoft, high watermark](https://techcommunity.microsoft.com/blog/fasttrackforazureblog/robust-data-ingestion-with-high-watermarking/3707480) |
| Ingesta | Tablas chicas o que cambian: foto completa | Carreras, alumnos y facturas se exportan enteras | Si no cambiaron, el CSV queda idéntico y bronce lo saltea | idem |
| Bronce | Guardar lo que llegó tal cual, con columnas técnicas | `_ingested_at`, `_source_file`, `_file_sha256`, `_batch_id`; Delta con historial | `DESCRIBE HISTORY` / time travel | [Databricks, medallón](https://docs.databricks.com/aws/en/lakehouse/medallion) |
| Bronce y plata | Fechas como instante UTC explícito | Spark escribe Parquet con `TIMESTAMP_MICROS` (UTC), no con el INT96 viejo | Frescura con edad positiva y real; `parquet_schema` dice `isAdjustedToUTC=1` | [Spark, opciones de Parquet](https://spark.apache.org/docs/latest/sql-data-sources-parquet.html) |
| Plata | No escribir a plata directo desde la ingesta: siempre desde bronce | `plata.py` lee bronce con `leer_bronce` | Revisión de código | [Databricks, medallón](https://docs.databricks.com/aws/en/lakehouse/medallion) |
| Plata | Conservación: nada se pierde | bronce = plata + cuarentena, por tabla | `validar_plata.py`, control 1 (compuerta 1) | Práctica de este piloto |
| Plata | Una clave, una fila | Copias exactas → `duplicado_exacto`; clave repetida entre cargas → `clave_repetida` | `validar_plata.py`, controles 3 y 5 | Práctica de este piloto |
| dbt | Toda tabla de plata y oro con pruebas (únicas, no nulas, relaciones) | `models/fuentes.yml`, `tests/` | `dbt test` (compuerta 2) | [dbt, data tests](https://docs.getdbt.com/docs/build/data-tests) |
| dbt | Frescura del origen | `freshness` en bronce_pagos (aviso a 7 días, error a 30) y bronce_facturas (aviso a 30) | Paso "dbt: frescura del origen"; Circuito | [dbt, freshness](https://docs.getdbt.com/reference/resource-properties/freshness) |
| Oro | Solo se certifica si pasan las compuertas | La métrica dice CERTIFICADA o no | `estado.py`, línea 7 | Práctica de este piloto |
| Orquestación | Tareas atómicas e idempotentes | Un paso de `pipeline.py` = una tarea del DAG | Reintentar una tarea no cambia el resultado | [Astronomer](https://www.astronomer.io/docs/learn/dag-best-practices), [Airflow](https://airflow.apache.org/docs/apache-airflow/stable/best-practices.html) |
| Orquestación | Reintentos | **Sin reintentos automáticos**, a propósito (ver abajo) | `retries=0` en el DAG | idem |
| Logging | Log estructurado con el id de la corrida | `lakehouse/_estado/logs/<corrida>.jsonl`: una línea JSON por evento | Ver "Logging" | [AWS, run_id como correlación](https://aws.amazon.com/blogs/big-data/improve-observability-across-amazon-mwaa-tasks), [Databricks, logging](https://www.databricks.com/blog/practitioners-ultimate-guide-scalable-logging) |
| Seguridad | Sin credenciales en el repositorio; sin datos personales reales | `.gitignore`, datos inventados, agente `guardian` | `guardian` sin hallazgos | Práctica de este piloto |
| Gobierno | Vigía nunca ve filas | Solo nombres, conteos, fechas y estados | `circuito.mjs` (lista blanca `limpiar`) | Práctica de este piloto |

## Ingesta incremental

Las palabras que vas a escuchar:

- **Marca de agua** (*high watermark*): hasta dónde se trajo la última vez. Acá es la hora
  de registro (`_alta`) del pago más nuevo extraído. Se guarda en
  `lakehouse/_estado/marca_de_agua.json` y avanza **recién después** de escribir el
  archivo: si la extracción se corta, la próxima vuelve a empezar desde la marca vieja.
- **Ventana de solape** (*lookback*): cada vez se pide un poco antes de la marca
  (`SOLAPE_HORAS`, 48 por defecto), porque en un sistema real un pago puede confirmarse
  con una hora anterior a la que ya se leyó. Sin solape, ese pago se pierde para siempre.
- **Deduplicación**: lo que la ventana vuelve a traer y ya había entrado se descarta
  comparando con las claves que ya están en `origen/pagos_inc_*.csv` (la zona de
  aterrizaje). Por eso aunque se borre la marca, no se duplica nada.
- **Red de seguridad**: si igual entrara un pago dos veces, plata lo manda a cuarentena
  (`duplicado_exacto` o `clave_repetida`) y `validar_plata.py` falla. Plata nunca queda
  con dos filas para el mismo `nro_pago`.

No confundir con la marca de agua de Spark Structured Streaming (`withWatermark`): es la
misma idea (cuánto esperar los datos que llegan tarde) pero para streaming, no para
cargas por lotes. [Databricks, watermarks](https://docs.databricks.com/aws/en/ldp/stateful-processing).

Cómo probarlo:

```bash
.venv/bin/python origen_sql/simular_dia.py --pagos 25          # entran 25 pagos nuevos
.venv/bin/python pipeline.py                                    # "nuevos 25 -> pagos_inc_...csv"
.venv/bin/python origen_sql/simular_dia.py --pagos 10 --atrasados 3
.venv/bin/python pipeline.py                                    # los 3 atrasados entran por el solape
.venv/bin/python pipeline.py                                    # "nuevos 0": nada se duplica
```

Lo que este método **no** ve: pagos modificados o borrados en el origen después de
extraídos (por ejemplo, si el DBA corrige un pago que ya entró por incremental). Para eso
hace falta captura de cambios (CDC) del motor de base de datos o una columna "modificado
el" que se actualice en cada cambio. Es el próximo paso si una fuente real lo necesita.

## Logging

Cada corrida (con `pipeline.py` o con Airflow) deja `lakehouse/_estado/logs/<corrida>.jsonl`:
una línea JSON por evento (`corrida_empieza`, `paso_empieza`, `paso_termina`,
`paso_salteado`, `corrida_termina`) con la hora, el nivel (`info`, `aviso`, `error`), el
id de la corrida, el paso, la duración y los conteos de la constancia. Nunca valores de
filas. Se guardan las últimas 30 corridas (`LOGS_A_GUARDAR`).

Por qué JSON y no texto: se puede filtrar y contar. Por ejemplo, cuánto tarda cada paso
en las últimas corridas:

```bash
.venv/bin/python -c "import duckdb; print(duckdb.sql(\"select paso, round(avg(segundos),1) seg, count(*) n from read_json_auto('lakehouse/_estado/logs/*.jsonl') where evento='paso_termina' group by paso order by seg desc\"))"
```

La salida completa de cada herramienta (Spark, dbt) sigue en la consola o en el log de
la tarea de Airflow; el JSON es el índice para saber dónde mirar.

## Decisiones que se apartan de una recomendación

- **Sin reintentos en Airflow.** Astronomer recomienda reintentos (2 o 3) para fallas
  pasajeras de red. Acá todo corre local y una falla es casi siempre un error real: un
  reintento solo lo esconde y tarda más. En la nube (AWS), los pasos que leen de la red
  van a tener `retries=2`; los de cálculo, no.
- **Frescura sobre `_ingested_at`.** Mide hace cuánto entró algo nuevo a bronce, no la
  fecha de negocio (las fechas inventadas son de 2025 y siempre darían "vieja").

## Lección: zona horaria

Spark 3.5 escribe por defecto las fechas en Parquet como INT96, un formato viejo que no
dice si la hora es UTC. DuckDB, al leer esos archivos a través de Delta, los tomaba como
hora local: en una Mac en −03:00 la frescura daba "hace −170 min". Con
`spark.sql.parquet.outputTimestampType=TIMESTAMP_MICROS` cada fecha queda marcada como
UTC y cualquier lector la interpreta igual. Regla general: guardar siempre instantes en
UTC y convertir a hora local solo al mostrar. Los datos escritos antes del cambio siguen
en INT96: hay que reconstruir `lakehouse/` (son datos inventados).

## Cómo se cambia un estándar

1. Rama nueva con el cambio en este archivo y en el código.
2. `verificador`: todo coincide (o los nuevos esperados explicados en la rama).
3. `guardian`: sin hallazgos.
4. Lucas aprueba y se une a `main`.
