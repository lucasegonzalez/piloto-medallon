# 0004 — Sin chat con IA dentro de Vigía

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Se probó un chat con OpenCode y modelos gratuitos para preguntarle a Vigía cómo venía el pipeline. Los modelos gratis se quedaban sin cupo, reintentaban sin fin y tardaban mucho.

## Opciones consideradas

1. Mantener el chat con un modelo pago.
2. Que el sistema diga solo dónde se rompió y qué hacer (Circuito), y que la IA de la Mac lea el registro con la skill `como-venimos`.

## Decisión

Sin chat en Vigía. El Circuito explica qué pasó y qué hacer, con un botón para copiar el diagnóstico y pegárselo a cualquier IA.

## Consecuencias

Más simple y sin costo. El detalle está en `docs/aprendizaje/herramienta-circuito.md`.
