# Herramienta: recorrido visual (dbt docs, DuckDB UI, Delta, Vigía)

## Qué se hizo

`recorrido.py` abre en pantalla cada parte del piloto, para verlo funcionar y no
solo leer la terminal. No cambia ningún dato.

| Comando | Qué abre | Qué se aprende mirándolo |
|---|---|---|
| `.venv/bin/python recorrido.py docs` | La documentación de dbt en `http://localhost:8081` | El **linaje** como grafo (bronce → plata → entrada → calidad → oro), cada tabla con sus columnas y pruebas, y la definición de la métrica tal como está en el glosario de Vigía |
| `.venv/bin/python recorrido.py tablas` | La interfaz web de DuckDB en `http://localhost:4213` | Las filas de **todas las capas**: lo que llegó (bronce), lo limpio (plata), lo apartado con su motivo (cuarentena), lo medido (calidad) y las métricas (oro) |
| `.venv/bin/python recorrido.py delta` | La terminal | Las **versiones** de cada tabla Delta: bronce suma una versión por carga (Append), plata se rearma (Overwrite) pero guarda las anteriores |
| `.venv/bin/python recorrido.py vigia` | Vigía en `http://localhost:4180` | Dónde llega cada resultado: Avance, Catálogo de datos, Glosario, Linaje, Relaciones, Mejoras |

## Conceptos

- **Documentación generada.** dbt arma la documentación a partir del propio código
  y de las descripciones en los `.yml`: no se escribe aparte, así que no queda vieja.
- **Linaje de dbt y linaje de Vigía.** Muestran lo mismo desde dos lados: dbt, el
  linaje que ejecuta (para quien mantiene el pipeline); Vigía, el linaje que se
  gobierna (para el área y el DBA, con dueños y tableros).
- **Delta por dentro.** Una tabla Delta es una carpeta: archivos Parquet con los datos
  y un registro (`_delta_log/`) donde cada archivo es una versión. Por eso se puede
  volver a una versión anterior ("viaje en el tiempo") y una carga cortada no deja
  la tabla a medias.
- **Historia del número.** `oro.oro_historico_deuda_vencida` agrega una fila en cada
  corrida: qué dio la métrica, con qué definición y con qué reglas. Es lo que permite
  responder "¿qué informamos en noviembre?".

## También en esta etapa

- **Consulta 3 para Vigía** (`consulta3_relaciones.xlsx`): las claves y relaciones,
  sacadas de las pruebas de dbt (una prueba `unique` que frena = clave; una
  `relationships` = relación). En SQL Server la consulta 3 lee las restricciones de la
  base; acá lo que garantiza las claves son las pruebas.
- `pipeline.py` suma el paso "Documentación de dbt".

## Cómo comprobarlo

```bash
.venv/bin/python pipeline.py
.venv/bin/python recorrido.py docs     # Ctrl+C para cerrar
.venv/bin/python recorrido.py tablas   # Enter para cerrar
.venv/bin/python recorrido.py delta
```

En la interfaz de DuckDB, `select * from piloto.oro.oro_historico_deuda_vencida` tiene una
fila por cada vez que corrió `dbt run`.
