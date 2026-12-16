# 0009 — Ontología liviana y base de conocimiento para personas y máquinas

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas

## Contexto

La idea es tener más adelante un chat que conteste preguntas sobre los datos. Los
sistemas que solo indexan documentos contestan cualquier cosa: no saben qué es cada
término, cómo se relacionan las cosas ni qué es personal. El copiloto que se probó
dentro de Vigía no funcionó (decisión 0004), en parte por eso.

## Opciones consideradas

1. Indexar la documentación tal cual (PDF o Markdown) en un RAG.
2. Una ontología formal (OWL/RDF) con un motor de grafos: potente, pero pesada para el
   piloto.
3. Una ontología liviana en YAML, controlada contra los datos y las pruebas de dbt, más
   una base de conocimiento en JSON Lines que une ontología, glosario, reglas,
   clasificación, operación, decisiones y documentación.

## Decisión

Opción 3. Cada registro tiene id, tipo, texto para buscar, dominio, sensibilidad, fuente
y vínculos. Sirve para que una persona lo lea, para que un agente lo consulte y para que
un RAG lo indexe. Nunca lleva valores de filas (decisión 0003).

## Consecuencias

Un RAG futuro puede filtrar por sensibilidad y tipo, seguir vínculos y citar la fuente.
Si la ontología no coincide con los datos, el pipeline avisa. Si hiciera falta
intercambiarla con otros sistemas, se puede pasar a SKOS (taxonomía) u OWL (ontología)
desde el mismo YAML.
