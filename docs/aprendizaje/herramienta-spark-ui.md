# La interfaz web de Spark (localhost:4040)

Spark levanta una página web mientras un programa corre y la cierra cuando termina.
En este proyecto está apagada por defecto para ahorrar memoria; se prende con:

```bash
SPARK_UI=true SPARK_UI_ESPERA=900 .venv/bin/python spark/plata.py
# abrir http://localhost:4040 ; el programa espera 15 minutos antes de cerrar
```

Lo que sigue es lo que se vio en una corrida real de `plata.py` (16:15 a 16:16, unos
90 segundos).

## Conceptos clave

- **Evaluación perezosa.** Filtrar, cruzar o agregar columnas no ejecuta nada:
  Spark arma una receta. Recién corre cuando el código pide un resultado
  (**acción**): `count()`, guardar con `save()`, `first()`.
- **Job (trabajo).** Lo que se ejecuta por cada acción.
- **Stage (etapa).** Un job se parte en etapas en cada punto donde hay que
  redistribuir datos entre procesos (**shuffle**).
- **Task (tarea).** Una por cada pedazo de los datos (**partición**). Las tareas
  de una etapa corren en paralelo, tantas a la vez como núcleos.
- **Broadcast.** Mandar una copia de una tabla chica a cada proceso para cruzarla
  sin redistribuir la grande.
- **Persist / cache.** Guardar un resultado en memoria para no recalcularlo.

## Solapa Jobs

98 jobs en la corrida. Cada tabla deja el mismo patrón: contar las filas leídas,
guardar plata, contar, guardar cuarentena, contar.

- `count at ...` y `save at ...`: las acciones de `plata.py`.
- `Delta: Filtering files for query` / `DatabricksLogging`: trabajo propio de Delta.
  Lee su registro de transacciones (`_delta_log`) para saber qué archivos forman la
  versión actual, y escribe ahí cada cambio. Es lo que permite historial y time travel.
- **Stages "1/1 (1 skipped)"**: la etapa salteada ya estaba calculada y se reusó,
  por el `persist` del código.
- **Tasks "50/50"**: Delta lee su registro en 50 particiones por defecto. Con 2
  núcleos es exagerado y explica la mayoría de las 1015 tareas de la corrida.
  Se ajusta con `spark.databricks.delta.snapshotPartitions` (optimización pendiente).

## Solapa SQL / DataFrame

Muestra el plan de cada consulta como diagrama, que se lee **de abajo hacia arriba**.
La consulta que guarda `plata_facturas` muestra cada parte del código:

1. **Scan parquet**: lee bronce (Delta = archivos Parquet + registro de transacciones).
2. **HashAggregate + Exchange**: calcula el último batch de cada archivo de origen.
3. **BroadcastHashJoin**: cruza contra esa tabla chica sin redistribuir la grande.
4. **Exchange + Sort + Window**: detecta duplicados exactos (ordena y numera copias).
5. **InMemoryTableScan (24.240 filas) → Filter (23.640 filas)**: toma lo guardado en
   memoria y se queda con las válidas. Las 600 restantes van a cuarentena.

Los ceros en la parte baja del diagrama son porque esa parte salió de memoria.

## Solapa Executors

- En modo local hay un solo ejecutor, **driver**, con 2 núcleos (`local[2]`).
- **Storage Memory 434 MiB**: la parte del 1 GB del driver reservada para guardar
  datos en memoria.
- La corrida leyó 13,5 MiB y redistribuyó 5,3 MiB: muy poco para la máquina.
- Los 800 bloques en memoria son de Delta: guarda el estado de cada tabla que tocó
  (16 tablas × 50 particiones).

## Para explorar

- Jobs → **Event Timeline**: los jobs en el tiempo.
- Clic en el número de un job: su diagrama de etapas (DAG).
- **Stages**: duración de cada etapa y cuánto se redistribuyó.
- **Storage**: lo que está guardado en memoria en ese momento.

## Cómo prenderla en `bronce.py`

Mismo par de variables, ya soportadas en los dos scripts:

| Variable | Efecto | Default |
|---|---|---|
| `SPARK_UI` | `true` habilita la interfaz | `false` |
| `SPARK_UI_ESPERA` | segundos que el proceso sigue vivo después de la carga | `0` |

```bash
export JAVA_HOME="$PWD/.jdk/jdk-17.0.21.1+2/Contents/Home"
SPARK_UI=true SPARK_UI_ESPERA=600 \
  .venv/bin/python spark/bronce.py > /tmp/bronce_ui.log 2>&1 &
```

La interfaz vive lo que vive el proceso: al llamar `spark.stop()` se cierra el
puerto 4040. `SPARK_UI_ESPERA` existe para dejarla abierta y poder mirarla con
calma (el proceso se cierra solo, no hace falta matarlo).

Verificación rápida:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:4040/    # 200/302
curl -s http://localhost:4040/api/v1/applications | head -c 300
```

Detalle: con la salida redirigida a un archivo, `print` se bufferiza por bloques.
El aviso `Interfaz en http://localhost:4040 ...` lleva `flush=True`; sin eso no
aparece en el log hasta que el proceso muere.

## Errores comunes de interpretación

| Lo que parece | Lo que es |
|---|---|
| "skipped = caché" | Reutilización de una etapa ya calculada (`persist`/resultado previo) |
| "50 tasks = mi `shuffle.partitions` de 4" | El registro de Delta se lee en 50 particiones por defecto |
| "el job tardó 2 min, las etapas 5 s" | Tiempo en el driver (código Python fuera de Spark) |
| "pocas tasks = poco trabajo" | Puede ser una sola partición leyendo todo |
| "sin spill, todo bien" | Spill es un síntoma; la falta de paralelismo no genera spill |

## Videos y documentación

- Advancing Analytics — *Understanding the Spark UI*: <https://www.youtube.com/watch?v=rNpzrkB5KQQ>
- Data Architect Studio — *Spark UI Explained (Stages)*: <https://www.youtube.com/watch?v=TaHM0NZT8Ng>
- Databricks (Daniel Tomes) — *Practical Optimization*: <https://www.youtube.com/watch?v=_ArCesElWp8>
- Databricks (Daniel Tomes) — *Deep Dive, Proper Optimization*: <https://www.youtube.com/watch?v=daXEp4HmS-E>
- TechWithViresh — *Spark Execution Model*: <https://www.youtube.com/watch?v=JvKWWPmTVF0>
- *Understanding and Working with Spark Web UI for Beginners*: <https://www.youtube.com/watch?v=bM9q0rbe_WE>
- Documentación oficial: <https://spark.apache.org/docs/3.5.8/web-ui.html>
