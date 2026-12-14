# Herramienta: registro del circuito y página Circuito

## Qué se hizo

- **Registro del circuito** (`gobierno/circuito.py`): cada paso anota cuándo empieza y
  cuándo termina, con su estado, en `lakehouse/_estado/circuito.json`. Al final, la
  corrida entera se suma a `circuito-historial.jsonl`. Lo escriben `pipeline.py` y el DAG
  de Airflow, con las mismas funciones.
- **Expectativas**: al terminar `dbt test`, cada prueba queda anotada con qué revisa,
  sobre qué tabla y columna, cómo salió y cuántas filas no la cumplen (de
  `target/run_results.json` y `target/manifest.json`). Al terminar el Excel de calidad,
  se suman las reglas de Vigía con su umbral y cuánto cumplen, y la cuarentena por motivo.
- **Diagnóstico sin preguntar**: si una corrida se rompe, `pipeline.py` termina diciendo
  dónde, cuándo, qué expectativas no se cumplen y los pasos para arreglarlo (cada paso
  trae su `si_falla` en `QUE_ES`).
- **Página Circuito en Vigía** (repo `vigia-datos`, `/circuito`): el caminito del dato
  pintado con la última corrida, qué pasó y qué hacer, las expectativas, los pasos y las
  dos clases de capas. Si algo se rompe, avisa en la campana de Vigía. Cada problema
  trae **"Copiar para mi IA"**: un texto listo para pegar en OpenCode, Claude o el
  asistente que uses, con todo lo necesario para empezar a arreglarlo.
- **Ecosistema para replicar**: agentes `verificador` y `guardian` (OpenCode) y skills
  `nuevo-proyecto` y `como-venimos`.

## Por qué

Antes, para saber cómo venía el pipeline había que mirar la terminal, `estado.py`,
el Excel y Vigía por separado. Ahora hay un solo lugar que responde las tres preguntas
de un monitor de pipelines: **dónde falló, cuándo y qué expectativa no se cumple**, y
qué hacer. Es la misma idea que el gráfico de un pipeline en Databricks (las capas, las
compuertas de calidad entre capas y las expectativas), armada con herramientas libres.

## Lo que se probó y se sacó: un chat con IA dentro de Vigía

Se armó un "copiloto" que respondía con la IA de OpenCode (modelos gratis), con permiso
para leer solo el código y el registro del pipeline, nunca datos, y sin poder cambiar
nada. Funcionó, pero se sacó:

- Con modelos gratis tardaba mucho (cada archivo que lee es otra vuelta al modelo).
- Los modelos gratis tienen cupo diario: cuando se agota, OpenCode reintenta sin fin.

Lo que quedó es más simple y anda siempre: el diagnóstico lo arman reglas con su
porqué, y la IA la elegís vos, afuera ("Copiar para mi IA"). Aprendizaje: una IA en el
medio tiene que sumar más de lo que cuesta esperar; si el sistema ya sabe la respuesta,
que la diga sin preguntar.

## Conceptos

- **Expectativa**: una condición que los datos tienen que cumplir (una prueba de dbt o
  una regla de Vigía). Puede frenar (error) o solo avisar (warn).
- **Compuerta de calidad**: el punto entre dos capas donde se revisa antes de seguir.
  Acá hay dos: la validación de plata (nada se pierde) y `dbt test`.
- **Registro de corridas**: la historia de cada ejecución, para comparar ("ayer pasaba").
- **Frontera de los datos**: el registro lleva nombres, conteos, fechas y estados.
  Nunca valores de filas, porque lo lee Vigía. Por eso el error completo de un paso
  queda en la terminal o en el registro de Airflow, no en el circuito.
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
**Control → Circuito**: el caminito en verde, con Compuerta 2 y Oro con triángulo
(avisos), y en "Qué pasó y qué hacer": 3 avisos de dbt, 1.183 errores en cuarentena y lo
que falte cargar en Vigía.

Para ver un error: cortá el pipeline en plata (Ctrl+C). La terminal dice dónde se
rompió y qué hacer; en Vigía, Plata aparece en rojo, la campana avisa y "Copiar para mi
IA" te deja el texto para tu asistente.
