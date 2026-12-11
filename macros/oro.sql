{# Fecha de corte de oro como literal de fecha. #}
{% macro fecha_corte() -%}
    date '{{ var("fecha_corte") }}'
{%- endmacro %}

{#
  Saldo vencido de cada factura de plata a la fecha de corte:
  máx(monto − pagado hasta el corte, 0), solo facturas con vencimiento anterior
  al corte. Es la base de "Deuda vencida por alumno" (glosario de Vigía).
  La usan los modelos de oro y la prueba de conservación.
#}
{% macro saldos_vencidos() -%}
    with pagado as (
        select nro_factura, sum(monto) as pagado
        from {{ source('plata', 'plata_pagos') }}
        where fecha <= {{ fecha_corte() }}
        group by nro_factura
    )
    select f.nro_factura, f.legajo, f.vencimiento, f.monto,
           coalesce(p.pagado, 0) as pagado,
           greatest(f.monto - coalesce(p.pagado, 0), 0) as saldo
    from {{ source('plata', 'plata_facturas') }} f
    left join pagado p using (nro_factura)
    where f.vencimiento < {{ fecha_corte() }}
{%- endmacro %}
