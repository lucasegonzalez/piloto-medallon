# 0006 — Fechas en Parquet como instante UTC (TIMESTAMP_MICROS)

- **Estado:** aceptada
- **Fecha:** 2026-12-15
- **Quién decide:** Lucas

## Contexto

Spark 3.5 escribía las fechas en Parquet como INT96. La extensión Delta de DuckDB las leía como hora local: en una Mac en −03:00, la frescura daba "hace −170 min".

## Opciones consideradas

1. Escribir la hora con zona en Python: Spark la guardaba peor.
2. Configurar Spark para escribir TIMESTAMP_MICROS (UTC explícito).

## Decisión

`spark.sql.parquet.outputTimestampType=TIMESTAMP_MICROS` en bronce y plata.

## Consecuencias

Cualquier lector interpreta igual la hora. Los datos escritos antes del cambio hubo que reconstruirlos. Regla general: guardar en UTC y convertir solo al mostrar.
