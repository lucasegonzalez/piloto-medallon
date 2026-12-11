{#
  Deuda vencida por alumno, tal como la definió Tesorería en el glosario de Vigía
  (ver models/oro/generado_metricas.md). Un registro por alumno validado en
  plata, tenga o no deuda.
#}
{% set m = metrica_vigia('deuda-vencida-por-alumno') %}

with saldos as ({{ saldos_vencidos() }}),
por_alumno as (
    select legajo,
           count(*) filter (where saldo > 0)            as facturas_vencidas_impagas,
           sum(saldo)                                    as deuda_vencida,
           min(vencimiento) filter (where saldo > 0)    as vencimiento_mas_antiguo
    from saldos
    group by legajo
)
select
    a.legajo, a.nombre, a.apellido, a.carrera_nombre, a.sede,
    coalesce(d.facturas_vencidas_impagas, 0)              as facturas_vencidas_impagas,
    coalesce(d.deuda_vencida, 0)                          as deuda_vencida,
    d.vencimiento_mas_antiguo,
    date_diff('day', d.vencimiento_mas_antiguo, {{ fecha_corte() }}) as dias_de_atraso,
    {{ fecha_corte() }}                                   as fecha_corte
from {{ source('plata', 'plata_alumnos') }} a
left join por_alumno d using (legajo)
