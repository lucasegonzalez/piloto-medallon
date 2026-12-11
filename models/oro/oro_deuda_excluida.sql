{#
  Lo que la definición deja afuera, informado aparte para que no desaparezca
  (lo pidió Tesorería en el glosario de Vigía).
#}
with saldos as ({{ saldos_vencidos() }})
select 'Facturas vencidas de alumnos en cuarentena' as motivo,
       count(*) filter (where s.saldo > 0) as cantidad,
       coalesce(sum(s.saldo), 0) as monto,
       {{ fecha_corte() }} as fecha_corte
from saldos s
where s.legajo not in (select legajo from {{ source('plata', 'plata_alumnos') }})

union all

select 'Pagos de facturas en cuarentena',
       count(*),
       coalesce(sum(p.monto), 0),
       {{ fecha_corte() }}
from {{ source('plata', 'plata_pagos') }} p
where p.nro_factura not in (select nro_factura from {{ source('plata', 'plata_facturas') }})
  and p.fecha <= {{ fecha_corte() }}
