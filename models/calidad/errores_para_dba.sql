{#
  LISTADO PARA EL DBA: una fila por cada error de cada fila en cuarentena, con la
  clave para encontrarla en la base de origen, la columna y la regla que falló.

  A propósito NO lleva el valor que vino mal (un email, un DNI): el DBA lo ve en su
  propia base buscando por la clave. Así el archivo no mueve datos personales.

  Esto NO va a Vigía: Vigía solo recibe conteos (Consulta 5). El hallazgo se decide
  en Vigía; este listado es para que el DBA sepa qué filas corregir en el origen.
#}
with errores as (
    {% for vista, tabla, clave in [
        ('plata_carreras', 'cuarentena_carreras', 'id'),
        ('plata_alumnos', 'cuarentena_alumnos', 'legajo'),
        ('plata_facturas', 'cuarentena_facturas', 'nro_factura'),
        ('plata_pagos', 'cuarentena_pagos', 'nro_pago'),
    ] %}
    select '{{ vista }}' as vista, '{{ clave }}' as columna_clave,
           coalesce(nullif(trim(cast({{ clave }} as varchar)), ''), '(vacía)') as valor_clave,
           unnest(dq_errors) as codigo,
           _source_file as archivo_origen, _batch_id as carga, _ingested_at as cargado_en
    from {{ source('cuarentena', tabla) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)
select
    vista,
    columna_clave,
    valor_clave,
    case
        when codigo like 'vigia:%'          then split_part(codigo, ':', 2)
        when codigo like '%_no_convertible' then replace(codigo, '_no_convertible', '')
        when codigo like '%_vacio'          then replace(codigo, '_vacio', '')
        when codigo = 'carrera_inexistente' then 'carrera'
        when codigo = 'factura_inexistente' then 'nro_factura'
        when codigo = 'duplicado_exacto'    then '(toda la fila)'
        when codigo = 'clave_repetida'      then 'nro_pago'
        else codigo
    end as columna,
    case
        when codigo like 'vigia:%'          then 'Regla de Vigía: ' || split_part(codigo, ':', 3)
        when codigo like '%_no_convertible' then 'No se puede leer (fecha o número mal escrito)'
        when codigo like '%_vacio'          then 'Vacía (es una clave obligatoria)'
        when codigo = 'carrera_inexistente' then 'La carrera no existe en carreras'
        when codigo = 'factura_inexistente' then 'La factura no existe en facturas'
        when codigo = 'duplicado_exacto'    then 'Fila repetida exacta (llegó dos veces)'
        when codigo = 'clave_repetida'      then 'El pago ya había llegado en otra carga (revisar la marca de agua)'
        else 'Otro: ' || codigo
    end as que_fallo,
    case when codigo like 'vigia:%' then 'Vigía (el área)' else 'Pipeline (mecánica)' end as quien_define_la_regla,
    codigo,
    archivo_origen,
    carga,
    cargado_en
from errores
