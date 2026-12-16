# Evaluación del piloto contra marcos de referencia

Qué dicen los marcos reconocidos de la industria para cada etapa, cómo está el piloto y
qué falta. Sirve para saber qué mejorar con criterio (no "porque sí") y para poder
defender cada parte con una fuente. Se actualiza cuando se resuelve algo: la casilla
cambia y la mejora va al `CHANGELOG.md`.

Estado: ✅ cubierto · 🟨 en parte · ⬜ falta.

## Los marcos

| Marco | Quién lo publica | Para qué lo usamos |
|---|---|---|
| [DAMA-DMBOK](https://www.dama.org/cpages/body-of-knowledge) | DAMA International | El mapa de la gestión de datos: 11 áreas de conocimiento, con el gobierno en el centro |
| [Databricks well-architected lakehouse](https://docs.databricks.com/aws/en/lakehouse-architecture/well-architected) | Databricks | Siete pilares para una plataforma lakehouse (incluye gobierno e interoperabilidad) |
| [AWS Well-Architected, Data Analytics Lens](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/analytics-lens.html) | AWS | Buenas prácticas para cargas analíticas; seis pilares (operación, seguridad, confiabilidad, rendimiento, costo, sustentabilidad) |
| Cinco pilares de la observabilidad de datos ([Databricks](https://www.databricks.com/glossary/data-observability)) | Industria | Frescura, volumen, esquema, distribución y linaje |
| [Google SRE, monitoreo](https://sre.google/sre-book/monitoring-distributed-systems/) | Google | Alertar por síntomas, con poco ruido; las cuatro señales doradas |
| [OpenLineage](https://openlineage.io/) | Linux Foundation | Estándar abierto de linaje: Spark, Airflow y dbt emiten eventos en un mismo formato |
| [dbt Project Evaluator](https://github.com/dbt-labs/dbt-project-evaluator) | dbt Labs | Auditoría automática de buenas prácticas de dbt |
| [Diátaxis](https://diataxis.fr/), [MADR](https://adr.github.io/madr/), [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) | Comunidad | Documentación (ver `docs/README.md`) |

## Por etapa

### Ingesta

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Cargas idempotentes (reintentar no duplica) | ✅ | Huella sha256 por archivo; marca de agua con zona de aterrizaje | — |
| Incremental para tablas grandes | 🟨 | Pagos con marca de agua y solape | Captura de cambios (CDC) para modificaciones y bajas |
| Contrato con el origen (esquema) | ✅ | `contrato_origen.yml`; bronce rechaza | Versionar el contrato con fecha y acuerdo |
| Datos crudos inmutables, con historial | ✅ | Bronce append-only en Delta, time travel | Política de retención (ver Almacenamiento) |

### Almacenamiento y arquitectura

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Formatos abiertos | ✅ | Delta/Parquet, CSV, DuckDB | — |
| Capas con propósito claro | ✅ | Bronce, plata (con cuarentena) y oro; copias por rol | — |
| Mantenimiento de tablas Delta | ⬜ | — | `OPTIMIZE` (archivos chicos) y `VACUUM` con retención acordada: rendimiento y costo |
| Particionado de tablas grandes | ⬜ | Volúmenes chicos | Pagos por mes cuando crezca |
| Decisiones registradas | ✅ | `docs/decisiones/` | — |

### Transformación y calidad

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Reglas de negocio con dueño | ✅ | Vigía, por columna y con umbral | — |
| Separar lo inválido sin perderlo | ✅ | Cuarentena con motivo; conservación | — |
| Compuertas antes de publicar | ✅ | `validar_plata` y `dbt test`; métrica certificada | — |
| Pruebas de dbt con buenas prácticas | 🟨 | 36 pruebas | Correr el dbt Project Evaluator |
| Datos maestros: una sola versión de cada persona | ⬜ | Alumnos con DNI repetido quedan en cuarentena | Registro maestro de alumnos (área DMBOK: datos maestros y de referencia) |

### Seguridad y privacidad

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Clasificar los datos | ✅ | Vigía; por defecto, cerrado | Clasificar todas las columnas en Vigía |
| Mínimo privilegio por rol | 🟨 | Copias por rol; el tablero sin datos personales | Grupos reales y permisos del motor; filtro por filas |
| Secretos fuera del código | ✅ | `secreto.py`, `.gitignore`, Revisión de seguridad | Gestor de secretos en la nube |
| Auditoría de accesos | ⬜ | — | En producción (ver `camino-a-produccion.md`) |
| Derechos de las personas (Ley 25.326) | ⬜ | — | Procedimiento de supresión en todas las capas |

### Metadatos y gobierno

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Glosario con dueños | ✅ | Glosario de Vigía | — |
| Catálogo y linaje | 🟨 | Vigía (estructura, dependencias), documentación de dbt | Linaje en un estándar (OpenLineage) |
| Modelo del negocio (ontología) | ✅ | `ontologia.yml`, controlado contra los datos | — |
| Metadatos para personas y máquinas | ✅ | `conocimiento.jsonl` | — |

### Monitoreo y operación

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Frescura | ✅ | `dbt source freshness` | — |
| Volumen | 🟨 | Archivos de foto completa | Tendencia de la cuarentena y del volumen de plata |
| Esquema | ✅ | Contrato en bronce; pruebas de contrato en dbt | — |
| Distribución | ✅ | Paso "Perfil de los datos": nulos, distintos y (si no es personal) mínimo, máximo y promedio por columna; aviso si cambia mucho | Umbrales por columna, si hace falta |
| Linaje | 🟨 | dbt y Vigía | OpenLineage |
| Señales doradas: latencia, tráfico, errores, saturación | 🟨 | Duración por paso y filas (log por corrida); fallas y cuarentena | Saturación (memoria y disco) |
| Alertar por síntomas, con poco ruido | ⬜ | Hay que mirar el Circuito | Alerta (mail o Teams) cuando la métrica no queda certificada o los datos del tablero no están frescos |
| Manual de operación | ✅ | Guía de uso, `como-resolver-problemas.md`, `QUE_ES` | — |
| Integración continua e infraestructura como código | 🟨 | Pruebas unitarias locales y revisiones automáticas (documentación, seguridad) | Integración continua y Docker cuando haya un segundo ambiente (decisión 0010); Terraform en la etapa de AWS |

### Costo y eficiencia

| Qué pide | Estado | Cómo está | Qué falta |
|---|---|---|---|
| Medir antes de optimizar | ✅ | Duración por paso y tamaño por capa; `estimar_costo.py` con precios con fecha y fuente | Comparar con servicios distribuidos para volúmenes grandes |
| Presupuesto y alertas de gasto | ⬜ | — | Alerta de presupuesto de AWS (USD 5) en la etapa de AWS |

## Qué hacer, en orden

1. ~~**Distribución**~~: hecho (paso "Perfil de los datos").
2. **Mantenimiento de Delta**: `OPTIMIZE` y `VACUUM` con una retención acordada.
3. **dbt Project Evaluator**: auditoría oficial de dbt (se prueba en la Mac).
4. **Linaje con OpenLineage**: eventos en un archivo, listos para cualquier catálogo.
5. **Tendencia de la cuarentena**: aviso si sube mucho respecto de lo normal. Es la
   compuerta que queda en producción, cuando ya no hay errores sembrados.
6. **Alertas por síntoma**: cuando haya dónde mandarlas (etapa de AWS).
7. **Datos maestros de alumnos**: diseño con el área (Secretaría Académica).
