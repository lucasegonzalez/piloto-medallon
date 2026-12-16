# 0003 — Vigía nunca ve filas

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Vigía gobierna estructura, reglas, glosario y tableros. Si leyera datos, cualquier error de Vigía expondría datos personales.

## Opciones consideradas

1. Que Vigía lea los datos para mostrar ejemplos.
2. Que Vigía reciba solo nombres, conteos, fechas y estados.

## Decisión

Vigía recibe solo nombres, conteos, fechas y estados. El registro del circuito y los logs cumplen la misma regla.

## Consecuencias

Los ejemplos de errores van al DBA en una lista con la clave y la regla, sin valores. Vigía no puede sugerir clasificación mirando muestras (OpenMetadata sí lo hace).
