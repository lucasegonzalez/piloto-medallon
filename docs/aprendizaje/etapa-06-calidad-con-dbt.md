# Etapa 6: calidad con dbt y vuelta a Vigía datos

## Qué se hizo

En la etapa 5 las reglas fueron de Vigía al pipeline. Ahora el pipeline **mide** esas
mismas reglas con dbt y le devuelve los números a Vigía. El círculo se cierra:

```
Vigía datos ──metadatos.json──> leer_reglas.py ──> reglas_plata.json ──> plata.py (Spark)
     ▲                               │
     │                               └──> generar_dbt.py ──> macros/generado_reglas_vigia.sql
     │                                                                │
     │                                                       dbt run + dbt test
     │                                                                │
     └──── "Cargar archivo" ◄── consulta5_calidad.xlsx ◄── exportar_calidad.py
```

1. `gobierno/generar_dbt.py` convierte `reglas_plata.json` en una macro de dbt,
   `reglas_vigia()`. `leer_reglas.py` lo llama solo al terminar: un comando trae las
   reglas para Spark y para dbt.
2. `dbt run` arma dos grupos de modelos en `piloto_medallon.duckdb`:
   - **entrada** (`entrada.entrada_<tabla>`): la última carga de bronce, convertida a
     los tipos y nombres de plata, sin separar nada. Es plata + cuarentena juntas.
   - **calidad** (`calidad.calidad_*` y `calidad.consulta5_vigia`): los conteos que
     Vigía espera en su Consulta 5.
3. `dbt test` corre tres pruebas con las reglas de Vigía y las pruebas mecánicas de
   plata (claves y cruces).
4. `gobierno/exportar_calidad.py` pasa `calidad.consulta5_vigia` a Excel. En Vigía se
   carga con "Cargar archivo" y cada regla muestra su % de cumplimiento contra el
   umbral que puso el área.

## La pregunta de diseño: ¿calidad de qué?

Si dbt midiera las reglas sobre plata, daría siempre 100 %: Spark ya mandó a
cuarentena todo lo que no cumple. Ese número no le dice nada al área.

Lo que le interesa al área es **cuánto de lo que llega cumple**. Por eso se mide sobre
`entrada`, y el resultado se atribuye a la vista de plata a la que va esa tabla
(`plata_alumnos`, etc.), que es como Vigía la conoce. Y sobre plata se exige otra cosa:
que cumpla todo.

| Dónde | Qué se exige | Prueba de dbt | Si falla |
|---|---|---|---|
| plata | Cada regla de Vigía: 0 filas que fallen | `vigia_contrato_plata` | Error: frena |
| entrada | Cada regla de Vigía: % que cumple ≥ umbral del área | `vigia_umbral_entrada` | Error: frena |
| entrada vs. cuarentena | dbt y Spark cuentan las mismas fallas por regla | `vigia_reconciliacion` | Error: frena |
| plata | Claves no vacías y únicas, carrera existente | `models/fuentes.yml` | Error: frena |
| plata | DNI único, factura con alumno en plata, pago con factura en plata | `models/fuentes.yml` | Aviso: sigue |

## Conceptos

- **Prueba de contrato.** Una promesa de la capa: "plata nunca tiene un email mal
  formado". La prueba no mide cuánto: o se cumple o el pipeline frena.
- **Umbral.** El área acepta que algo del origen venga mal (por ejemplo, 98 % de emails
  válidos). Si baja de ahí, el problema no es de una fila: es del sistema de origen, y
  conviene frenar antes de oro porque faltarían demasiadas filas.
- **Reconciliación.** Spark y dbt traducen cada regla por separado (Spark en Python,
  dbt en SQL). Si las dos traducciones se separan, las fallas que ve dbt dejan de
  coincidir con las que Spark mandó a cuarentena, y la prueba lo detecta. Así se
  cuidan dos implementaciones de la misma regla sin juntarlas en una.
- **Severidad.** `error` frena; `warn` avisa y sigue. Los avisos son deuda conocida y
  documentada: no se esconden, pero tampoco paran todo.
- **Huella (hash).** La macro generada guarda el sha256 del JSON del que salió.
  `exportar_calidad.py` se niega a exportar si no coinciden: nunca se mandan a Vigía
  números de reglas viejas.
- **Fuentes externas en dbt.** dbt no copia el lakehouse: lee las tablas Delta en su
  lugar con `delta_scan` (configurado en `models/fuentes.yml` con `external_location`).

## Lo que mostró la medición

| Regla (Vigía) | Fallan en lo que llega | Cumple | Umbral |
|---|---|---|---|
| `plata_alumnos.apellido` condición | 40 de 2.020 | 98,0 % | 95 % |
| `plata_alumnos.email` formato | 40 de 2.020 | 98,0 % | 98 % (justo) |
| `plata_facturas.monto` condición `monto > 0` | 360 de 24.240 | 98,5 % | 95 % |
| las otras 7 | 0 | 100 % | 99 % / 98 % / 95 % |

- Las **40 fechas de nacimiento mal escritas** no aparecen en la regla de rango: una
  fecha que no se puede leer queda vacía y el rango no evalúa vacíos. Aparecen como
  **ilegibles** en la fila de columna (dimensión validez). Por eso la regla de rango
  cuenta 1.980 filas y no 2.020.
- **Cruces en lo que llega:** 40 alumnos con una carrera inexistente y 423 pagos de
  facturas que no existen.
- **Avisos en plata** (lo que oro va a tener que decidir en la etapa 7):
  - 1.893 facturas en plata son de los 160 alumnos que quedaron en cuarentena.
  - 321 pagos en plata son de facturas que quedaron en cuarentena (las de monto
    negativo).
  - 20 DNI repetidos (alumnos cargados dos veces).
- En Vigía, el puntaje queda alto (integridad 99 %, el resto 100 %): con errores del
  1 o 2 %, el promedio redondea arriba. **Un 98 % puede ser 423 pagos.** El número
  grande sirve para el tablero; el detalle, para actuar.

## Decisiones de diseño

| Tema | Decisión | Por qué |
|---|---|---|
| Qué se mide para Vigía | Lo que llega (entrada), atribuido a la vista de plata | En plata todo da 100 % por construcción |
| Pruebas de reglas | Tres pruebas que recorren todas las reglas | Una sola fuente (la macro generada); al agregar una regla en Vigía no hay que escribir nada |
| Traducción de reglas | Una en Spark, otra en dbt, y una prueba que las compara | Juntar las dos obliga a que Spark dependa de dbt o al revés |
| Columnas de texto original | `texto_<col>` en entrada | Para contar ilegibles: había texto, no se pudo convertir |
| Frescura | Días desde `_ingested_at` (la última carga) | Mide "días sin carga". La fecha de los datos inventados termina en 2025 y daría siempre vencido |
| Volumen | Filas que quedaron en plata | Es lo que van a ver los consumidores |
| Planilla | Excel, no CSV | Igual que la estructura (etapa 5) |
| Estadísticas de uso de dbt | Apagadas (`send_anonymous_usage_stats: false`) | No mandar nada afuera |

También quedó resuelto que cada comando de Spark ubique Java solo: `spark/entorno.py`
fija `JAVA_HOME` con el JDK de `.jdk/` si no está definido. Ya no hace falta el
`export JAVA_HOME=...` antes de cada script.

## Cómo comprobarlo

```bash
.venv/bin/dbt run      # 9 modelos: 4 de entrada (vistas) y 5 de calidad (tablas)
.venv/bin/dbt test     # esperado: PASS=18 WARN=3 ERROR=0
.venv/bin/python gobierno/exportar_calidad.py
```

`exportar_calidad.py` muestra 42 filas (25 de columna, 3 de cruce, 4 de tabla y 10
de regla), cada regla con su % contra el umbral, y el resultado de `dbt test`.

Los 3 avisos esperados:

```
WARN 1893 relationships plata_facturas.legajo -> plata_alumnos
WARN 321  relationships plata_pagos.nro_factura -> plata_facturas
WARN 20   unique plata_alumnos.dni
```

Para ver qué filas hacen fallar una prueba:
`.venv/bin/dbt test --store-failures` y después consultar la tabla con el nombre de
la prueba en el esquema `dbt_test__audit`.

### Experimentos para ver que las pruebas frenan

1. **Umbral más exigente.** En Vigía, subir el umbral de la regla de email de
   `plata_alumnos` a 99 %, guardar, y correr `leer_reglas.py`, `dbt run` y `dbt test`:
   `vigia_umbral_entrada` falla (98,0 % < 99 %). `exportar_calidad.py` la marca como
   "DEBAJO DEL UMBRAL" y, cargada en Vigía, aparece como problema en Mejoras.
   Después volver el umbral a 98 %.
2. **Reglas viejas.** Cambiar `reglas_plata.json` sin correr `generar_dbt.py`:
   `exportar_calidad.py` se niega a exportar.
3. **Traducciones distintas.** Cambiar en `macros/reglas_vigia.sql` el final del
   patrón de email de `{2,}` a `{3,}`: fallan `vigia_contrato_plata` (697 emails de
   plata no pasan) y `vigia_reconciliacion` (dbt cuenta 790, Spark 40). Volver a `{2,}`.
