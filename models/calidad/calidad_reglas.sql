{#
  Cada regla de Vigía medida sobre lo que llega (entrada): filas evaluadas,
  cuántas no la cumplen y si se llega al umbral que fijó el área.
  Mismo criterio que Vigía: en rango, formato y valores se evalúan solo las
  filas con valor; en una condición, todas.
#}
{% for r in reglas_vigia() %}
select
    'regla' as tipo, '{{ r.vista }}' as objeto, '{{ r.columna }}' as columna,
    '{{ r.tipo }}:{{ r.id }}' as referencia,
    '{{ r.id }}' as regla_id, '{{ codigo_regla(r) }}' as codigo,
    {{ r.umbral }} as umbral,
    count(*) filter (where {{ evaluadas_regla(r) }}) as filas,
    count(*) filter (where {{ evaluadas_regla(r) }} and {{ falla_regla(r) }}) as fallan
from {{ ref('entrada_' ~ entidad(r.vista)) }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
