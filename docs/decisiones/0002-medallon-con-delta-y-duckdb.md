# 0002 — Medallón con Delta Lake y DuckDB, con Spark solo hasta plata

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

El piloto tiene que mostrar el patrón que usan los equipos de datos (capas, historial, cuarentena) y correr en una Mac de 8 GB.

## Opciones consideradas

1. Todo en SQL Server: es lo que hay en el trabajo, pero no guarda historial de cada carga ni separa capas.
2. Todo en Spark: pesado para la máquina.
3. Spark + Delta para bronce y plata; dbt + DuckDB para medir, probar y armar oro.

## Decisión

Spark y Delta hasta plata (historial, cargas atómicas, time travel) y dbt con DuckDB desde plata (pruebas, documentación, linaje).

## Consecuencias

Corre en la Mac. Hay que cuidar los formatos entre herramientas (ver 0006).
