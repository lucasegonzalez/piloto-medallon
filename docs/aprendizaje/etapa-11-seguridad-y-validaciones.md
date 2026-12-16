# Etapa 11: seguridad (quién ve qué) y validaciones en la puerta

## Qué se hizo

1. **Clasificación desde Vigía**: un paso nuevo, "Clasificación de Vigía"
   (`gobierno/leer_clasificacion.py`), lee qué columna es pública, interna, personal o
   sensible y la lleva a oro con el linaje por columna (`meta.origen` en `_oro.yml`).
2. **Política de acceso** (`gobierno/politica_acceso.yml`): tres roles.
   - **tesoreria** ve los datos personales.
   - **analistas** ven seudónimos: un código en vez del legajo, la inicial en vez del
     nombre.
   - **tablero** no ve nada personal.
3. **Una copia de oro por rol** (`acceso_tesoreria`, `acceso_analistas`, `acceso_tablero`),
   que arma dbt con `macros/acceso.sql`.
4. **Publicar oro** publica solo `acceso_tablero`. Antes de esta etapa, el CSV para
   Looker salía con legajo, nombre y apellido.
5. **Revisión de seguridad** (`gobierno/revisar_seguridad.py`), un paso nuevo que frena
   si pasa alguna de estas cosas:
   - lo publicado tiene columnas personales o emails;
   - hay credenciales o archivos de secretos versionados;
   - la clave de los seudónimos no está protegida;
   - a `.gitignore` le falta algo.

   Avisa además si hay columnas sin clasificar en Vigía.
6. **Validaciones nuevas**:
   - contrato con el origen (`gobierno/contrato_origen.yml`): bronce no carga un archivo
     con columnas distintas;
   - control de volumen en bronce;
   - aviso si la métrica salta más de un 30 %;
   - prueba de dbt de que `acceso_tablero` no tiene columnas personales.

## Por qué

- Lo que se comparte en Drive lo puede ver mucha gente: un tablero de deuda con nombre y
  apellido expone a cada alumno.
- Separar quién decide qué cosa: el área clasifica (Vigía), el equipo de datos fija la
  política (con una rama) y dbt la aplica siempre igual.
- Es mejor frenar en la puerta que romper más adelante: si el origen renombra una
  columna, se ve en bronce y no como un error raro en dbt.

## Conceptos

- **Clasificación de datos**: público, interno, dato personal, dato sensible (Ley 25.326).
- **Por defecto, cerrado**: lo que no está clasificado y parece de una persona se trata
  como personal.
- **Enmascarado vs. seudonimización**:
  - enmascarar es ocultar o recortar el dato (la inicial, el año);
  - seudonimizar es cambiarlo por un código estable con una clave secreta (se puede
    cruzar, pero no se sabe quién es).
- **Enmascarado dinámico** en los motores (SQL Server, Snowflake, Databricks) frente a
  **copias por rol** (lo que se puede hacer en DuckDB).
- **Contrato de datos**: el acuerdo de qué columnas manda el origen.

## Cómo comprobarlo

```bash
.venv/bin/python pipeline.py
head -1 publicado/oro_deuda_vencida_por_alumno.csv   # sin legajo, nombre ni apellido
.venv/bin/python -c "import duckdb; con = duckdb.connect('piloto_medallon.duckdb', read_only=True); print(con.sql('select * from acceso_analistas.oro_deuda_vencida_por_alumno limit 3'))"
.venv/bin/python gobierno/revisar_seguridad.py         # RESULTADO: sin hallazgos
```

Prueba del contrato: cambiá el encabezado `cuota_mensual` por `cuota` en
`origen/carreras.csv` y corré `spark/bronce.py`. Responde
`RECHAZADO carreras.csv ... faltan cuota_mensual; sobran cuota`. Después volvé a
correr `origen_sql/extraer.py` para restaurar el archivo.

En Vigía → Circuito, los controles aparecen en la tabla de expectativas y, si fallan,
en "Qué pasó y qué hacer" con los pasos del paso que los generó.
