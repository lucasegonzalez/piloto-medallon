{#
  LINAJE ACORDADO: oro usa exactamente las columnas de plata que el área
  declaró en el glosario de Vigía para esta métrica. Si el cálculo empieza a
  usar otra columna (o el glosario deja de nombrar una), hay que acordarlo.
  Devuelve las columnas que sobran o faltan.
#}
{% set m = metrica_vigia('deuda-vencida-por-alumno') %}
{% set usadas = [
    ['plata_facturas', 'legajo'], ['plata_facturas', 'monto'],
    ['plata_facturas', 'nro_factura'], ['plata_facturas', 'vencimiento'],
    ['plata_pagos', 'fecha'], ['plata_pagos', 'monto'], ['plata_pagos', 'nro_factura'],
] %}
with usadas as (
    {% for v, c in usadas %}select '{{ v }}' as vista, '{{ c }}' as campo{% if not loop.last %} union all {% endif %}{% endfor %}
),
declaradas as (
    {% for v, c in m.columnas %}select '{{ v }}' as vista, '{{ c }}' as campo{% if not loop.last %} union all {% endif %}{% endfor %}
)
select 'usada y no declarada en el glosario' as problema, * from (select * from usadas except select * from declaradas)
union all
select 'declarada en el glosario y no usada', * from (select * from declaradas except select * from usadas)
