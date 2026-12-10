{# Por columna de lo que llega: vacíos, distintos e ilegibles (completitud, unicidad, validez). #}
{% for vista, columnas in columnas_medidas().items() %}
{% for col, clave, texto_col in columnas %}
select
    'columna' as tipo, '{{ vista }}' as objeto, '{{ col }}' as columna, '' as referencia,
    {{ clave }} as clave,
    count(*) as filas,
    count(*) - count({{ col }}) {% if texto_col %}- (count({{ texto_col }}) - count({{ col }})){% endif %} as vacios,
    count(distinct {{ col }}) as distintos,
    {% if texto_col %}count({{ texto_col }}) - count({{ col }}){% else %}0{% endif %} as ilegibles
from {{ ref('entrada_' ~ entidad(vista)) }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
{% if not loop.last %}union all{% endif %}
{% endfor %}
