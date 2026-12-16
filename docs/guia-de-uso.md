# Guía de uso: qué hago ahora

Esta guía es para el día a día: dónde estoy, qué corro y dónde miro el resultado.
Para entender **por qué** funciona así, están las notas de `docs/aprendizaje/`.

## Dos comandos para no perderse

Siempre desde la carpeta del proyecto (`~/Developer/piloto-medallon`):

| Comando | Qué hace |
|---|---|
| `.venv/bin/python estado.py` | **¿Dónde estoy?** Muestra cada paso con ✓ (al día), ✗ (viejo o falló) o · (todavía no se puede saber), los avisos de dbt, los hallazgos por decidir en Vigía y el **próximo paso** con el comando exacto. No cambia nada. |
| `.venv/bin/python pipeline.py` | **Correr todo**, en orden: reglas y glosario de Vigía → bronce → plata → validación → dbt run (calidad y oro) → dbt test → Excel de calidad → estructura para Vigía. Si un paso falla, frena ahí. Al final muestra el estado. |

Si no sabés qué hacer, corré `estado.py` y hacé lo que dice en PRÓXIMO PASO.

## Verlo en pantalla

| Comando | Qué muestra |
|---|---|
| `.venv/bin/python recorrido.py docs` | La documentación de dbt (`localhost:8081`): linaje en grafo, tablas, pruebas y la definición de la métrica |
| `.venv/bin/python recorrido.py tablas` | Las filas de todas las capas en una interfaz web (`localhost:4213`) |
| `.venv/bin/python recorrido.py delta` | Las versiones de cada tabla Delta |
| `.venv/bin/python recorrido.py vigia` | Las páginas de Vigía donde llegan los resultados |

## El circuito

```
 VOS, en Vigía                          LA MAC, con pipeline.py
 ─────────────                          ──────────────────────
 1. Definís o cambiás reglas  ───────►  2. leer_reglas.py   trae las reglas al repo
    y métricas (glosario)                  leer_glosario.py trae las métricas al repo
                                        3. bronce.py        carga los CSV tal cual
                                        4. plata.py         separa válidas y cuarentena
                                           validar_plata.py comprueba los conteos
                                        5. dbt run          mide lo que llega y calcula oro
                                           dbt test         prueba plata y el umbral
                                        6. exportar_calidad.py  arma el Excel de calidad
                                           exportar_estructura.py  consultas 1 y 2
 7. "Cargar archivo" con el Excel ◄──────┘
 8. Mirás los resultados y decidís los hallazgos (Mejoras)
    └── si cambiás una regla, se vuelve al paso 1
```

Vigía nunca ve filas: recibe solo estructura y conteos. Spark, DuckDB y dbt sí ven los
datos, porque trabajan sobre la copia del lakehouse. Por eso el hallazgo ("40 emails mal
formados") se decide en Vigía, y la lista de cuáles son va directo al DBA.

Tres cosas son siempre de una persona, a propósito: **definir las reglas**, **cargar
el Excel en Vigía** y **decidir los hallazgos**. Vigía no se conecta con el pipeline:
se pasan archivos.

## Los pasos del pipeline

Lo que corre `pipeline.py` (y Airflow, con la misma lista), en orden. "Frena": si falla, la corrida se detiene ahí. "Sigue": avisa y continúa. Qué hacer si falla cada uno: Vigía → Circuito, o `QUE_ES` en `gobierno/circuito.py`. Para hacerlo a mano, paso por paso: [`manual-desde-cero.md`](manual-desde-cero.md).

| # | Paso | Herramienta | Si falla | Qué hace |
|---|---|---|---|---|
| 1 | Reglas de Vigía | Vigía | frena | Lee las reglas de calidad que decidió el área en Vigía (solo lectura). |
| 2 | Glosario de Vigía | Vigía | frena | Lee la definición de las métricas acordadas en el glosario de Vigía. |
| 3 | Clasificación de Vigía | Python | frena | Lee de Vigía qué columna es pública, interna, personal o sensible y arma una copia de oro por rol (qué ve cada uno). |
| 4 | Extraer del origen | SQLite (origen) | frena | Saca los CSV del sistema de origen, como el export nocturno de un sistema real. Lo que corrigió el DBA entra por acá. |
| 5 | Bronce | Spark + Delta | frena | Copia tal cual lo que llegó de origen, con fecha y archivo. Nunca pisa nada. |
| 6 | Plata | Spark + Delta | frena | Revisa cada fila con las reglas: lo correcto a plata, lo que falla a cuarentena con su motivo. |
| 7 | Validación de plata | Spark | frena | Compuerta: no se perdió ninguna fila (bronce = plata + cuarentena) y la cuarentena tiene lo esperado. |
| 8 | dbt: frescura del origen | dbt + DuckDB | sigue | Frescura: mira hace cuánto entró el último dato de cada fuente en bronce y avisa si el origen dejó de mandar. |
| 9 | dbt: medir y oro | dbt + DuckDB | frena | Mide la calidad de lo que llega (entrada, calidad) y calcula la métrica certificada (oro). |
| 10 | dbt: probar | dbt + DuckDB | sigue | Compuerta: pruebas de contrato, umbrales de Vigía, conservación y reconciliación. |
| 11 | Perfil de los datos | DuckDB | sigue | Mide cada columna de lo que llegó (nulos, distintos y, si no es personal, mínimo, máximo y promedio) y avisa si cambia mucho respecto de la corrida anterior. |
| 12 | Excel de calidad | Python | frena | Arma la consulta 5 para cargar en Vigía y la lista de errores para el DBA (sin valores). |
| 13 | Estructura para Vigía | Python + DuckDB | frena | Arma las consultas 1, 2 y 3: tablas, columnas, dependencias y relaciones. |
| 14 | Publicar oro | DuckDB | frena | Si la métrica quedó certificada, deja oro, en la versión del rol tablero (sin datos personales), en CSV para el tablero (publicado/ y, si se define PUBLICAR_EN, la carpeta de Drive). Si no, no pisa lo publicado. Siempre escribe `_estado_publicacion.csv` (de cuándo es el dato y si está certificado). |
| 15 | Revisión de seguridad | Python | frena | Revisa que lo publicado no tenga datos personales ni sensibles y que el repositorio no tenga credenciales ni archivos de secretos. |
| 16 | Base de conocimiento | Python | sigue | Controla la ontología (entidades, relaciones y dominios contra los datos y las pruebas de dbt) y arma la base de conocimiento para personas y máquinas. |
| 17 | Avisos | Python | sigue | Arma borradores de mail en `comunicaciones/` solo si pasa algo que pide una acción: métrica sin certificar, salto grande o registros para revisar (por área, sin repetir). |
| 18 | Documentación de dbt | dbt | sigue | Genera la página web de dbt (linaje y pruebas) en target/docs. |

## Dónde se ve cada cosa

| Qué quiero ver | Dónde |
|---|---|
| El % de cumplimiento de cada regla | Vigía → **Catálogo de datos** → la vista (por ejemplo `plata_alumnos`) → la columna |
| El puntaje por dimensión (completitud, integridad…) | Vigía → **Avance** → "Calidad por dimensión" |
| Los problemas para decidir | Vigía → **Mejoras** |
| Quién responde por cada vista | Vigía → **Avance** → "Quién responde por qué" |
| Qué fila exacta falló y por qué regla | `gobierno/exportes/errores_para_dba.xlsx` (una fila por error: clave, columna y regla, sin el valor; es para el DBA y **no** va a Vigía) o las tablas de **cuarentena** (consulta abajo) |
| Los avisos de dbt (facturas de alumnos en cuarentena, etc.) | `estado.py` o la salida de `dbt test`. **Hoy no llegan a Vigía.** |
| Si plata coincide con los errores sembrados | Salida de `validar_plata.py` (`RESULTADO: todo coincide`) |
| La deuda vencida y si está certificada | `estado.py` (paso "Oro: métrica") o la tabla `oro.oro_metrica_deuda_vencida` |
| La deuda de cada alumno | Tabla `oro.oro_deuda_vencida_por_alumno` (`recorrido.py tablas`) |
| Qué número se informó en cada fecha | Tabla `oro.oro_historico_deuda_vencida` (una fila por corrida) |
| Las claves y relaciones entre tablas | Vigía → **Relaciones** (después de cargar `consulta3_relaciones.xlsx`) |
| La definición de la métrica | Vigía → **Glosario** → "Deuda vencida por alumno" (y `dbt docs`) |
| Lo que corrigió el DBA y lo que quedó pendiente de otras áreas | Vigía → Control → Circuito → parada **Lista al DBA**; o `estado.py` |
| Oro para el tablero (Looker Studio) | `publicado/*.csv` (y la carpeta de `PUBLICAR_EN`, por ejemplo Google Drive); cómo armarlo en `docs/tablero-looker.md` |
| Si lo publicado está certificado y de cuándo es | `publicado/_estado_publicacion.csv` (y arriba del tablero) |
| Los avisos para mandar | `comunicaciones/<fecha-hora>/LEEME.md` y un `.eml` por aviso (doble clic → borrador); destinatarios en `gobierno/destinatarios.yml` |
| El caminito con qué falló, cuándo y qué expectativa no se cumple | Vigía → **Control → Circuito** (con `FARO_CIRCUITO` apuntando a `lakehouse/_estado`). Sin Vigía: `lakehouse/_estado/circuito.json` o la skill `como-venimos` |
| Hasta dónde se trajeron los pagos (marca de agua) y si el origen sigue mandando datos | `estado.py` (líneas "Ingesta incremental" y "Frescura del origen"); Vigía → Circuito → expectativas de frescura |
| El log de cada corrida (qué paso, cuándo, cuánto tardó, cómo terminó) | `lakehouse/_estado/logs/<corrida>.jsonl` (ver `docs/estandares.md`, "Logging") |
| Qué práctica sigue cada etapa y de dónde sale | `docs/estandares.md` |
| Qué columna es personal o sensible, y qué ve cada rol | Vigía (clasificación de cada columna); `gobierno/politica_acceso.yml`; `gobierno/clasificacion.json` |
| Lo que ve cada rol | DuckDB: esquemas `acceso_tesoreria`, `acceso_analistas`, `acceso_tablero` |
| Entidades, relaciones y dominios (ontología y taxonomía) | `gobierno/ontologia.yml` (se edita) y `docs/ontologia.md` (generado, con diagrama) |
| Todo lo que el sistema sabe, para buscar o para una IA | `gobierno/exportes/conocimiento.jsonl` (un registro por cosa, con su sensibilidad) |
| Cómo resolver un problema | `docs/como-resolver-problemas.md` |
| Cómo cambia cada columna entre corridas (distribución) | `lakehouse/_estado/perfil.json` y `perfil-historial.jsonl`; Vigía → Circuito |
| Qué falta según los marcos de la industria | `docs/evaluacion-contra-marcos.md` |
| Todo lo pendiente, en un solo lugar | `docs/pendientes.md` |
| Cuánto costaría en AWS | `.venv/bin/python gobierno/estimar_costo.py` (precios en `gobierno/costos.yml`) |
| Si el código pasa las pruebas | `.venv/bin/python -m pytest pruebas -q` |
| Si lo publicado es seguro | `estado.py` (línea "Seguridad"); Vigía → Circuito → controles de "Revisión de seguridad" |
| Cada paso de una corrida en verde o rojo, con su registro | Airflow: `airflow_local.py levantar` → http://localhost:8080 → `piloto_medallon` → **Grid** (y `estado.py` dice cómo terminó la última) |

Para ver filas de la cuarentena (necesita haber corrido alguna vez
`gobierno/exportar_estructura.py`, que crea las vistas en DuckDB):

```bash
.venv/bin/python -c "
import duckdb
c = duckdb.connect('piloto_medallon.duckdb', read_only=True)
c.sql('LOAD delta')
c.sql('select dq_errors, count(*) as filas from cuarentena.cuarentena_alumnos group by all').show()
c.sql('select legajo, apellido, email, dq_errors from cuarentena.cuarentena_alumnos limit 10').show()
"
```

## Qué hago cuando…

**…el tablero muestra un dato viejo o "no certificada".**
La última corrida no certificó la métrica y por eso no se publicó nada nuevo. El motivo
está en `publicado/_estado_publicacion.csv` y en `estado.py` ("Oro: métrica"). Arreglá
eso (glosario en Vigía o la prueba de oro que falla) y corré `pipeline.py`.

**…me llegaron borradores en `comunicaciones/`.**
Abrí `LEEME.md`, revisá cada `.eml` y mandalo (o no). Si no hay carpeta nueva, no pasó
nada que pida una acción. Para que vuelva a armar un aviso ya armado, borrá
`lakehouse/_estado/avisos_enviados.json`.

**…arranco el día o vuelvo después de un tiempo.**
`estado.py`. Te dice qué quedó sin terminar.

**…cambié una regla en Vigía** (umbral, condición, una regla nueva).
`pipeline.py` y después cargá el Excel en Vigía. `estado.py` lo detecta solo: marca
las reglas, plata y dbt como viejas.

**…cambié la definición de una métrica en el glosario de Vigía.**
`pipeline.py`. Si la desmarcás como "acordada", el número se sigue calculando pero
queda **NO certificado** (lo dice `estado.py`).

**…se agregó una tabla nueva** (por ejemplo, las de oro).
Además del Excel de calidad, cargá en Vigía `consulta1_estructura.xlsx`,
`consulta2_dependencias.xlsx` y `consulta3_relaciones.xlsx` (los arma `pipeline.py` en
`gobierno/exportes/`).

**…quiero la deuda a otra fecha.**
`.venv/bin/dbt run --select oro --vars '{fecha_corte: "2025-06-30"}'`.

**…llegó un archivo nuevo a `origen/`.**
`pipeline.py`. Bronce carga solo lo nuevo (si el archivo ya se cargó, lo saltea).

**…`estado.py` muestra un ✗.**
Corré el comando de PRÓXIMO PASO. Si preferís no pensar, `pipeline.py` rehace todo.

**…`dbt test` falla.** Según la prueba:

| Prueba | Qué quiere decir | Qué hacer |
|---|---|---|
| `vigia_umbral_entrada` | Lo que llega cumple una regla menos que el umbral del área | Es un problema del origen: avisar al dueño de la vista. O revisar en Vigía si el umbral es realista. |
| `vigia_contrato_plata` | Plata tiene filas que no cumplen una regla | Spark y dbt traducen distinto esa regla: revisar `spark/plata.py` y `macros/reglas_vigia.sql` |
| `vigia_reconciliacion` | Spark y dbt cuentan distinto las fallas de una regla | Lo mismo: las dos traducciones se separaron |
| `unique`, `not_null`, `relationships` con ERROR | Una clave de plata se repite, está vacía o apunta a nada | Revisar las reglas mecánicas de `spark/plata.py` |

Para ver qué filas hacen fallar una prueba: `.venv/bin/dbt test --store-failures` y
consultar la tabla con el nombre de la prueba en el esquema `dbt_test__audit`.

**…el DBA pregunta qué filas tiene que corregir.**
Pasarle `gobierno/exportes/errores_para_dba.xlsx`: cada fila trae la clave (legajo,
número de factura o de pago), la columna y la regla que falló. Busca la fila en su base
por la clave y decide cómo corregirla en el origen. El archivo no trae el valor que vino
mal, así no mueve datos personales.

**…Vigía muestra un hallazgo en Mejoras.** Tres salidas:
- **Aprobar** si hay que hacer algo (por ejemplo, pedir al sistema de origen que no
  repita facturas). Anotá qué y quién.
- **Descartar** si no es un problema real. Ojo: descartar algo real borra la evidencia.
- **Hecho** cuando se resolvió y se comprobó con una nueva carga.

**…quiero que el DBA corrija en el origen.**
`.venv/bin/python dba/dba_imaginario.py --porcentaje 60` (o sin porcentaje, todo lo que
puede; con `--mostrar` solo dice qué haría). Después `pipeline.py`: lo corregido entra
por "Extraer del origen". La primera vez: `origen_sql/crear_base.py`. Ver
`docs/aprendizaje/etapa-09-dba-imaginario.md`.

**…quiero ver oro en Looker Studio.**
Después de `pipeline.py`, los CSV están en `publicado/`. Para que se actualicen solos:
`PUBLICAR_EN=<carpeta de Google Drive en tu Mac> .venv/bin/python pipeline.py`, una hoja
de Google Sheets que tome el CSV y Looker Studio leyendo la hoja.

**…quiero saber qué falló y qué hago.**
Si corriste `pipeline.py`, el final de la salida ya lo dice: dónde se rompió, los pasos
para arreglarlo y el comando para reintentar. En Vigía → **Control → Circuito** está lo
mismo (y avisa en la campana); con "Copiar para mi IA" lo pegás en OpenCode o donde
quieras. El registro queda en `lakehouse/_estado/circuito.json`, con `pipeline.py` o con
Airflow. Ver `docs/aprendizaje/herramienta-circuito.md`.

**…quiero correr el circuito con Airflow.**
`.venv/bin/python airflow_local.py correr` (sin pantalla, liviano). Para verlo en verde
y rojo: `airflow_local.py levantar`, http://localhost:8080, botón ▶ en `piloto_medallon`
y después Ctrl+C para apagarlo (prendido ocupa ~770 MB). Una tarea en rojo: clic en el
cuadrado → **Logs**. Ver `docs/aprendizaje/etapa-08-airflow-a-mano.md`.

**…quiero simular que entran pagos nuevos (ingesta incremental).**
`.venv/bin/python origen_sql/simular_dia.py --pagos 25` (con `--atrasados 3`, algunos con
hora anterior a la marca de agua) y después `pipeline.py`: "Extraer del origen" trae solo
los nuevos a `origen/pagos_inc_<fecha>.csv`. Ver `docs/aprendizaje/etapa-10-buenas-practicas.md`.

**…la frescura avisa que el origen está viejo.**
No llegó nada nuevo a bronce en los días que pide `models/fuentes.yml` (`freshness`). En
el piloto alcanza con `simular_dia.py` y `pipeline.py`; con una fuente real, preguntar al
DBA si el origen dejó de mandar o si la extracción no corrió.

**…validar_plata falla con pagos repetidos.**
Un mismo pago entró dos veces por la ingesta incremental (por ejemplo, alguien copió a
mano un `pagos_inc_*.csv`). Plata está bien (el repetido quedó en cuarentena), pero hay
que sacar el archivo sobrante de `origen/` y empezar de cero (abajo). Ver
`docs/estandares.md`, "Ingesta incremental".

**…"Revisión de seguridad" falla.**
No compartas `publicado/` ni la carpeta de Drive hasta arreglarlo. El mensaje dice qué
control falló: una columna personal publicada (clasificala bien en Vigía o revisá
`gobierno/politica_acceso.yml`), una credencial en el repositorio (sacala y cambiala: ya
hay que darla por expuesta) o la clave de los seudónimos con otros permisos
(`chmod 600 ~/.config/piloto-medallon/clave_seudonimo`).

**…bronce rechaza un archivo por el contrato.**
El origen mandó otras columnas. Si el cambio es correcto y acordado, actualizá
`gobierno/contrato_origen.yml` con una rama; si no, avisale al DBA.

**…quiero empezar de cero con los datos.**
Borrar `lakehouse/` y `piloto_medallon.duckdb`, y correr `generar_datos.py`,
`origen_sql/crear_base.py --rehacer` (borra también los `pagos_inc_*.csv` y la marca de
agua de la base anterior) y después `pipeline.py`. Los datos son inventados: no se
pierde nada real.

## Cada etapa nueva

Cada etapa que se agrega (oro, ML, Airflow…) suma su paso a `pipeline.py`, su control
a `estado.py` y su fila a esta guía. Airflow (etapa 8) toma solo la lista de
`pipeline.py`: no hace falta tocar el DAG.
