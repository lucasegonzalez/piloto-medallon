# Pendientes: lo que falta, en un solo lugar

Lo que se sabe que falta y se deja anotado para revisarlo después. No es una promesa de
hacerlo todo: muchas cosas exceden un piloto, pero conviene tenerlas a la vista para
saber qué contestar si alguien pregunta "¿y esto?". El detalle está en cada documento.

| Tema | Qué falta | Dónde está el detalle | Prioridad |
|---|---|---|---|
| Producción | Origen real (SQL Server, CDC), tickets en vez del DBA imaginario, grupos y permisos reales, Ley 25.326 | `camino-a-produccion.md` | Antes de tocar datos reales |
| Observabilidad | Linaje con OpenLineage; tendencia de la cuarentena; alertas por síntoma; saturación (memoria y disco) | `evaluacion-contra-marcos.md` | Media |
| Plataforma | `OPTIMIZE` y `VACUUM` de Delta con retención acordada; particionado cuando crezca | `evaluacion-contra-marcos.md` | Media |
| Calidad de dbt | dbt Project Evaluator (se prueba en la Mac: necesita `dbt deps`) | `evaluacion-contra-marcos.md` | Media |
| Datos maestros | Registro maestro de alumnos (DNI repetidos), con la Secretaría Académica | `evaluacion-contra-marcos.md` | Baja |
| IA | Capa semántica consultable (que una IA pida una métrica sin escribir SQL); el chat o RAG sobre `conocimiento.jsonl` | decisión 0009 | Después de Looker y ML |
| Orquestación | Practicar un reproceso (backfill) de una fecha pasada | — | Media |
| Oficio | Integración continua (GitHub Actions) y Docker, cuando haya un segundo ambiente o más de una persona (decisión 0010) | decisión 0010 | Con la etapa de AWS |
| Costos | Precios por región y comparación con EMR o Databricks para volúmenes grandes | `gobierno/costos.yml` | Cuando haya un cliente |
| Vigía | Paradas del Circuito para los pasos nuevos; "Actualizado a las HH:MM"; botones para abrir cada herramienta; el error de "TABLE" leído como DIF | conversación del 16/12 | Alta (chico) |
| Tablero | Los tramos de antigüedad de la deuda (30/90/180 días) están fijos en la guía de Looker: pasarlos a una definición acordada con Tesorería en el glosario de Vigía y calcularlos en oro | guardián, 16/12 | Media |
| Comunicación | Que los avisos se manden solos (cuenta del equipo) y tarjetas en una copia del kanban para el piloto | decisión 0011 | Con la etapa de AWS |
| Producto | Tablero en Looker Studio (armado: guía en `tablero-looker.md`); ML (estadística clásica desde oro); AWS con Terraform; caso nuevo con un dataset público (Home Credit) | `CHANGELOG.md` cuando se haga | En ese orden |
