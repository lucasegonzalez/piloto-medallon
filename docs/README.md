# Documentación del piloto

Toda la documentación sigue un mismo estándar, para que cualquiera (o cualquier IA)
sepa dónde va cada cosa y cómo se escribe. `gobierno/revisar_docs.py` lo controla.

## Cuatro tipos de documento (Diátaxis)

Se usa el marco [Diátaxis](https://diataxis.fr/): hay cuatro necesidades distintas y un
tipo de documento para cada una. Mezclarlas en un mismo documento es lo que más
complica la documentación.

| Tipo | Para qué sirve | Dónde está acá |
|---|---|---|
| **Tutorial** (aprender haciendo) | Recorrer una etapa de punta a punta y entenderla | `docs/aprendizaje/etapa-NN-*.md`, `herramienta-*.md` |
| **Guía práctica** (resolver algo) | Saber qué hacer en una situación concreta | `docs/guia-de-uso.md`, `docs/pendientes.md`, `docs/manual-desde-cero.md`, `docs/como-resolver-problemas.md`, `docs/camino-a-produccion.md` |
| **Referencia** (consultar un dato) | Reglas, contratos, entidades, columnas, comandos | `docs/estandares.md`, `docs/evaluacion-contra-marcos.md`, `docs/ontologia.md`, `docs/datos.md`, `gobierno/*.yml`, documentación de dbt (`recorrido.py docs`) |
| **Explicación** (entender por qué) | Las decisiones y su contexto | `docs/decisiones/` |

## Registros que acompañan a la documentación

- **`docs/decisiones/`**: un archivo por decisión importante (formato
  [MADR](https://adr.github.io/madr/), en castellano): contexto, opciones, decisión y
  consecuencias. Una decisión no se borra: si cambia, se escribe otra que la reemplaza y
  la vieja pasa a estado "reemplazada".
- **`CHANGELOG.md`**: qué cambió en cada versión, para personas, con el formato
  [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Cada rama suma su línea en
  "Sin publicar"; al unir a `main`, eso pasa a una versión con fecha.

## Reglas de escritura

- En castellano rioplatense, claro y sin jerga innecesaria; los términos técnicos se
  explican la primera vez.
- Datos inventados: sin nombres de instituciones reales ni datos personales.
- Las notas de aprendizaje no se reescriben (son historia); si algo cambió, se escribe
  una nota nueva.
- Cada nota de aprendizaje tiene al menos **Conceptos** y **Cómo comprobarlo**; las
  nuevas, además, **Qué se hizo** y **Por qué**.
- Cada paso nuevo del pipeline suma: su fila en la guía de uso, su entrada en `QUE_ES`
  de `gobierno/circuito.py`, su línea en `CHANGELOG.md` y, si implica una decisión, su
  registro en `docs/decisiones/`.

## Cómo se controla

```bash
.venv/bin/python gobierno/revisar_docs.py
```

Revisa que:
- cada nota esté en el índice de `docs/aprendizaje/README.md`;
- cada decisión tenga sus secciones;
- `CHANGELOG.md` tenga la sección "Sin publicar";
- cada paso del pipeline tenga su descripción en el Circuito.

El agente `verificador` lo corre antes de pedir que se una una rama.
