# 0010 — Pruebas locales y sin errores silenciosos; Docker e integración continua, para más adelante

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Hay que poder demostrar que el código está probado y que no esconde errores. Docker y la
integración continua en GitHub son prácticas comunes, pero el piloto corre en una sola
Mac de 8 GB, lo prueba una IA local y todavía no tiene usuarios ni otro ambiente.

## Opciones consideradas

1. Sumar ya Docker y GitHub Actions: más piezas para mantener, Docker pesa en la Mac y
   no resuelve un problema que hoy exista.
2. Pruebas unitarias locales (pytest) de las piezas críticas y una regla automática
   contra errores silenciosos; Docker e integración continua cuando haya un segundo
   ambiente (la etapa de AWS) o más de una persona trabajando.

## Decisión

Opción 2. Herramientas cuando resuelven un problema real, no antes.

## Consecuencias

Menos piezas y menos carga en la Mac. Las pruebas corren en segundos con
`python -m pytest pruebas`. Docker e integración continua quedan anotados en
`docs/pendientes.md`, con el momento en que conviene sumarlos.
