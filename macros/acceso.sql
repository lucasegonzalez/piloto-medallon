{#
  Enmascarado por rol (ver gobierno/politica_acceso.yml y docs/estandares.md, "Seguridad").

  vista_por_rol(tabla, rol) arma un select sobre oro.<tabla> que, columna por columna,
  aplica lo que la política dice para ese rol según la clasificación de Vigía:
  ver, seudonimo u ocultar. Se materializa como tabla (no como vista) para que la base
  no guarde el SQL, que lleva la clave de los seudónimos.

  DuckDB no tiene enmascarado dinámico como SQL Server (Dynamic Data Masking),
  Snowflake (masking policies) o Databricks (column masks): acá cada rol tiene su
  esquema (acceso_<rol>) y se le da acceso a ese esquema y no a oro.
#}

{% macro clasificacion_de(tabla, columna) %}
  {%- set c = clasificacion_vigia() -%}
  {%- set clave = tabla ~ '.' ~ columna | lower -%}
  {%- if clave in c -%}{{ return(c[clave]) }}{%- endif -%}
  {#- Sin clasificar: por el nombre, igual que gobierno/leer_clasificacion.py (por defecto, cerrado). -#}
  {%- set n = columna | lower -%}
  {%- for s in ['salud', 'diagnostico', 'discapacidad', 'religion', 'afiliacion', 'sindical',
                'etnia', 'origen_racial', 'orientacion_sexual', 'politica'] -%}
    {%- if s in n -%}{{ return('sensible') }}{%- endif -%}
  {%- endfor -%}
  {%- if n in ['legajo', 'dni', 'cuil', 'cuit', 'email', 'mail', 'nombre', 'apellido', 'nombre_completo',
               'telefono', 'celular', 'direccion', 'domicilio', 'fecha_nacimiento'] -%}
    {{ return('personal') }}
  {%- endif -%}
  {{ return('interno') }}
{% endmacro %}


{% macro seudonimo(columna, tipo_dato) %}
  {%- set clave = env_var('CLAVE_SEUDONIMO', '') -%}
  {%- if clave == '' and execute -%}
    {{ exceptions.raise_compiler_error(
      'Falta la clave de los seudónimos (CLAVE_SEUDONIMO). Corré dbt con pipeline.py, '
      'que la toma de gobierno/secreto.py, o exportala vos.') }}
  {%- endif -%}
  {%- set n = columna | lower -%}
  {%- set t = tipo_dato | lower -%}
  {%- if 'date' in t or 'timestamp' in t -%}
    year({{ adapter.quote(columna) }}) as {{ adapter.quote(columna ~ '_anio') }}
  {%- elif n in ['nombre', 'apellido', 'nombre_completo'] -%}
    left({{ adapter.quote(columna) }}, 1) || '.' as {{ adapter.quote(columna ~ '_inicial') }}
  {%- else -%}
    case when {{ adapter.quote(columna) }} is null then null
         else substr(sha256('{{ clave }}' || cast({{ adapter.quote(columna) }} as varchar)), 1, 16)
    end as {{ adapter.quote(columna ~ '_seudonimo') }}
  {%- endif -%}
{% endmacro %}


{% macro vista_por_rol(tabla, rol) %}
  {{ config(materialized='table') }}
  {%- set politica = politica_acceso() -%}
  {%- if rol not in politica -%}
    {{ exceptions.raise_compiler_error('El rol ' ~ rol ~ ' no está en gobierno/politica_acceso.yml') }}
  {%- endif -%}
  {%- set relacion = ref(tabla) -%}
  {%- set salida = [] -%}
  {%- if execute -%}
    {%- for c in adapter.get_columns_in_relation(relacion) -%}
      {%- set trato = politica[rol].get(clasificacion_de(tabla, c.name), 'ocultar') -%}
      {%- if trato == 'ver' -%}
        {%- do salida.append(adapter.quote(c.name)) -%}
      {%- elif trato == 'seudonimo' -%}
        {%- do salida.append(seudonimo(c.name, c.data_type)) -%}
      {%- endif -%}
    {%- endfor -%}
  {%- endif %}
select
  {{ salida | join(',\n  ') if salida else 'null as sin_columnas' }}
from {{ relacion }}
{% endmacro %}
