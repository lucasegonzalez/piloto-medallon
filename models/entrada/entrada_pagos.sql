{# Lo que llegó en la última carga de pagos, con los tipos de plata. #}
with b as ({{ ultimo_batch('bronce_pagos') }})
select
    {{ texto('nro_pago') }}    as nro_pago,
    {{ texto('nro_factura') }} as nro_factura,
    {{ a_fecha('fecha') }}     as fecha,
    {{ a_decimal('monto') }}   as monto,
    {{ texto('medio_pago') }}  as medio_pago,
    {{ texto('fecha') }}       as texto_fecha,
    {{ texto('monto') }}       as texto_monto,
    _source_file, _batch_id, _ingested_at
from b
