{#
  CONTRATO: plata cumple TODAS las reglas de Vigía (0 filas que fallen).
  Spark ya mandó a cuarentena lo que no cumple; si acá aparece algo, Spark y
  dbt traducen distinto una regla, o alguien escribió plata por otro camino.
  Devuelve una fila por regla que falla.
#}
{% for r in reglas_vigia() %}
select '{{ r.vista }}' as vista, '{{ r.columna }}' as columna, '{{ r.tipo }}:{{ r.id }}' as regla,
       count(*) as fallan
from {{ source('plata', r.vista) }}
where {{ falla_regla(r) }}
having count(*) > 0
{% if not loop.last %}union all{% endif %}
{% endfor %}
