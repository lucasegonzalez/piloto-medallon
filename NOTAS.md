# Notas de progreso

## Estado por etapas

- **Etapa 1 — Scaffold**: repo, `.venv` (dbt, pyspark 3.5.10, faker) y
  `.venv-airflow` (Airflow 2.10.5), Temurin JDK 17, `dbt debug` OK, Spark hello
  world OK, Airflow verificado en `:8080`. Todo nativo (sin Docker: en este Mac
  Intel/Monterey Homebrew es Tier 3 y compila de fuentes; se descartó Colima).
- **Etapa 2 — Datos ficticios**: `generar_datos.py` con Faker `es_AR`, seed
  `20250101`, reproducible. 5 CSV en `origen/` + `errores_sembrados.json`
  (vacíos, duplicados, fechas mal, montos negativos, pagos huérfanos, emails mal,
  carreras inexistentes, alumnos duplicados para Splink).
- **Etapa 3 — Bronce**: `spark/bronce.py` carga los CSV a tablas Delta
  append-only en `lakehouse/bronce/` con columnas técnicas y un manifiesto
  (`_manifiesto`) idempotente por sha256. `pagos.csv` y `pagos_2025_12.csv`
  comparten `bronce_pagos` en batches distintos. Verificado: conteos exactos,
  re-ejecución sin duplicar y time travel (v0 19788 → v1 21562).
  **Reparación de cargas cortadas (hecho)**: si la tabla ya tiene filas con ese
  sha256 pero falta el manifiesto, no se vuelve a agregar; se completa el
  manifiesto e imprime `REPARADO`. Probado con `BRONCE_SIMULAR_CORTE=alumnos.csv`
  (corte tras escribir la tabla, antes del manifiesto) y reintento: `SALTEADO`
  carreras, `REPARADO` alumnos 2020, resto `CARGADO`, conteos 15 / 2020 / 24240 /
  21562.
- **Etapa 4 — Plata y cuarentena**: `spark/plata.py` rearma plata desde bronce
  (overwrite) tomando el último batch de cada archivo, con conversión segura de
  tipos (`try_cast`: inválido → `null`, nunca aborta). Cada fila va a
  `plata_<tabla>` o `cuarentena_<tabla>` (`dq_errors`, `is_valid = false`), ambas
  con las columnas técnicas de origen. `spark/validar_plata.py` verifica
  conservación (bronce = plata + cuarentena), errores sembrados, falsos positivos
  y duplicados Splink que siguen en plata. Verificado: 15/15/0, 2020/1860/160,
  24240/23640/600, 21562/21139/423; `validar_plata.py` → "todo coincide", exit=0;
  `DESCRIBE HISTORY` de `plata_alumnos` con versiones 0 y 1.
- **Etapa 5 — Gobernanza con Vigía datos**: las reglas de negocio dejan de estar
  en el código. `gobierno/exportar_estructura.py` (paso 1) exporta la estructura
  al formato que Vigía espera (12 objetos, 140 columnas, dos `.xlsx`).
  `gobierno/leer_reglas.py` (paso 2) lee `metadatos.json` de Vigía en solo lectura
  y escribe `gobierno/reglas_plata.json` (10 reglas: 5 / 3 / 2);
  `spark/plata.py` las aplica en cada corrida (`Reglas de negocio desde Vigía
  datos: 10`) y `validar_plata.py` reporta los códigos `vigia:...`. Verificado:
  mismos conteos de siempre y "todo coincide", exit=0.

- **Etapa 8 — Airflow a mano**: `dags/piloto_medallon.py` arma una tarea por
  cada paso de `PASOS` (pipeline.py) más `estado`; `schedule=None`, sin
  reintentos, una corrida a la vez. `airflow_local.py correr|levantar|clave`
  (modo liviano). Probado: corrida completa en verde con los números de siempre,
  dbt test fallando (Excel igual se exporta, corrida en rojo), plata fallando (lo
  que sigue no corre) y sin carpeta de Vigía (pasos de Vigía salteados).
  Memoria: ~850 MB sin pantalla, ~770 MB pantalla quieta, ~1,5 GB pantalla
  corriendo.

- **Registro del circuito y Circuito en Vigía**: `gobierno/circuito.py` (circuito.json +
  historial; expectativas de dbt desde run_results/manifest y reglas de Vigía desde
  exportar_calidad), usado por pipeline.py y el DAG. Vigía (rama circuito-y-copiloto, sin chat)
  lo muestra en /circuito con chequeo del día, avisos y "Copiar para mi IA". El chat con
  OpenCode se probó y se sacó (modelos gratis lentos y sin cupo). pipeline.py termina
  diciendo dónde se rompió. Agentes verificador y guardián, skills nuevo-proyecto y
  como-venimos.

- **Etapa 9 — DBA imaginario**: origen_sql (SQLite como SQL de origen; extraer.py es
  el paso 3 y deja los CSV byte a byte iguales si no hubo cambios), dba_imaginario.py
  (corrige por motivo, pendientes de otras áreas, descuenta control_sembrados) y
  publicar_oro.py (oro en CSV para Looker). Verificado: después del DBA al 60 %, lista
  1183 -> 737, oro $ 317.371.464 (1832 de 1948), validación todo coincide.

## Problema: versión de Python en driver vs workers

En macOS Monterey el `python3` del sistema es 3.9. Spark lanzaba los workers con
ese intérprete mientras el driver corría con el Python 3.12 del `.venv`, y fallaba
con `PYTHON_VERSION_MISMATCH` ("Python in worker has different version (3, 9)
than that in driver 3.12").

**Solución**: fijar `PYSPARK_PYTHON` y `PYSPARK_DRIVER_PYTHON` al intérprete del
venv (`sys.executable`) antes de crear la `SparkSession`. Ya está aplicado dentro
de `spark/bronce.py`, así que no hace falta exportarlo a mano.

## Próximos pasos

1. **Etapa 5 en adelante**: capa oro, modelos dbt y orquestación con Airflow
   (ya instalados en la etapa 1).
2. **Alumnos duplicados (Splink)**: resolverlos en la etapa 8; hoy quedan en
   plata con el DNI normalizado.
