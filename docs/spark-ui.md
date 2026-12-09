# Interfaz web de Spark: cómo prenderla y cómo leerla

Guía de consulta para este proyecto. Explica qué hace la Spark UI, cómo
habilitarla en `spark/bronce.py`, cómo interpretar cada pestaña y qué métricas
importan según la escala del pipeline.

Versión de referencia: **Spark 3.5.10** (PySpark del `.venv`).

---

## 1. Qué es

La Spark UI es un servidor web que el **driver** levanta mientras la aplicación
está viva. No muestra tu código Python: muestra el trabajo que Spark ejecutó.

La jerarquía es siempre la misma:

```
Aplicación
  └── Job        (una "acción": count(), show(), write().save(), collect())
        └── Stage  (se corta en cada shuffle: join, groupBy, repartition, distinct)
              └── Task   (una por partición)
```

- **Transformación** (`select`, `filter`, `withColumn`): perezosa, no ejecuta nada.
- **Acción** (`count`, `write`, `show`, `collect`): dispara un Job.
- **Shuffle**: movimiento de datos por red/disco entre stages. Es la frontera
  cara de Spark.

Si entendés "acción → job → stage → task", la UI deja de ser un misterio.

---

## 2. Prenderla en este proyecto

Por defecto está apagada para que el script termine rápido. Se controla con dos
variables de entorno, ya soportadas en `spark/bronce.py`:

| Variable | Efecto | Default |
|---|---|---|
| `SPARK_UI` | `true` habilita la UI | `false` |
| `SPARK_UI_ESPERA` | segundos que el proceso queda vivo **después** de terminar la carga | `0` |

### Uso

```bash
export JAVA_HOME="$PWD/.jdk/jdk-17.0.21.1+2/Contents/Home"
rm -rf lakehouse                       # opcional: fuerza una carga real
SPARK_UI=true SPARK_UI_ESPERA=600 \
  .venv/bin/python spark/bronce.py > /tmp/bronce_ui.log 2>&1 &
```

Después abrí <http://localhost:4040> mientras el proceso siga vivo.

Verificación rápida desde la terminal:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:4040/          # 200/302
curl -s http://localhost:4040/api/v1/applications | head -c 300          # JSON con la app
```

### Detalles que importan

- **La UI vive lo que vive el proceso.** Cuando `main()` llama a `spark.stop()`,
  el puerto 4040 se cierra. `SPARK_UI_ESPERA` existe justamente para dejarla
  abierta y poder mirarla con calma.
- **`print` con salida redirigida a archivo se bufferiza.** El aviso
  `Interfaz en http://localhost:4040 ...` lleva `flush=True`: sin eso, con
  `> /tmp/bronce_ui.log` no aparece hasta que el proceso muere (buffering por
  bloques de stdout). Si agregás mensajes nuevos que se esperan "en vivo" en un
  log, usá `flush=True` o `PYTHONUNBUFFERED=1`.
- **No hace falta matar el proceso.** `SPARK_UI_ESPERA` lo cierra solo.
- Si el puerto 4040 está ocupado por otra SparkSession, Spark usa 4041, 4042…

---

## 3. Cómo leer cada pestaña

### Jobs

Una fila por acción. La columna **Description** te dice qué disparó el job:

| Description típica | Origen en el código |
|---|---|
| `csv` | lectura de un CSV (`spark.read.csv`) |
| `count` | `df.count()` — en `bronce.py`, `filas = df.count()` y los conteos finales |
| `save` | escritura (`write.format("delta").save`) |
| `recordDeltaOperationInternal` | operación interna de Delta Lake (commit, snapshot) |

**Qué mirar:** Submitted vs Duration. Si un job dice 2 min pero sus stages suman
5 s, el tiempo se pierde en el **driver** (Python puro, `toPandas()`, loops).

### Stages

Un stage se corta en cada shuffle. Acá se diagnostica el 90% de los problemas.

En **Summary Metrics** (por task) mirá:

| Métrica | Señal |
|---|---|
| `Duration` p50 vs **Max** | p50 chico + max enorme = **data skew** (una partición con casi todo) |
| `Spill (Memory/Disk)` ≠ 0 | la partición no entró en RAM → escritura temporal a disco |
| `Shuffle Read/Write` | cuánto mueve el shuffle; si es gigante, filtrar antes de agrupar |
| `GC Time` | > 10% del task time → falta RAM o demasiados objetos |

**skipped tasks** (tareas omitidas) NO significan "caché". Significan que Spark
**reutilizó la salida de un stage anterior ya materializado** (típicamente un
shuffle ya escrito). Es una buena señal, pero no es `cache()`.

El **event timeline** del stage muestra visualmente las tasks: barras parejas =
bien; una barra gigante = skew.

### Executors

Salud del clúster/máquina.

- **GC Time** vs **Task Time**: si GC pasa el 10%, la JVM limpia memoria más de lo
  que procesa.
- **Failed tasks** con reintentos: suele ser OOM o timeouts.
- **Storage Memory**: cuánta RAM retiene datos cacheados.

### SQL / DataFrame

La más amigable para entender **qué hace** una consulta. Muestra el plan físico
como bloques:

- **Scan / BatchScan**: archivos leídos y su tamaño. Acá se ve el *small files
  problem* (miles de archivos diminutos → Spark pierde tiempo abriendo archivos).
- **Exchange**: cada bloque es un shuffle. Muchos `Exchange` encadenados =
  reorganización innecesaria.
- **Filter**: si filtrás por fecha y el scan sigue leyendo todo, no hubo
  *partition pruning*.
- **WholeStageCodegen**: operadores fusionados en una sola función Java.

Clic en **Details** muestra los planes lógico y físico (`explain` en texto).

### Environment / Storage

- **Environment**: configuración efectiva (`spark.sql.shuffle.partitions`,
  memoria, etc.). Útil para confirmar que tu `.config(...)` se aplicó.
- **Storage**: RDDs/DataFrames cacheados y su tamaño por executor.

---

## 4. Qué mirar en ESTE pipeline

Escala actual: ~2.000–24.000 filas, `local[2]`, driver de 1 GB.

**Conclusión honesta: a esta escala no hay nada que optimizar.** Mirar skew,
spill o shuffle acá es medir consumo de nafta con el auto estacionado. El valor
de la UI en este proyecto es **didáctico**: aprender a leer el DAG.

Lo que sí vale la pena:

1. **Jobs → Description** para mapear cada acción a su línea de código.
2. **SQL → Scan** para ver cuántos archivos lee Delta (el problema real de un
   lakehouse es *small files*, no el paralelismo).
3. **Environment** para confirmar `spark.sql.shuffle.partitions = 4`.
4. **Executors → GC** como termómetro si subís volumen o bajás memoria.

### Sobre los stages de 50 tasks

`bronce.py` configura `spark.sql.shuffle.partitions = 4`. Si aparecen stages con
50 tasks, **no** salen de esa config: son operaciones internas de Delta
(snapshot/manifest). Antes de concluir "esto está mal particionado", abrí el
**SQL tab** y mirá qué operación es realmente.

---

## 5. Orden de lectura recomendado

1. **SQL** → la query más lenta.
2. De ahí al **Stage** que la compone.
3. `Summary Metrics` (min/p25/p50/p75/max) → buscás skew.
4. Si hay `Spill`, `Shuffle` grande o GC alto, ahí hay un problema real.
5. **Jobs** al final, solo para atar cada acción a tu código.

---

## 6. Videos y documentación

### Videos (YouTube)

- **Advancing Analytics — "Advancing Spark: Understanding the Spark UI"**  
  <https://www.youtube.com/watch?v=rNpzrkB5KQQ>  
  Recorrido completo por Jobs, Stages, Executors y SQL; explica skew con un caso real.

- **Data Architect Studio — "Spark UI Explained: Stages tab"**  
  <https://www.youtube.com/watch?v=TaHM0NZT8Ng>  
  Corto y directo: DAG, event timeline, detección de skew y shuffle read.

- **Databricks — "Apache Spark Core: Practical Optimization" (Daniel Tomes)**  
  <https://www.youtube.com/watch?v=_ArCesElWp8>  
  Cómo usar la UI para diagnosticar particiones, shuffle y memoria.

- **Databricks — "Apache Spark Core: Deep Dive, Proper Optimization"**  
  <https://www.youtube.com/watch?v=daXEp4HmS-E>  
  Versión profunda del anterior. Explica *por qué* el plan se ve como se ve.

- **TechWithViresh — "Spark Execution Model"**  
  <https://www.youtube.com/watch?v=JvKWWPmTVF0>  
  Modelo de ejecución (driver, executors, stages, tasks) mapeado a la UI.

- **"Understanding and Working with Spark Web UI for Beginners"**  
  <https://www.youtube.com/watch?v=bM9q0rbe_WE>  
  Introducción pestaña por pestaña, sin asumir experiencia previa.

### Documentación oficial

- Web UI (Spark 3.5): <https://spark.apache.org/docs/3.5.8/web-ui.html>
- Configuración de Spark: <https://spark.apache.org/docs/3.5.8/configuration.html>

---

## 7. Errores comunes de interpretación

| Lo que parece | Lo que es |
|---|---|
| "skipped = caché" | Reutilización de la salida de un stage previo ya materializado |
| "50 tasks = mi shuffle de 4 particiones" | Casi siempre metadata/snapshot de Delta; confirmar en SQL tab |
| "el job tardó 2 min, los stages 5 s" | Tiempo en el driver (código Python fuera de Spark) |
| "pocas tasks = poco trabajo" | Puede ser una sola partición leyendo todo |
| "sin spill, todo bien" | Spill es solo un síntoma; la falta de paralelismo no genera spill |
