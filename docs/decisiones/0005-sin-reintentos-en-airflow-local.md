# 0005 — Sin reintentos automáticos en Airflow mientras corra local

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Astronomer recomienda reintentos para fallas pasajeras de red. En la Mac todo es local: una falla es casi siempre un error real.

## Opciones consideradas

1. Reintentos en todos los pasos.
2. Sin reintentos local; con reintentos solo en los pasos de red cuando vaya a la nube.

## Decisión

Sin reintentos mientras corra local.

## Consecuencias

Una falla se ve enseguida. En producción cambia (ver `docs/camino-a-produccion.md`, sección 3).
