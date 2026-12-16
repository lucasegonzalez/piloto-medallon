# Registro de cambios

Los cambios importantes del piloto, para personas. El formato sigue
[Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/): cada versión tiene fecha
(AAAA-MM-DD) y los cambios van agrupados en Agregado, Cambiado, Obsoleto, Eliminado,
Corregido y Seguridad. Cada rama suma sus líneas en "Sin publicar"; al unirla a `main`,
eso pasa a una versión nueva.

## [Sin publicar]

## [0.11.0] - 2026-12-16

### Agregado
- Clasificación de columnas desde Vigía y paso "Clasificación de Vigía".
- Copia de oro por rol (`acceso_tesoreria`, `acceso_analistas`, `acceso_tablero`) según
  `gobierno/politica_acceso.yml`.
- Paso "Revisión de seguridad" (lo publicado sin datos personales, sin credenciales en
  el repositorio, clave de seudónimos protegida).
- Contrato con el origen (`gobierno/contrato_origen.yml`) y control de volumen en bronce.
- Aviso si la métrica certificada salta más de un 30 % entre corridas.
- `docs/camino-a-produccion.md`: qué cambia para pasar a producción.
- Ontología liviana y taxonomía de dominios (`gobierno/ontologia.yml`, `docs/ontologia.md`).
- Paso "Base de conocimiento": controla la ontología y arma `conocimiento.jsonl` para
  buscar, para agentes y para un RAG futuro (decisión 0009).
- `docs/manual-desde-cero.md`, `docs/como-resolver-problemas.md` y `requirements.txt`.
- `docs/evaluacion-contra-marcos.md`: el piloto contra DAMA-DMBOK, los marcos
  well-architected de Databricks y AWS, los pilares de observabilidad de datos y el
  monitoreo de Google SRE, con lo que falta en orden.
- Paso "Perfil de los datos": distribución de cada columna por corrida, con aviso si
  cambia mucho; sin valores de columnas personales.
- Estándar de documentación (`docs/README.md`), registro de decisiones
  (`docs/decisiones/`), este registro de cambios y `gobierno/revisar_docs.py`.

- Pruebas unitarias (`pruebas/`, pytest) y regla contra errores silenciosos (decisión 0010).
- Estimación de costos en AWS (`gobierno/estimar_costo.py`, `gobierno/costos.yml`).
- `docs/pendientes.md`: todo lo que falta, en un solo lugar.

### Cambiado
- "Publicar oro" publica solo la versión del rol `tablero`.

### Corregido
- Siete lugares que escondían el motivo de un error (`except` demasiado amplios o con `pass`).
- La revisión de seguridad marcaba `.env.example` como archivo de secretos.
- El contrato con el origen se revisa en cada corrida, no solo cuando entra un archivo
  nuevo: antes, sin cargas nuevas, el Circuito no mostraba ningún control de contrato.
- El límite del aviso de salto de la métrica pasa a `dbt_project.yml`
  (`salto_maximo_metrica`).
- Los límites del perfil de los datos pasan a `gobierno/monitoreo.yml`.
- El verificador distingue tres escenarios (datos nuevos, después del DBA, después del
  DBA y de los pagos simulados) y separa los números de las invariantes.

### Seguridad
- Lo publicado para Looker y Drive ya no incluye legajo, nombre ni apellido.
- `.gitignore` excluye `.env`, `*.pem` y `*.key`.

## [0.10.0] - 2026-12-15

### Agregado
- `docs/estandares.md`: reglas de plataforma con fuentes.
- Ingesta incremental de pagos con marca de agua, ventana de solape y deduplicación;
  `origen_sql/simular_dia.py`.
- Frescura del origen con dbt (`dbt source freshness`), visible en el Circuito.
- Log JSON por corrida en `lakehouse/_estado/logs/`.

### Corregido
- Fechas en Parquet como UTC explícito: la frescura daba edad negativa fuera de UTC
  (decisión 0006).

## [0.9.0] - 2026-12-14

### Agregado
- DAG de Airflow manual, con una tarea por paso del pipeline y modo liviano para 8 GB.
- Registro del circuito para la página Circuito de Vigía; agentes `verificador` y
  `guardian`; skills `nuevo-proyecto` y `como-venimos`.
- Sistema de origen de mentira (SQLite), DBA imaginario que corrige en el origen y
  publicación de oro en CSV para Looker Studio.

### Eliminado
- El chat con IA dentro de Vigía (decisión 0004).

## [0.8.0] - 2026-12-11

### Agregado
- Métrica certificada "Deuda vencida por alumno" desde el glosario de Vigía (etapa 7).
- `estado.py` y `pipeline.py`; recorrido visual; histórico de oro; lista de errores
  para el DBA (clave, columna y regla, sin valores).

## [0.6.0] - 2026-12-10

### Agregado
- Estructura exportada para Vigía, reglas de plata desde Vigía y medición de calidad con
  dbt (etapas 5 y 6).

## [0.4.0] - 2026-12-09

### Agregado
- Bronce con reparación de cargas cortadas y plata con cuarentena (etapas 3 y 4);
  notas de aprendizaje.
