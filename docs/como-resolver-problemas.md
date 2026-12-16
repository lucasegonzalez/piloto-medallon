# Cómo buscar y resolver un problema

Guía práctica: qué hacer cuando algo falla, en qué orden mirar y cómo darte cuenta de
la causa real. La IA ayuda mucho, pero solo si le das el error exacto y sabés juzgar lo
que propone. Al final hay casos reales del piloto con su síntoma y su causa.

## El método, en seis pasos

1. **¿Qué paso falló?** Abrí Vigía → Circuito, o corré `.venv/bin/python estado.py`. El
   Circuito dice el paso, la hora, el motivo y qué hacer. No arranques por el código.
2. **Leé el mensaje entero**, sobre todo la **última** línea de error: en Python el error
   real está al final del traceback; en dbt, en la línea que dice `ERROR` o `FAIL`.
3. **Corré solo ese paso.** Cada paso es un comando suelto
   ([`manual-desde-cero.md`](manual-desde-cero.md)). Así tarda segundos y no minutos.
4. **Aislá la causa.** Hay tres sospechosos, en este orden:
   - **los datos**: ¿cambió algo del origen? Mirá el contrato, el volumen y la frescura;
   - **el entorno**: versión, zona horaria, memoria, permisos, red;
   - **el código**: ¿qué cambió desde la última corrida que anduvo? (`git log`, `git diff`).
5. **Reproducí en chico.** Un archivo, una tabla, una línea de prueba. Si no lo podés
   reproducir, todavía no entendiste la causa.
6. **Arreglá y dejá constancia.** El arreglo va con una prueba que lo hubiera detectado,
   una línea en `CHANGELOG.md` y, si fue una decisión, su registro en `docs/decisiones/`.

## Dónde deja rastro cada herramienta

| Herramienta | Dónde mirar | Qué buscar |
|---|---|---|
| Todo el circuito | `lakehouse/_estado/logs/<corrida>.jsonl` | El último evento con `"nivel": "error"`: paso, hora, motivo, duración |
| Spark (bronce, plata) | La salida del comando; con `SPARK_UI=true`, `http://localhost:4040` | `Py4JJavaError` → bajá hasta `Caused by:`; ahí está el error real de Java |
| Delta | `.venv/bin/python recorrido.py delta` o `DESCRIBE HISTORY` | Qué versión escribió cada carga, cuándo y cuántas filas |
| dbt | `logs/dbt.log`, `target/run_results.json`, `target/compiled/` | El SQL compilado de un modelo que falla: copialo y correlo en DuckDB para ver el error exacto |
| Pruebas de dbt | `dbt test --select <prueba> --store-failures` | Las filas que fallan quedan en una tabla para mirarlas |
| DuckDB | `.venv/bin/python recorrido.py tablas` | Consultar las capas a mano |
| Airflow | `.airflow/logs/` | El log de la tarea que falló (es el mismo paso del pipeline) |
| Vigía | La terminal donde corre `npm start` | Errores al leer `circuito.json` o al cargar un archivo |

## Cómo pedirle ayuda a una IA

- En Vigía → Circuito, el botón **"Copiar para mi IA"** arma el diagnóstico: paso, hora,
  motivo, expectativas que fallan y qué decía el sistema que hagas.
- Agregá **qué cambiaste** desde la última vez que anduvo y en qué máquina corre.
- Pedile que **explique la causa antes de cambiar código**, y que el arreglo venga con una
  prueba. Si propone tocar algo que el proyecto dice que no se toca (archivos generados,
  la carpeta de Vigía, el origen), frená.
- Desconfiá de un arreglo que "silencia" el error (subir un umbral, cambiar un `fail` por
  `warn`) sin explicar por qué el dato está bien.

## Casos reales del piloto

| Síntoma | Causa real | Cómo se encontró | Arreglo |
|---|---|---|---|
| La frescura decía "último dato hace −170 min" en la Mac, pero en la prueba en la nube daba bien | Spark guardaba las fechas en INT96 y la extensión Delta de DuckDB las leía como hora local (−03:00) | Diagnóstico con la hora del commit de Delta (UTC real) contra la que leía DuckDB: 3 h exactas de diferencia | Spark escribe `TIMESTAMP_MICROS` (decisión 0006); hubo que reconstruir el lakehouse |
| Una carga de bronce se cortó a la mitad | El proceso murió entre escribir la tabla y el manifiesto | Filas con ese sha256 en la tabla y no en el manifiesto | Bronce detecta el caso y completa el manifiesto (`REPARADO`), sin duplicar (etapa 3) |
| `dbt test` mostraba resultados viejos en el Circuito | `dbt docs generate` pisaba `target/run_results.json` | Comparar la hora de `run_results.json` con la de la corrida | Documentación en `target/docs`, frescura en `target/frescura` |
| La interfaz de DuckDB no abría | Necesita una base principal en la que pueda escribir | Mensaje de error de solo lectura | Base en memoria y la nuestra adjunta en solo lectura |
| Airflow decía `airflow: command not found` | El `PATH` no tenía el entorno `.venv-airflow` | Correr el mismo comando a mano dentro del entorno | `airflow_local.py` pone `.venv-airflow/bin` primero en el `PATH` |
| Una prueba de Vigía fallaba solo en la Mac | En macOS `/var` es un enlace a `/private/var` y las rutas no coincidían | La prueba comparaba rutas como texto | `realpathSync` en la prueba |
| Un comando de una línea con DuckDB daba "Connection has already been closed" | `duckdb.connect(...).sql(...)` sin guardar la conexión: Python la cierra antes de mostrar el resultado | El mismo comando con la conexión en una variable sí andaba | Guardar la conexión: `con = duckdb.connect(...); print(con.sql(...))` |
| La IA de la Mac tardaba más de 20 minutos en un paso de 5 | La máquina estaba saturada: Spotlight indexando el lakehouse y otros procesos | La carga del sistema (`load`) en 16–18 con 8 GB | Sacar `lakehouse/` de Spotlight; no correr otras cosas pesadas a la vez |
| Los subagentes de la IA no respondían | Apuntaban a un modelo que no existe en la configuración | El error decía que el modelo no existía | Cambiar el modelo en la configuración de OpenCode |
| El chat con IA dentro de Vigía se colgaba | Los modelos gratis se quedaban sin cupo y reintentaban sin fin | Procesos colgados que nunca terminaban | Se sacó el chat (decisión 0004) |

## Preguntas que conviene hacerse siempre

- ¿Funcionaba antes? ¿Qué cambió desde entonces: datos, código, máquina o versión?
- ¿Falla siempre o a veces? Si es a veces, sospechá del entorno (memoria, red, hora).
- ¿El número está mal o el control está mal? Antes de cambiar una regla, mirá el dato.
- ¿Lo puedo reproducir con una sola tabla o un solo archivo?
