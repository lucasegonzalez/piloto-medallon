# Etapa 8: Airflow, el mismo circuito con cada paso a la vista

## Qué se hizo

- `dags/piloto_medallon.py`: un DAG de Airflow con una tarea por paso del
  circuito (reglas y glosario de Vigía, bronce, plata, validación, dbt run,
  dbt test, Excel de calidad, estructura, documentación) y una última tarea,
  `estado`, que muestra `estado.py`.
- Los pasos **no se escriben dos veces**: el DAG lee la lista `PASOS` de
  `pipeline.py`. Un paso nuevo en `pipeline.py` aparece solo en Airflow.
- `airflow_local.py`: lanza el Airflow de `.venv-airflow` con todo apuntando al
  proyecto (carpeta `.airflow/`, DAG en `dags/`) y en modo liviano.
- `estado.py` muestra cómo terminó la última corrida en Airflow.

## Por qué

`pipeline.py` ya corría todo en orden, pero el resultado era texto en una
terminal. Airflow es el estándar del mercado para **orquestar**: decide qué corre,
en qué orden y qué pasa si algo falla, y deja cada corrida registrada con el
estado de cada paso (verde, rojo, rosa) y su registro. Es lo que se va a mostrar en
AWS y lo que piden los avisos de trabajo de ingeniería de datos.

## Conceptos

- **DAG** (grafo dirigido sin ciclos): la receta. Qué tareas hay y cuál depende
  de cuál. Acá es una cadena: cada paso depende del anterior.
- **Tarea** y **corrida** (DAG run): cada vez que se dispara el DAG se crea una
  corrida, y dentro de ella cada tarea tiene su estado y su registro (Log).
- **Disparo manual** (`schedule=None`): el DAG no tiene horario. Se corre con el
  botón ▶ o con `airflow_local.py correr`. En la nube eso significa no pagar una
  máquina prendida esperando una hora fija.
- **Reglas de disparo** (trigger rules): cuándo arranca una tarea según cómo
  terminaron las anteriores.
  - Por defecto (`all_success`): solo si la anterior salió bien. Si plata falla,
    todo lo que sigue queda en `upstream_failed` (naranja) y no corre.
  - El Excel de calidad usa `all_done`: corre **aunque fallen las pruebas de
    dbt**, porque Vigía tiene que enterarse justamente cuando la calidad es mala.
    Pero revisa que lo anterior a dbt test haya salido bien: si falló plata, no
    hay nada nuevo que exportar y queda salteado.
  - Bronce usa `none_failed`: corre aunque los pasos de Vigía estén salteados
    (sin carpeta de Vigía se usan las reglas que ya están en `gobierno/`).
- **Sin reintentos**: un paso de datos que falla se mira, no se repite solo
  (`AirflowFailException`). Reintentar sirve para cortes de red, no para datos
  sucios.
- **Una corrida a la vez** (`max_active_runs=1`): dos corridas en paralelo se
  pisarían el lakehouse.
- **Dos entornos de Python**: Airflow vive en `.venv-airflow` y el pipeline en
  `.venv`. Cada tarea llama a los programas del `.venv`. Así las librerías de
  Airflow no chocan con las de dbt o Spark.

## Cuánta memoria usa (medido en una máquina de 8 GB)

| Modo | Comando | Memoria |
|---|---|---|
| Sin pantalla | `airflow_local.py correr` | ~850 MB en el pico, contando Spark (casi lo mismo que `pipeline.py`) |
| Con pantalla, quieta | `airflow_local.py levantar` | ~770 MB |
| Con pantalla, corriendo | ídem + ▶ | ~1,5 GB en el pico |

La pantalla prende planificador, servidor web y "triggerer". Por defecto el
servidor web abre 4 procesos; `airflow_local.py` lo deja en 1 y hace que el
planificador relea el DAG cada 2 minutos en lugar de cada 30 segundos. Uso
recomendado en la Mac: `correr` para el día a día, y la pantalla solo para mirar
(después, Ctrl+C). Las corridas hechas con `correr` también quedan registradas y
se ven en la pantalla la próxima vez que la prendas.

## Cómo comprobarlo

```bash
.venv/bin/python airflow_local.py correr      # ~1-2 min; al final, el estado.py
```

Esperado: once líneas `Marking task as SUCCESS` (diez pasos y `estado`), los
números de siempre (validación "todo coincide", dbt test `PASS=31 WARN=3`, deuda
certificada `$ 301.368.097`) y `estado.py` diciendo "Última corrida en Airflow:
…, todas las tareas bien".

Con pantalla:

```bash
.venv/bin/python airflow_local.py levantar    # dejarlo corriendo
.venv/bin/python airflow_local.py clave       # en otra terminal: usuario y clave
```

Abrir http://localhost:8080 → DAG `piloto_medallon` → ▶ **Trigger DAG** →
**Grid**: cada cuadrado es una tarea; clic en uno → **Logs** muestra lo mismo que
la terminal.

Casos que se probaron:

- Fallan las pruebas de dbt: `dbt_probar` en rojo, el Excel igual se exporta,
  `estado` en rojo con "Falló: dbt_probar".
- Falla plata: lo que sigue no corre, el Excel queda salteado, `estado` en rojo
  con "Falló: plata".
- No está la carpeta de Vigía: reglas y glosario salteados (rosa), el resto en
  verde con las reglas que ya estaban.
