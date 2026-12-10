{# Lo que llegó en la última carga de facturas, con los tipos de plata. #}
with b as ({{ ultimo_batch('bronce_facturas') }})
select
    {{ texto('nro_factura') }}     as nro_factura,
    {{ texto('legajo') }}          as legajo,
    {{ texto('periodo') }}         as periodo,
    {{ a_fecha('fecha_emision') }} as fecha_emision,
    {{ a_fecha('vencimiento') }}   as vencimiento,
    {{ a_decimal('monto') }}       as monto,
    {{ texto('fecha_emision') }}   as texto_fecha_emision,
    {{ texto('vencimiento') }}     as texto_vencimiento,
    {{ texto('monto') }}           as texto_monto,
    _source_file, _batch_id, _ingested_at
from b
