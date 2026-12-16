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
| Ingesta | Contrato con el origen: columnas acordadas | `gobierno/contrato_origen.yml`; bronce no carga un archivo nuevo que no cumple; los ya cargados se revisan igual en cada corrida (aviso) | Paso Bronce: control `contrato_<archivo>`, siempre uno por archivo | Práctica de este piloto |
| Ingesta | Volumen esperable | Aviso si una foto completa **nueva** llega con menos de la mitad o más del doble de filas que su carga anterior (sin carga nueva no hay nada que medir) | Paso Bronce: control `volumen_<archivo>` | Práctica de este piloto |
| Monitoreo | Distribución de cada columna (pilar de observabilidad) | Paso "Perfil de los datos": aviso si suben los nulos más de 10 puntos, caen los distintos a la mitad o el promedio se mueve más de 30 % (límites en `gobierno/monitoreo.yml`) | `lakehouse/_estado/perfil.json`; Circuito | [Databricks, observabilidad de datos](https://www.databricks.com/glossary/data-observability) |
| Publicación | Solo se publica lo certificado | Si la métrica no queda certificada, `publicar_oro.py` no pisa lo publicado; `_estado_publicacion.csv` dice de cuándo es el dato y por qué | Control `publicado_certificado`; `estado.py`, línea "Tablero" | Decisión 0011 |
| Comunicación | Avisar solo lo que pide una acción, a quien puede actuar | `gobierno/avisos.py`: borradores por área dueña, sin valores ni datos personales, sin repetir si la cuenta no cambió | `pruebas/test_tablero_y_avisos.py`; `lakehouse/_estado/avisos_enviados.json` | Decisión 0011; [Google SRE, alertas por síntoma](https://sre.google/sre-book/monitoring-distributed-systems/) |
| Oro | Saltos de la métrica | Aviso si la métrica certificada cambia más que `salto_maximo_metrica` (30 %, en `dbt_project.yml`) entre corridas | `tests/oro_salto_de_la_metrica.sql` | Práctica de este piloto |
| Seguridad | Clasificar cada columna (público, interno, personal, sensible) | En Vigía; el pipeline la lee con `leer_clasificacion.py`. Sin clasificar → por el nombre, por defecto cerrado | Control `columnas_sin_clasificar` | Ley 25.326; [OpenMetadata, clasificación de PII](https://docs.open-metadata.org/v2.1.x/how-to-guides/data-governance/classification/auto-classification.md) |
| Seguridad | Cada rol ve solo lo que le corresponde | `gobierno/politica_acceso.yml` + una copia de oro por rol (`acceso_<rol>`) | `tests/acceso_tablero_sin_datos_personales.sql` | [Microsoft, Dynamic Data Masking](https://learn.microsoft.com/en-us/sql/relational-databases/security/dynamic-data-masking) |
| Seguridad | Nada personal en lo que se comparte | `publicar_oro.py` publica solo el rol `tablero` | Paso "Revisión de seguridad" | idem |
| Código | Pruebas unitarias de las piezas críticas | `pruebas/` (pytest) | `python -m pytest pruebas` | [pytest](https://docs.pytest.org/) |
| Código | Ningún error se esconde | Sin `except:` solo, sin `except Exception` sin justificar, sin `pass` en un `except` | `pruebas/test_sin_errores_silenciosos.py` | Práctica de este piloto |
| Código | Corre igual en otra máquina | Versiones fijas en `requirements.txt`; `docs/manual-desde-cero.md` | Armar el entorno de cero con el manual | Práctica de este piloto (Docker e integración continua: decisión 0010) |
| Costo | Estimar antes de desplegar | `gobierno/estimar_costo.py` con precios de `costos.yml` (con fecha y fuente) | Revisar los precios antes de pasar un número | [AWS, precios de EC2](https://aws.amazon.com/ec2/pricing/on-demand/) |
| Seguridad | Sin credenciales en el repositorio; sin datos personales reales | `.gitignore` (también `.env`, `*.pem`, `*.key`), datos inventados, agente `guardian` | Paso "Revisión de seguridad"; `guardian` sin hallazgos | Práctica de este piloto |
| Seguridad | Secretos fuera del código | Clave de seudónimos en `~/.config/piloto-medallon/` (permisos 600) o `CLAVE_SEUDONIMO` | Control `clave_de_seudonimos_protegida` | Práctica de este piloto |
| Documentación | Un estándar para toda la documentación | Diátaxis + registro de decisiones (MADR) + `CHANGELOG.md` (Keep a Changelog); ver `docs/README.md` | `gobierno/revisar_docs.py` | [Diátaxis](https://diataxis.fr/), [MADR](https://adr.github.io/madr/), [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) |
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

## Seguridad: quién ve qué

Tres piezas, cada una con su dueño:

1. **Clasificación** (la decide el área, en Vigía): cada columna es pública, interna,
   dato personal o dato sensible (Ley 25.326). `gobierno/leer_clasificacion.py` la lee en
   solo lectura y la lleva a oro con el linaje por columna (`meta.origen` en
   `models/oro/_oro.yml`). Lo que no está clasificado se decide por el nombre y queda
   como aviso: por defecto, cerrado.
2. **Política** (la decide el equipo de datos, con una rama): `gobierno/politica_acceso.yml`
   dice qué hace cada rol con cada clase: `ver`, `seudonimo` u `ocultar`.
3. **Aplicación** (dbt): `macros/acceso.sql` arma `acceso_<rol>.<tabla>` para cada tabla
   de oro. Se le da acceso a cada rol a su esquema, nunca a `oro`.

| Rol | Público e interno | Dato personal | Dato sensible |
|---|---|---|---|
| tesoreria (dueña) | ve | ve | oculto |
| analistas | ve | seudónimo: código para identificadores, inicial para nombres, año para fechas | oculto |
| tablero (lo publicado) | ve | oculto | oculto |

El seudónimo es `sha256(clave + valor)`: el mismo legajo da siempre el mismo código, así
que se puede cruzar, pero sin la clave no se puede volver atrás ni armar la tabla de
equivalencias. La clave nunca va al repositorio (`gobierno/secreto.py`). Las tablas por
rol se guardan como tablas y no como vistas, para que la base no guarde el SQL con la
clave; el SQL compilado sí queda en `target/` (local y fuera del repositorio).

En una base de datos real esto lo resuelve el motor: Dynamic Data Masking en SQL Server,
masking policies en Snowflake, column masks en Databricks. Microsoft advierte que el
enmascarado dinámico no cifra, no filtra filas y no reemplaza los permisos, y que no
alcanza solo para proteger datos sensibles de quien puede consultar el almacén. Por eso
acá van las dos cosas: copias por rol y la regla de que lo que se comparte no lleva
nada personal ("Revisión de seguridad").

Lo que falta, en orden: filtrar filas por rol (por ejemplo, que cada sede vea lo suyo),
la clave en un gestor de secretos cuando esto vaya a la nube, mirar muestras de datos
(no solo nombres) para sugerir la clasificación, y el evaluador oficial de dbt
([dbt_project_evaluator](https://github.com/dbt-labs/dbt-project-evaluator)) como paso.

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
