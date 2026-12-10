{# Volumen (filas que quedaron en plata) y frescura (días desde la última carga). #}
{% for vista in columnas_medidas().keys() %}
select 'tabla' as tipo, '{{ vista }}' as objeto, '_ingested_at' as columna,
       count(*) as filas,
       date_diff('day', cast(max(_ingested_at) as date), current_date) as dias_sin_carga
from {{ source('plata', vista) }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
