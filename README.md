# Pipeline medallón (Spark, Delta Lake, dbt, Airflow) con datos ficticios

Proyecto de portafolio: pipeline de datos medallón (bronce → plata → oro) sobre
datos ficticios de la Universidad Nacional de Río Esperanza (UNRE).

**¿Dónde estoy y qué hago ahora?** [`docs/guia-de-uso.md`](docs/guia-de-uso.md).
En corto: `.venv/bin/python estado.py` muestra en qué quedó cada paso y cuál es el
próximo; `.venv/bin/python pipeline.py` corre el circuito completo en orden;
`.venv/bin/python recorrido.py` lo muestra en pantalla (documentación de dbt, tablas,
versiones de Delta, Vigía).

**Notas de aprendizaje:** [`docs/aprendizaje/`](docs/aprendizaje/) — qué hace cada
etapa, por qué, y qué conceptos de ingeniería de datos aparecen.

## Requisitos

- Java 17 (Temurin) en `.jdk/`. Los scripts de Spark lo encuentran solos
  (`spark/entorno.py`); si `JAVA_HOME` ya está definido, usan ese.
- Python 3.12 en `.venv` con `pyspark 3.5.10` y `delta-spark 3.3.3`.
- DuckDB `1.4.3` en `.venv` (con `openpyxl`) para los exportadores a Vigía, y
  `dbt-duckdb` para la etapa de calidad.
  Se fija en 1.4.3 porque en la rama 2.x no se publica la extensión `delta` para
  macOS Intel (`osx_amd64`): `INSTALL delta` devuelve HTTP 404.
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
.venv/bin/python spark/bronce.py
# si falta memoria (8 GB): SPARK_MASTER=local[1] .venv/bin/python spark/bronce.py
```

`spark/entorno.py` fija `PYSPARK_PYTHON`/`PYSPARK_DRIVER_PYTHON` al intérprete del
venv (evita el choque con el `python3` 3.9 del sistema en macOS) y `JAVA_HOME` al
JDK de `.jdk/` si no está definido.

### Interfaz web de Spark (opcional)

La UI está apagada por defecto. Para verla mientras corre la carga:

```bash
SPARK_UI=true SPARK_UI_ESPERA=600 .venv/bin/python spark/bronce.py
```

Abrí <http://localhost:4040> mientras el proceso sigue vivo. Guía completa
(pestañas, métricas y videos): [`docs/aprendizaje/herramienta-spark-ui.md`](docs/aprendizaje/herramienta-spark-ui.md).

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

## Capa plata

`spark/plata.py` rearma la capa plata completa desde bronce en cada corrida
(`overwrite`; Delta conserva las versiones anteriores).

- Toma de bronce solo el **último batch** de cada archivo de origen.
- Conversión de tipos segura (`try_cast`): un valor que no se puede convertir
  queda en `null` y la regla correspondiente marca la fila; nunca aborta la
  corrida.
- Cada fila termina en **uno** de dos destinos:
  - `lakehouse/plata/plata_<tabla>` — filas válidas, con tipos correctos.
  - `lakehouse/plata/cuarentena_<tabla>` — filas inválidas tal cual vinieron,
    con `dq_errors` (reglas que fallaron) e `is_valid = false`.
- Las dos conservan el origen de cada fila: `_source_file`, `_batch_id`,
  `_file_sha256`, `_ingested_at`.
- Los alumnos duplicados "tipo Splink" (mismo DNI, nombre mal escrito) quedan en
  plata: acá solo se normaliza el DNI; se resuelven en la etapa 8.
- Las **reglas de negocio** (columna, condición y umbral) no viven en el código:
  se definen en Vigía datos y se copian a `gobierno/reglas_plata.json` con
  `gobierno/leer_reglas.py`. `spark/plata.py` lee ese archivo en cada corrida.

### Reglas de negocio (desde Vigía datos)

```bash
.venv/bin/python gobierno/leer_reglas.py
```

Lee `metadatos.json` de la carpeta de Vigía **en solo lectura** y escribe
`gobierno/reglas_plata.json` (10 reglas: 5 de `plata_alumnos`, 3 de
`plata_facturas`, 2 de `plata_pagos`). Ese JSON se versiona: deja registro de qué
reglas estaban vigentes y de dónde salieron. Para cambiar una regla se cambia en
Vigía y se vuelve a correr el comando. Al terminar genera también
`macros/generado_reglas_vigia.sql`, las mismas reglas para dbt (no se edita a mano).

### Ejecutar

```bash
.venv/bin/python spark/plata.py
# si falta memoria (8 GB): SPARK_MASTER=local[1] .venv/bin/python spark/plata.py
# con interfaz web: SPARK_UI=true SPARK_UI_ESPERA=900 .venv/bin/python spark/plata.py
```

### Verificar

```bash
.venv/bin/python spark/validar_plata.py ; echo "exit=$?"
```

Comprueba conservación de filas (bronce = plata + cuarentena), que cada error
sembrado caiga en cuarentena, que no haya códigos inesperados y que los
duplicados tipo Splink sigan en plata. Esperado: todos `[OK]`,
`RESULTADO: todo coincide`, `exit=0`.

```
carreras  leídas     15 | plata     15 | cuarentena     0
alumnos   leídas   2020 | plata   1860 | cuarentena   160
facturas  leídas  24240 | plata  23640 | cuarentena   600
pagos     leídas  21562 | plata  21139 | cuarentena   423
```

Al volver a correr `plata.py`, `DESCRIBE HISTORY` sobre `plata_alumnos` muestra
la versión 0 y la versión 1 (ambas `WRITE`).

## Calidad con dbt (vuelta a Vigía datos)

dbt lee las tablas Delta en su lugar (`delta_scan`, ver `models/fuentes.yml`) y
mide las reglas de Vigía:

- `models/entrada/`: la última carga de bronce con los tipos de plata, sin separar
  (plata + cuarentena). Sobre esto se mide cuánto de lo que **llega** cumple.
- `models/calidad/`: los conteos de la Consulta 5 de Vigía (columnas, cruces,
  tablas y reglas) en `calidad.consulta5_vigia`.
- Pruebas: `tests/vigia_contrato_plata.sql` (plata cumple todas las reglas),
  `tests/vigia_umbral_entrada.sql` (lo que llega supera el umbral del área),
  `tests/vigia_reconciliacion.sql` (dbt y Spark cuentan lo mismo) y las mecánicas
  de `models/fuentes.yml`.

### Ejecutar

Desde la carpeta del proyecto (dbt arma la ruta absoluta del lakehouse desde ahí):

```bash
.venv/bin/dbt run
.venv/bin/dbt test          # esperado: PASS=18 WARN=3 ERROR=0
.venv/bin/python gobierno/exportar_calidad.py
```

`exportar_calidad.py` escribe `gobierno/exportes/consulta5_calidad.xlsx` (42 filas)
y muestra cada regla contra su umbral. En Vigía: "Cargar archivo" y elegir ese
Excel. Explicación completa:
[`docs/aprendizaje/etapa-06-calidad-con-dbt.md`](docs/aprendizaje/etapa-06-calidad-con-dbt.md).

## Capa oro (métrica certificada)

`models/oro/` calcula "Deuda vencida por alumno" tal como la definió Tesorería en el
glosario de Vigía. La definición se trae con `gobierno/leer_glosario.py` (a
`gobierno/metricas_oro.json`, versionado) y dbt la prueba con `tests/oro_*.sql`. Es
**certificada** si está acordada en el glosario y pasan las pruebas.

- `oro.oro_deuda_vencida_por_alumno`, `oro.oro_deuda_excluida` y
  `oro.oro_metrica_deuda_vencida`, en `piloto_medallon.duckdb`.
- Fecha de corte: variable `fecha_corte` de dbt (por defecto 2025-12-31).

Explicación completa:
[`docs/aprendizaje/etapa-07-oro-metrica-certificada.md`](docs/aprendizaje/etapa-07-oro-metrica-certificada.md).

## Orquestación con Airflow (a mano)

El DAG `dags/piloto_medallon.py` corre los mismos pasos que `pipeline.py` (lee su
lista `PASOS`), una tarea por paso. No tiene horario: se dispara a mano.

```bash
.venv/bin/python airflow_local.py correr     # todo, en la terminal, sin pantalla (~850 MB)
.venv/bin/python airflow_local.py levantar   # pantalla en http://localhost:8080 (~770 MB quieta)
.venv/bin/python airflow_local.py clave      # usuario y clave de la pantalla
```

Usa Airflow 2.10.5 en `.venv-airflow` (separado del `.venv` del pipeline) y guarda
su base y sus registros en `.airflow/`. Viene configurado liviano para 8 GB: un
proceso de servidor web, una corrida a la vez y sin DAG de ejemplo. Detalle y
pruebas: `docs/aprendizaje/etapa-08-airflow-a-mano.md`.

## Circuito: qué falló, cuándo y qué hacer

Cada corrida (con `pipeline.py` o con Airflow) deja su registro en
`lakehouse/_estado/circuito.json`: paso por paso, con herramienta, horas, estado y
qué hacer si falla, y las expectativas (pruebas de dbt y reglas de Vigía) con la tabla,
la columna y cuántas filas no las cumplen. Solo conteos: nunca valores.

Si una corrida se rompe, `pipeline.py` termina diciendo dónde y qué hacer. Vigía datos
lo muestra en **Control → Circuito** si se abre con
`FARO_CIRCUITO=<este proyecto>/lakehouse/_estado`: el caminito con cada parada, qué pasó
y qué hacer, un aviso en la campana y "Copiar para mi IA" para seguirlo en el asistente
que uses. Detalle: `docs/aprendizaje/herramienta-circuito.md`.

## Sistema de origen, DBA imaginario y tablero

El origen es una base SQLite que hace de SQL de la institución inventada
(`origen_sql/crear_base.py`, una vez); el primer paso del pipeline saca de ahí los CSV.
El DBA imaginario (`dba/dba_imaginario.py`) corrige en esa base lo que le marca la lista
de errores, y la corrida siguiente lo comprueba. El último paso publica oro en CSV
(`publicado/`) para Looker Studio. Detalle: `docs/aprendizaje/etapa-09-dba-imaginario.md`.

## Buenas prácticas: estándares, ingesta incremental, frescura y logs

`docs/estandares.md` reúne las reglas de plataforma de cada etapa, con cómo se comprueban
y de dónde salen. Los pagos entran de forma incremental (marca de agua y solape de 48 h,
sin duplicar aunque se repita la carga): para probarlo, `origen_sql/simular_dia.py`. dbt
mide la frescura del origen y cada corrida deja un log JSON en `lakehouse/_estado/logs/`.
Detalle: `docs/aprendizaje/etapa-10-buenas-practicas.md`.
