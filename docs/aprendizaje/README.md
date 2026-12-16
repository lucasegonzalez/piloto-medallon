# Aprendizaje: qué se aprende en cada etapa

Notas de estudio del piloto medallón, escritas mientras se construye. Cada archivo
explica **qué hace** una parte del pipeline, **por qué** se hizo así y **qué conceptos**
de ingeniería de datos aparecen. Los datos son 100% ficticios (UNRE).

Para el día a día (qué corro, dónde miro): [`../guia-de-uso.md`](../guia-de-uso.md).

## Índice

| Archivo | Tema |
|---|---|
| [etapa-03-bronce-cargas-cortadas.md](etapa-03-bronce-cargas-cortadas.md) | Bronce: transacciones de Delta y reparación de cargas cortadas |
| [etapa-04-plata-y-cuarentena.md](etapa-04-plata-y-cuarentena.md) | Plata: tipos seguros, reglas de calidad y patrón de cuarentena |
| [etapa-05-ciclo-con-vigia.md](etapa-05-ciclo-con-vigia.md) | Etapa 5: el ciclo de la gobernanza (Vigía datos → reglas → pipeline) |
| [etapa-06-calidad-con-dbt.md](etapa-06-calidad-con-dbt.md) | Etapa 6: dbt mide las reglas de Vigía (contrato, umbral, reconciliación) y devuelve la Consulta 5 |
| [etapa-07-oro-metrica-certificada.md](etapa-07-oro-metrica-certificada.md) | Etapa 7: oro y la métrica certificada "Deuda vencida por alumno" (glosario de Vigía → dbt) |
| [etapa-08-airflow-a-mano.md](etapa-08-airflow-a-mano.md) | Etapa 8: Airflow corre el circuito a mano, una tarea por paso, y cuánta memoria usa |
| [etapa-09-dba-imaginario.md](etapa-09-dba-imaginario.md) | Etapa 9: sistema de origen, el DBA imaginario corrige en la fuente y oro se publica para el tablero |
| [etapa-10-buenas-practicas.md](etapa-10-buenas-practicas.md) | Etapa 10: estándares de plataforma, ingesta incremental con marca de agua y solape, frescura de dbt y log por corrida |
| [etapa-13-oficio-de-software.md](etapa-13-oficio-de-software.md) | Etapa 13: pruebas unitarias, sin errores silenciosos y estimación de costos (Docker e integración continua, para más adelante) |
| [etapa-12-ontologia-y-base-de-conocimiento.md](etapa-12-ontologia-y-base-de-conocimiento.md) | Etapa 12: ontología, taxonomía de dominios, base de conocimiento para personas, máquinas y un RAG futuro; manuales para hacerlo a mano |
| [etapa-11-seguridad-y-validaciones.md](etapa-11-seguridad-y-validaciones.md) | Etapa 11: clasificación desde Vigía, enmascarado por rol, revisión de seguridad, contrato con el origen y control de volumen |
| [herramienta-circuito.md](herramienta-circuito.md) | Registro del circuito, la página Circuito de Vigía (avisos y "Copiar para mi IA") y los agentes del ecosistema |
| [herramienta-recorrido-visual.md](herramienta-recorrido-visual.md) | Ver el piloto en pantalla: documentación de dbt, tablas en DuckDB UI, versiones de Delta, Vigía |
| [herramienta-spark-ui.md](herramienta-spark-ui.md) | Interfaz web de Spark: jobs, etapas, tareas y planes |

## Convención

- Un archivo por etapa (`etapa-NN-tema.md`) o por herramienta (`herramienta-nombre.md`).
- Cada archivo tiene: qué se hizo, conceptos, decisiones de diseño y cómo comprobarlo.
- Al agregar un archivo, sumarlo a la tabla del índice.
- Nada que identifique instituciones reales: solo la universidad ficticia.
