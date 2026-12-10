{#
  Traduce una regla de Vigía datos a SQL de DuckDB: "esta fila NO la cumple".

  Igual que Vigía y que spark/plata.py: los vacíos no fallan (eso lo mide
  completitud), salvo en las condiciones, que se evalúan tal cual las escribió
  el área (y si dan null, no cuentan como falla).

  Las reglas en sí están en macros/generado_reglas_vigia.sql, que se genera
  desde gobierno/reglas_plata.json: no se escriben a mano.
#}

{# Formatos: mismas expresiones que FORMATOS en spark/plata.py. #}
{% macro formatos_vigia() -%}
    {{ return({
        "email": {"quitar": none, "patron": "[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"},
        "dni":   {"quitar": "[\s.\-]", "patron": "\d{7,8}"},
        "cuil":  {"quitar": "[\s.\-]", "patron": "\d{11}"},
    }) }}
{%- endmacro %}

{% macro literal(v, es_fecha) -%}
    {%- if es_fecha -%}date '{{ v }}'{%- else -%}{{ v | float }}{%- endif -%}
{%- endmacro %}

{% macro falla_regla(r) -%}
    {%- set c = r.columna -%}
    {%- if r.tipo == 'rango' -%}
        {%- set es_fecha = r.es_fecha -%}
        {%- set partes = [] -%}
        {%- if r.min is defined and r.min is not none -%}{%- do partes.append(c ~ ' < ' ~ literal(r.min, es_fecha)) -%}{%- endif -%}
        {%- if r.max is defined and r.max is not none -%}{%- do partes.append(c ~ ' > ' ~ literal(r.max, es_fecha)) -%}{%- endif -%}
        {%- if r.sin_futuro and es_fecha -%}{%- do partes.append(c ~ ' > current_date') -%}{%- endif -%}
        ({{ c }} is not null and ({{ partes | join(' or ') }}))
    {%- elif r.tipo == 'formato' -%}
        {%- set f = formatos_vigia()[r.formato] -%}
        {%- set valor = "regexp_replace(" ~ c ~ ", '" ~ f.quitar ~ "', '', 'g')" if f.quitar else c -%}
        ({{ c }} is not null and not regexp_full_match({{ valor }}, '{{ f.patron }}'))
    {%- elif r.tipo == 'conjunto' -%}
        ({{ c }} is not null and trim(cast({{ c }} as varchar)) not in (
            {%- for v in r.valores -%}'{{ v | replace("'", "''") }}'{{ ', ' if not loop.last }}{%- endfor -%}))
    {%- elif r.tipo == 'condicion' -%}
        coalesce(not ({{ r.condicion }}), false)
    {%- else -%}
        {{ exceptions.raise_compiler_error("Tipo de regla desconocido: " ~ r.tipo) }}
    {%- endif -%}
{%- endmacro %}

{# Filas que cuentan para la regla: con valor, salvo las condiciones (todas). #}
{% macro evaluadas_regla(r) -%}
    {%- if r.tipo == 'condicion' -%}true{%- else -%}{{ r.columna }} is not null{%- endif -%}
{%- endmacro %}

{# Código con el que Spark marca la regla en dq_errors de cuarentena. #}
{% macro codigo_regla(r) -%}vigia:{{ r.columna }}:{{ r.tipo }}{%- endmacro %}

{# plata_alumnos -> alumnos #}
{% macro entidad(vista) -%}{{ vista | replace('plata_', '') }}{%- endmacro %}
