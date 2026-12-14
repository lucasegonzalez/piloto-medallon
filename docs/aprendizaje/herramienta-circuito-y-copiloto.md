# Herramienta: registro del circuito, página Circuito y copiloto

## Qué se hizo

- **Registro del circuito** (`gobierno/circuito.py`): cada paso anota cuándo empieza y
  cuándo termina, con su estado, en `lakehouse/_estado/circuito.json`. Al final, la
  corrida entera se suma a `circuito-historial.jsonl`. Lo escriben `pipeline.py` y el DAG
  de Airflow, con las mismas funciones.
- **Expectativas**: al terminar `dbt test`, cada prueba queda anotada con qué revisa,
  sobre qué tabla y columna, cómo salió y cuántas filas no la cumplen (de
  `target/run_results.json` y `target/manifest.json`). Al terminar el Excel de calidad,
  se suman las reglas de Vigía con su umbral y cuánto cumplen, y la cuarentena por motivo.
- **Página Circuito en Vigía** (repo `vigia-datos`, `/circuito`): el caminito del dato
  pintado con la última corrida, el chequeo del día, las expectativas, los pasos y las
  dos clases de capas. Se actualiza sola.
- **Copiloto**: un chat en esa página que contesta con la IA de OpenCode (la gratis que
  ya está configurada), a partir del mismo resumen.
- **Ecosistema para replicar**: agentes `verificador` y `guardian` (OpenCode) y skills
  `nuevo-proyecto` y `como-venimos`.

## Por qué

Antes, para saber cómo venía el pipeline había que mirar la terminal, `estado.py`,
el Excel y Vigía por separado. Ahora hay un solo lugar que responde las tres preguntas
de un monitor de pipelines: **dónde falló, cuándo y qué expectativa no se cumple**, y
qué hacer. Es la misma idea que el gráfico de un pipeline en Databricks (las capas, las
compuertas de calidad entre capas y las expectativas), armada con herramientas libres.

## Conceptos

- **Expectativa**: una condición que los datos tienen que cumplir (una prueba de dbt o
  una regla de Vigía). Puede frenar (error) o solo avisar (warn).
- **Compuerta de calidad**: el punto entre dos capas donde se revisa antes de seguir.
  Acá hay dos: la validación de plata (nada se pierde) y `dbt test`.
- **Registro de corridas**: la historia de cada ejecución, para comparar ("ayer pasaba").
- **Frontera de los datos**: el registro lleva nombres, conteos, fechas y estados.
  Nunca valores de filas, porque lo lee Vigía. Por eso el error completo de un paso
  queda en la terminal o en el registro de Airflow, no en el circuito.
- **Copiloto sin herramientas**: el agente de OpenCode que usa Vigía tiene todo
  denegado (archivos, comandos, internet). Solo puede leer el resumen que le pasan y
  responder. Así una pregunta nunca termina cambiando nada.
- **Dos clases de capas**: las de Vigía (oro, plata y bronce de la base de la
  institución, por prefijo) y las del pipeline (la copia limpia con filas). Mismos
  nombres, dos lugares.

## Cómo comprobarlo

```bash
.venv/bin/python pipeline.py
cat lakehouse/_estado/circuito.json | head -40
```

Esperado: 10 pasos (ninguno en `fallo`), corrida en `aviso` (los 3 avisos de dbt), 44
expectativas (34 pruebas de dbt y 10 reglas de Vigía) y la cuarentena por motivo.

En Vigía (con `FARO_CIRCUITO=~/Developer/piloto-medallon/lakehouse/_estado`), en
**Control → Circuito**:

- el caminito en verde, con Compuerta 2 y Oro con triángulo (avisos);
- en el chequeo del día: 3 avisos de dbt, 1.183 errores en cuarentena y lo que falte
  cargar en Vigía.

Para ver un error: cortá el pipeline en plata (Ctrl+C) y recargá la página. Plata
aparece en rojo y el chequeo dice qué hacer.
