# 0010 — Pruebas unitarias, integración continua y Docker; sin errores silenciosos

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Cada rama la probaba a mano la IA de la Mac: tardaba, dependía de una máquina saturada y
no quedaba registro público. Un ingeniero de datos tiene que poder demostrar que su
código está probado, que corre igual en cualquier máquina y que no esconde errores.

## Opciones consideradas

1. Seguir probando todo a mano en la Mac.
2. Pruebas unitarias (pytest) de las piezas críticas, integración continua en GitHub
   Actions y una imagen de Docker; la Mac queda para la prueba de punta a punta con datos.

## Decisión

Opción 2. Además, una regla automática: ningún `except` puede tragarse un error en
silencio (`pruebas/test_sin_errores_silenciosos.py`).

## Consecuencias

Cada rama llega a la Mac ya probada en una máquina limpia. Docker hace que el piloto
arranque igual en cualquier lado. Las pruebas de punta a punta con Spark y Delta todavía
se hacen en la Mac (pendiente: integración con Spark en la integración continua).
