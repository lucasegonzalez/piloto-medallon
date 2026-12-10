{# Lo que llegó en la última carga de carreras, con los tipos de plata. #}
with b as ({{ ultimo_batch('bronce_carreras') }})
select
    {{ a_entero('id') }}             as carrera_id,
    {{ texto('nombre') }}            as nombre,
    {{ texto('facultad') }}          as facultad,
    {{ a_entero('duracion_anios') }} as duracion_anios,
    {{ a_decimal('cuota_mensual') }} as cuota_mensual,
    {{ texto('id') }}                as texto_carrera_id,
    {{ texto('duracion_anios') }}    as texto_duracion_anios,
    {{ texto('cuota_mensual') }}     as texto_cuota_mensual,
    _source_file, _batch_id, _ingested_at
from b
