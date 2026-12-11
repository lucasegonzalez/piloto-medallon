{#
  El número para el tablero: la métrica a la fecha de corte, con su definición,
  su dueño y su estado en el glosario de Vigía.
#}
{% set m = metrica_vigia('deuda-vencida-por-alumno') %}

select
    '{{ m.nombre }}'                                                  as metrica,
    {{ fecha_corte() }}                                               as fecha_corte,
    sum(deuda_vencida)                                                as deuda_vencida_total,
    count(*) filter (where deuda_vencida > 0)                         as alumnos_con_deuda,
    count(*)                                                          as alumnos_validados,
    sum(facturas_vencidas_impagas)                                    as facturas_vencidas_impagas,
    (select monto from {{ ref('oro_deuda_excluida') }}
      where motivo like 'Facturas%')                                  as deuda_fuera_de_la_metrica,
    '{{ m.area }}'                                                    as area_duena,
    '{{ m.estado }}'                                                  as estado_en_glosario,
    '{{ huella_metricas_vigia() | trim }}'                            as huella_glosario
from {{ ref('oro_deuda_vencida_por_alumno') }}
