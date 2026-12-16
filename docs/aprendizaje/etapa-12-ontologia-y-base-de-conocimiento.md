# Etapa 12: ontología, taxonomía y base de conocimiento

## Qué se hizo

1. **`gobierno/ontologia.yml`**: las cosas de las que habla el negocio (Alumno, Carrera,
   Factura, Pago), con definición, sinónimos, clave, tabla y columnas; cómo se relacionan
   ("un pago cancela una factura", muchos a uno); y la **taxonomía de dominios**
   (Académico y Finanzas y Tesorería), con el área que responde por cada uno.
2. **Paso "Base de conocimiento"** (`gobierno/base_conocimiento.py`):
   - **controla** que cada tabla y columna exista, que cada relación tenga su prueba en
     dbt y que cada entidad tenga dominio;
   - **arma** `gobierno/exportes/conocimiento.jsonl`: un registro por cosa (dominio,
     entidad, atributo, regla, relación, métrica, paso, decisión y trozo de
     documentación), todos con el mismo formato;
   - **genera** `docs/ontologia.md`, con un diagrama.
3. **Evaluación contra marcos oficiales** (`docs/evaluacion-contra-marcos.md`) y, de lo
   que faltaba, el pilar **distribución**: el paso "Perfil de los datos"
   (`gobierno/perfil_datos.py`) mide cada columna de lo que llegó y avisa si cambia mucho
   respecto de la corrida anterior. De las columnas personales solo guarda nulos y
   distintos, nunca un valor.
4. **Manuales**: `docs/manual-desde-cero.md` (todo el piloto comando por comando) y
   `docs/como-resolver-problemas.md` (método y casos reales). Además, `requirements.txt`
   con las versiones probadas.

## Por qué

- Un sistema que "lee PDFs y contesta" adivina: busca texto parecido sin saber qué es
  cada cosa ni qué puede mostrar. Con la ontología, el glosario y la clasificación
  vinculados, un buscador o un RAG puede responder con fuente, seguir relaciones (de la
  métrica a sus tablas, de una columna a su regla y su dueño) y filtrar por sensibilidad
  antes de contestar.
- Los datos tienen que servir a personas y a máquinas: el mismo registro tiene un texto
  para leer y campos para calcular. Los pasos llevan su duración media y los volúmenes,
  para estimar costos y buscar dónde mejorar.
- Saber hacerlo a mano es lo que permite explicarlo y darse cuenta cuando la IA se
  equivoca.

## Conceptos

- **Glosario**: qué significa cada término (vive en Vigía).
- **Taxonomía**: categorías en árbol para clasificar. Acá hay dos: dominios y sensibilidad.
- **Ontología**: entidades, relaciones y reglas entre ellas. Esta es "liviana": un YAML
  controlado contra los datos. La versión formal usa estándares del W3C (SKOS para
  taxonomías, OWL para ontologías), si hiciera falta intercambiarla con otros sistemas.
- **Base de conocimiento para RAG**: trozos con un texto para buscar y metadatos (tipo,
  dominio, sensibilidad, fuente, vínculos). Un RAG busca por el texto y filtra por los
  metadatos. Nunca lleva valores de filas.
- **Tipos de documento (Diátaxis)**: cada trozo de documentación dice si es tutorial,
  guía, referencia o explicación.

## Cómo comprobarlo

Perfil: `.venv/bin/python gobierno/perfil_datos.py` dos veces seguidas → "sin cambios
grandes". Si cambia algo grande en el origen (por ejemplo, el DBA corrige mucho), avisa
qué columna y cuánto.

```bash
.venv/bin/python gobierno/base_conocimiento.py      # "RESULTADO: ontología consistente"
grep '"tipo": "relacion"' gobierno/exportes/conocimiento.jsonl
.venv/bin/python -c "import duckdb; print(duckdb.sql(\"select tipo, count(*) from read_json_auto('gobierno/exportes/conocimiento.jsonl') group by 1\"))"
```

Prueba del control: cambiá en `gobierno/ontologia.yml` la columna `sede` por `sede_x` y
volvé a correrlo. Tiene que decir `alumno.sede_x: la columna no existe en
plata_alumnos`. Después volvé a dejarla como estaba.
