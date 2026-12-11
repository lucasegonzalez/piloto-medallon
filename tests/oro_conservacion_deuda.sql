{#
  CONSERVACIÓN: toda la deuda vencida de plata está en oro o en lo excluido.
  Si no cierra, oro perdió o duplicó plata en algún cruce.
  Devuelve una fila si no coincide.
#}
with saldos as ({{ saldos_vencidos() }}),
totales as (
    select (select sum(saldo) from saldos) as en_plata,
           (select sum(deuda_vencida) from {{ ref('oro_deuda_vencida_por_alumno') }}) as en_oro,
           (select monto from {{ ref('oro_deuda_excluida') }} where motivo like 'Facturas%') as excluida
)
select * from totales where en_plata <> en_oro + excluida
