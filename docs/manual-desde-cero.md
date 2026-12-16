# Manual: de cero a la métrica certificada, paso por paso

Guía práctica para armar y correr el piloto **sin `pipeline.py`**, comando por comando,
sabiendo qué hace cada uno, qué tiene que salir y dónde mirar. Sirve para tres cosas:
entender lo que hace la automatización, poder explicarlo y saber qué pedirle a una IA
(y darte cuenta cuando se equivoca).

Todo se corre desde la carpeta del proyecto. Los números esperados son los de datos
recién generados, antes de que corrija el DBA imaginario.

Si algo no sale como dice acá: [`como-resolver-problemas.md`](como-resolver-problemas.md).

## 0. Qué necesitás

| Qué | Para qué | Cómo comprobar |
|---|---|---|
| Python 3.12 | Todo el pipeline | `python3.12 --version` |
| Java 17 (Temurin) | Spark | `java -version`, o un JDK descomprimido en `.jdk/` (los scripts lo encuentran solos) |
| git | Traer el código y las ramas | `git --version` |
| Node.js 20 o más | Vigía | `node --version` |
| Unos 3 GB libres | Entornos y datos | — |

## 1. Código y entorno

```bash
git clone https://github.com/lucasegonzalez/piloto-medallon.git ~/Developer/piloto-medallon
cd ~/Developer/piloto-medallon
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python spark_hello.py        # prueba de Spark: tiene que mostrar una tabla chica
```

**Concepto:** un entorno virtual (`.venv`) deja las versiones del proyecto separadas de
las del sistema. Por eso todos los comandos usan `.venv/bin/python` y no `python`.

## 2. Datos inventados y sistema de origen

```bash
.venv/bin/python generar_datos.py              # origen/*.csv + origen/errores_sembrados.json
.venv/bin/python origen_sql/crear_base.py      # origen_sql/sistema_origen.sqlite
```

Tiene que haber 5 CSV en `origen/` (carreras, alumnos, facturas, pagos y pagos_2025_12).
`errores_sembrados.json` dice cuántos errores se metieron a propósito y de qué tipo: es
contra lo que se compara la cuarentena.

**Concepto:** la base SQLite hace de "SQL de la institución". En producción es SQL Server
(ver [`camino-a-produccion.md`](camino-a-produccion.md)).

## 3. Vigía: reglas, glosario y clasificación

```bash
cd ~/Developer/vigia-datos/local
FARO_PRIVADO=~/Developer/vigia-prueba/privado FARO_BLOBS=~/Developer/vigia-prueba/blobs \
FARO_CIRCUITO=~/Developer/piloto-medallon/lakehouse/_estado PORT=4180 npm start
```

En `http://localhost:4180`:
- **Reglas** de calidad por columna de plata (por ejemplo, formato de email, monto mayor
  que 0), cada una con su umbral.
- **Glosario**: la métrica "Deuda vencida por alumno", con definición, fórmula, área
  dueña y estado "acordado".
- **Clasificación** de cada columna: público, interno, dato personal o sensible.

Después, de vuelta en el piloto:

```bash
cd ~/Developer/piloto-medallon
.venv/bin/python gobierno/leer_reglas.py           # "10 reglas -> gobierno/reglas_plata.json"
.venv/bin/python gobierno/leer_glosario.py         # la métrica y su huella
.venv/bin/python gobierno/leer_clasificacion.py    # "Modelos por rol: 12 ... publica: tablero"
```

Los tres **solo leen** la carpeta de Vigía (y se niegan a leer otra que no sea
`vigia-prueba`). Generan archivos que no se editan a mano.

## 4. Extraer y cargar bronce

```bash
.venv/bin/python origen_sql/extraer.py
.venv/bin/python spark/bronce.py
```

- `extraer.py` deja los CSV de foto completa y, si hay pagos nuevos, un
  `pagos_inc_<fecha>.csv`. La primera vez: `nuevos 0`.
- `bronce.py` revisa el **contrato** (las columnas de cada archivo) y carga a Delta.
  Tiene que decir `CARGADO` cinco veces, y ningún `RECHAZADO`.
- Si lo corrés de nuevo, dice `SALTEADO` (sha256 ya cargado): no duplica.

Cómo mirar: `.venv/bin/python recorrido.py delta` muestra las versiones de cada tabla.

## 5. Plata y la primera compuerta

```bash
.venv/bin/python spark/plata.py
.venv/bin/python spark/validar_plata.py     # "RESULTADO: todo coincide"
```

`plata.py` limpia y valida cada fila: las que cumplen van a plata y las que no, a
cuarentena con su motivo (`dq_errors`). `validar_plata.py` es la **compuerta 1**:
- bronce = plata + cuarentena (no se pierde nada);
- cada error sembrado cayó donde tenía que caer;
- ningún pago entró dos veces.

## 6. dbt: frescura, oro y la segunda compuerta

dbt necesita la clave de los seudónimos (la crea `gobierno/secreto.py` la primera vez):

```bash
export CLAVE_SEUDONIMO=$(.venv/bin/python -c "import sys; sys.path.insert(0, 'gobierno'); import secreto; print(secreto.clave())")
.venv/bin/dbt source freshness --target-path target/frescura   # PASS en pagos y facturas
.venv/bin/dbt run                                              # PASS=27
.venv/bin/dbt test                                             # PASS=33 WARN=3
```

- `dbt run` arma cuatro cosas: las vistas de entrada, la medición de calidad, oro (la
  métrica certificada) y una copia de oro por rol (`acceso_*`).
- `dbt test` es la **compuerta 2**. Los 3 avisos son esperables: registros que existen
  pero no tienen su par (por ejemplo, pagos de facturas que quedaron en cuarentena).

Cómo mirar: `.venv/bin/python recorrido.py docs` (linaje y pruebas) y
`.venv/bin/python recorrido.py tablas` (las filas de cada capa).

## 7. Devolver a Vigía y publicar

```bash
.venv/bin/python gobierno/exportar_calidad.py      # consulta5 + lista para el DBA (1183 errores)
.venv/bin/python gobierno/exportar_estructura.py   # consultas 1, 2 y 3 para Vigía
.venv/bin/python gobierno/publicar_oro.py          # publicado/*.csv del rol tablero
.venv/bin/python gobierno/revisar_seguridad.py     # "RESULTADO: sin hallazgos"
```

En Vigía, con **Cargar archivo**, subí `gobierno/exportes/consulta5_calidad.xlsx`.
Vigía nunca se conecta solo con el pipeline: es a propósito (decisión 0003).

## 8. Comprobar

```bash
.venv/bin/python estado.py
```

La línea 7 tiene que decir **CERTIFICADA**: $ 301.368.097 en 1743 de 1860 alumnos
(+ $ 25.383.467 fuera de la métrica). Si es así, hiciste a mano lo mismo que
`pipeline.py`. Desde acá, `pipeline.py` hace todo junto y deja el registro para el
Circuito de Vigía.

## 9. Lo que viene después (opcional)

| Qué | Comando | Nota |
|---|---|---|
| El DBA corrige en el origen | `.venv/bin/python dba/dba_imaginario.py --porcentaje 60` | Después, `pipeline.py` |
| Simular pagos nuevos | `.venv/bin/python origen_sql/simular_dia.py --pagos 25` | Ingesta incremental |
| Airflow (entorno aparte) | `python3.12 -m venv .venv-airflow && .venv-airflow/bin/pip install "apache-airflow==2.10.5" --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.10.5/constraints-3.12.txt` | Después: `.venv/bin/python airflow_local.py correr` (sin pantalla) |
| Revisar la documentación | `.venv/bin/python gobierno/revisar_docs.py` | Antes de pedir que se una una rama |
| Pruebas unitarias | `.venv/bin/python -m pip install -r requirements-dev.txt` y `.venv/bin/python -m pytest pruebas -q` | 35 pruebas; también las corre GitHub en cada rama |
| Estimar el costo en AWS | `.venv/bin/python gobierno/estimar_costo.py --corridas-por-dia 1 --escala 10` | Revisá antes los precios de `gobierno/costos.yml` |
| Correr en Docker | `docker build -t piloto-medallon .` y ver el encabezado del `Dockerfile` | Opcional en la Mac de 8 GB: pesa |

## Para un proyecto nuevo

Mismo orden, otros archivos. Lo que cambia por cliente:
- los datos de origen y `gobierno/contrato_origen.yml`;
- las reglas, el glosario y la clasificación (en su Vigía);
- `gobierno/politica_acceso.yml`;
- `gobierno/ontologia.yml`;
- los modelos de oro.

La skill `nuevo-proyecto` lo arma con la IA. Este manual sirve para saber qué está
haciendo.
