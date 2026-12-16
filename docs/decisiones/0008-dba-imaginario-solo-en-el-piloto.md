# 0008 — El DBA imaginario solo existe en el piloto

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Para mostrar el circuito completo (detectar, avisar, corregir en el origen, volver a medir) hacía falta alguien que corrigiera. En la vida real el pipeline no escribe en el origen.

## Opciones consideradas

1. No simular la corrección: el circuito queda incompleto.
2. Un script que hace de DBA, solo en el piloto.

## Decisión

`dba/dba_imaginario.py` corrige la base de mentira y deja constancia; no es un paso del pipeline.

## Consecuencias

Se ve el circuito completo. En producción se reemplaza por tickets a cada área (ver `camino-a-produccion.md`, sección 2).
