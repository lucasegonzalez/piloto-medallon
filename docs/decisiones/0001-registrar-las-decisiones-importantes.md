# 0001 — Registrar las decisiones importantes

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

Las decisiones del piloto (por qué Delta, por qué sin chat, por qué copias por rol) estaban repartidas en conversaciones y notas. Cuando alguien nuevo (o una IA) entra al proyecto, no tiene forma de saber por qué las cosas son como son.

## Opciones consideradas

1. Seguir anotando en las notas de aprendizaje: mezcla el tutorial con la explicación.
2. Un registro de decisiones (ADR, formato MADR): un archivo corto por decisión, que no se borra.

## Decisión

Registro de decisiones en `docs/decisiones/`, con la plantilla `plantilla.md`, y documentación organizada según Diátaxis (ver `docs/README.md`).

## Consecuencias

Cada decisión importante suma un archivo. Se escriben retroactivamente las decisiones que ya estaban tomadas (0002 a 0008).
