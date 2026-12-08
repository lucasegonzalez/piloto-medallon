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

## Problema: versión de Python en driver vs workers

En macOS Monterey el `python3` del sistema es 3.9. Spark lanzaba los workers con
ese intérprete mientras el driver corría con el Python 3.12 del `.venv`, y fallaba
con `PYTHON_VERSION_MISMATCH` ("Python in worker has different version (3, 9)
than that in driver 3.12").

**Solución**: fijar `PYSPARK_PYTHON` y `PYSPARK_DRIVER_PYTHON` al intérprete del
venv (`sys.executable`) antes de crear la `SparkSession`. Ya está aplicado dentro
de `spark/bronce.py`, así que no hace falta exportarlo a mano.

## Próximos pasos

1. **Arreglo de bronce para cargas cortadas (antes de la etapa 4)**: hoy, si una
   corrida se corta entre escribir la tabla y el manifiesto, queda una tabla
   escrita sin registro en `_manifiesto`; al reintentar (append-only) se
   duplicaría. Hay que hacer la carga atómica/consistente (p. ej. escribir a una
   ubicación de staging y recién commitear tabla + manifiesto juntos, o registrar
   el intento antes y reconciliar al reanudar). Nota: una corrida cortada dejó
   `bronce_carreras` sin manifiesto y hubo que limpiar `lakehouse/` a mano.
2. **Etapa 4 — Plata y cuarentena**: castear tipos y limpiar los errores sembrados
   (vacíos, duplicados, fechas, montos negativos, pagos huérfanos, emails,
   carreras inexistentes), enviando lo inválido a tablas de cuarentena.
