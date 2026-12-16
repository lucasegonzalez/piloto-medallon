# CLAUDE.md — instrucciones para asistentes de IA

Este archivo complementa al `README.md`. Leerlo antes de tocar código.

## Convención: notas de aprendizaje

Cada vez que la persona usuaria pase la explicación de una **etapa** del pipeline
o de una **herramienta**, guardarla como archivo Markdown dentro de
`docs/aprendizaje/`:

- Etapa del pipeline → `etapa-NN-tema.md` (por ejemplo `etapa-04-plata-y-cuarentena.md`).
- Herramienta → `herramienta-nombre.md` (por ejemplo `herramienta-spark-ui.md`).

Después de agregar el archivo, sumarlo a la tabla del índice
`docs/aprendizaje/README.md` con su ruta y el tema en una línea.

Reglas de mantenimiento:

- No reescribir ni borrar notas previas: son material de estudio histórico.
- Si una nota nueva repite el contenido de otra, mover solo lo que aporta distinto
  a la nota que queda y eliminar el duplicado.
- Cada nota debe explicar qué se hizo, por qué y qué conceptos aparecen, y cómo
  comprobarlo.
- Los datos son ficticios: no incluir nombres de instituciones reales ni datos
  personales.

## Herramienta de gobernanza

El piloto usa Vigía datos (`~/Developer/vigia-datos`) para documentar y gobernar el
catálogo de tableros. Se levanta siempre con `FARO_PRIVADO` y `FARO_BLOBS`
apuntando a `~/Developer/vigia-prueba` y `PORT=4180`; nunca con la carpeta de datos
por defecto ni con otra copia.

Las reglas de negocio vienen de Vigía: `gobierno/reglas_plata.json` y
`macros/generado_reglas_vigia.sql` se generan con `gobierno/leer_reglas.py` y no se
editan a mano. Si se cambia cómo se traduce una regla, cambiarlo en los dos lados
(`spark/plata.py` y `macros/reglas_vigia.sql`); `tests/vigia_reconciliacion.sql`
avisa si dejan de coincidir.

Las métricas de oro también vienen de Vigía (glosario): `gobierno/metricas_oro.json`,
`macros/generado_metricas_vigia.sql` y `models/oro/generado_metricas.md` se generan
con `gobierno/leer_glosario.py` y no se editan a mano.

## Documentación

Sigue el estándar de `docs/README.md` (Diátaxis): tutoriales en `docs/aprendizaje/`,
guías en `docs/guia-de-uso.md` y `docs/camino-a-produccion.md`, referencia en
`docs/estandares.md`, explicación en `docs/decisiones/` (una decisión por archivo,
formato MADR, `plantilla.md`). Cada cambio suma su línea en `CHANGELOG.md` ("Sin
publicar"). Si un cambio resuelve algo de `docs/camino-a-produccion.md`, se marca ahí.
`gobierno/revisar_docs.py` tiene que dar "sigue el estándar" antes de pedir que se una
una rama.

## Ontología y base de conocimiento

`gobierno/ontologia.yml` (entidades, relaciones y dominios) se edita a mano, con una rama;
`docs/ontologia.md` y `gobierno/exportes/conocimiento.jsonl` los genera
`gobierno/base_conocimiento.py`. Una tabla o relación nueva va primero a la ontología.
La base de conocimiento nunca lleva valores de filas.

## Pruebas y oficio

Cada pieza nueva con lógica suma su prueba en `pruebas/` (pytest, sin Java ni datos).
Ningún `except` se traga un error (`pruebas/test_sin_errores_silenciosos.py`). Las
versiones van en `requirements.txt`; lo que se necesite para desarrollar, en
`requirements-dev.txt`. Docker e integración continua quedan para más adelante
(decisión 0010): no sumarlos sin que Lucas lo pida.

## Estándares

`docs/estandares.md` tiene las reglas de plataforma por etapa (ingesta idempotente e
incremental, conservación, pruebas, frescura, logging, seguridad), cada una con cómo se
comprueba y su fuente. Un cambio que se aparte de un estándar lo dice en ese archivo; las
reglas de negocio no van ahí: viven en Vigía.

## Seguridad y acceso

La clasificación de cada columna viene de Vigía: `gobierno/clasificacion.json`,
`macros/generado_clasificacion_vigia.sql` y `models/acceso/generado_*.sql` se generan con
`gobierno/leer_clasificacion.py` y no se editan a mano. Qué ve cada rol está en
`gobierno/politica_acceso.yml`. Lo publicado sale solo del rol `tablero`. La clave de los
seudónimos nunca va al repositorio (`gobierno/secreto.py`).

## Estado y circuito

`estado.py` (dónde estoy, próximo paso) y `pipeline.py` (correr todo en orden) son
la puerta de entrada para la persona usuaria. Cada etapa nueva tiene que:

- sumar su paso a `PASOS` en `pipeline.py`,
- sumar su entrada en `QUE_ES` de `gobierno/circuito.py` (herramienta, qué hace y qué
  hacer si falla: es lo que muestra la página Circuito de Vigía),
- sumar su control a `estado.py` (cada script deja constancia con
  `entorno.anotar_paso(...)` en `lakehouse/_estado/`),
- sumar su fila a `docs/guia-de-uso.md` ("Dónde se ve cada cosa" y "Qué hago cuando…").

## Registro del circuito y ecosistema

`gobierno/circuito.py` deja en `lakehouse/_estado/circuito.json` qué paso corrió, cuándo,
cómo terminó y qué expectativas fallaron (pruebas de dbt y reglas de Vigía), y suma cada
corrida a `circuito-historial.jsonl`. Lo usan `pipeline.py` y el DAG. Solo nombres,
conteos, fechas y estados: nunca valores de filas (lo lee Vigía).

Agentes en `.opencode/agents/` (`verificador`, `guardian`) y skills en `.claude/skills/`
(`nuevo-proyecto`, `como-venimos`). Antes de pedir que se una una rama: `verificador`
con todo coincide y `guardian` sin hallazgos.
