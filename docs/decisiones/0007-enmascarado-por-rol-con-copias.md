# 0007 — Enmascarado por rol con copias de oro, no con enmascarado del motor

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Lo publicado para Looker salía con legajo, nombre y apellido. DuckDB no tiene enmascarado dinámico como SQL Server, Snowflake o Databricks.

## Opciones consideradas

1. Enmascarar a mano en cada modelo de oro.
2. Una copia de oro por rol (`acceso_<rol>`) generada desde la clasificación de Vigía y una política de acceso.
3. Mover oro a un motor con enmascarado dinámico.

## Decisión

Copias por rol generadas por dbt; lo publicado sale solo del rol `tablero`; la Revisión de seguridad frena si algo personal se publica.

## Consecuencias

Funciona en DuckDB y se entiende fácil. Ocupa más espacio. En producción se reemplaza o se combina con lo que ofrezca el motor (ver `camino-a-produccion.md`, sección 4).
