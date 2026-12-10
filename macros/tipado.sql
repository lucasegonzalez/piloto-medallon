{#
  La misma conversión de tipos que hace spark/plata.py, escrita en SQL de DuckDB.
  Si se cambia una, cambiar la otra: tests/vigia_reconciliacion.sql avisa si
  dbt y Spark dejan de medir lo mismo.
#}

{# trim y '' -> null #}
{% macro texto(col) -%}
    nullif(trim({{ col }}), '')
{%- endmacro %}

{# Solo yyyy-mm-dd y una fecha que exista; si no, null. #}
{% macro a_fecha(col) -%}
    case when regexp_full_match({{ texto(col) }}, '\d{4}-\d{2}-\d{2}')
         then try_cast({{ texto(col) }} as date) end
{%- endmacro %}

{% macro a_decimal(col) -%}
    try_cast({{ texto(col) }} as decimal(12, 2))
{%- endmacro %}

{% macro a_entero(col) -%}
    try_cast({{ texto(col) }} as integer)
{%- endmacro %}

{# De bronce, solo el último batch de cada archivo de origen (igual que plata). #}
{% macro ultimo_batch(tabla) -%}
    select b.*
    from {{ source('bronce', tabla) }} b
    join (select _source_file, max(_ingested_at) as _ingested_at
          from {{ source('bronce', tabla) }} group by _source_file) u
      using (_source_file, _ingested_at)
{%- endmacro %}
