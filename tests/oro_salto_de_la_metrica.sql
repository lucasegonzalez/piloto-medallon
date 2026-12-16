{#
  Aviso si la métrica certificada cambia más que var('salto_maximo_metrica') (30 % por
  defecto, en dbt_project.yml) de una corrida a otra.
  No quiere decir que esté mal (puede haber entrado un mes nuevo de facturas), pero un
  salto así hay que mirarlo antes de mandar el tablero. Ver docs/estandares.md.
#}
{{ config(severity='warn') }}

with h as (
    select medido_en, deuda_vencida_total,
           lag(deuda_vencida_total) over (order by medido_en) as anterior
    from {{ ref('oro_historico_deuda_vencida') }}
)
select medido_en, deuda_vencida_total, anterior,
       round(100.0 * (deuda_vencida_total - anterior) / anterior, 1) as cambio_pct
from h
where medido_en = (select max(medido_en) from h)
  and anterior > 0
  and abs(deuda_vencida_total - anterior) / anterior > {{ var('salto_maximo_metrica', 0.30) }}
