{# Lo que llegó en la última carga de alumnos, con los tipos de plata. #}
with b as ({{ ultimo_batch('bronce_alumnos') }}),
carreras as (select nombre, carrera_id from {{ source('plata', 'plata_carreras') }})
select
    {{ texto('b.legajo') }}                                      as legajo,
    regexp_replace({{ texto('b.dni') }}, '[^0-9]', '', 'g')      as dni,
    {{ texto('b.nombre') }}                                      as nombre,
    {{ texto('b.apellido') }}                                    as apellido,
    lower({{ texto('b.email') }})                                as email,
    {{ a_fecha('b.fecha_nacimiento') }}                          as fecha_nacimiento,
    c.carrera_id                                                 as carrera_id,
    {{ texto('b.carrera') }}                                     as carrera_nombre,
    {{ texto('b.sede') }}                                        as sede,
    {{ a_fecha('b.fecha_ingreso') }}                             as fecha_ingreso,
    {{ texto('b.fecha_nacimiento') }}                            as texto_fecha_nacimiento,
    {{ texto('b.fecha_ingreso') }}                               as texto_fecha_ingreso,
    b._source_file, b._batch_id, b._ingested_at
from b
left join carreras c on c.nombre = {{ texto('b.carrera') }}
