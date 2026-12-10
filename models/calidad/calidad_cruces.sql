{#
  Integridad de lo que llega: valores que no existen en la tabla principal.
  (Los cruces DENTRO de plata, por ejemplo pagos cuya factura quedó en
  cuarentena, los prueba dbt en models/fuentes.yml y avisan sin frenar.)
#}
select 'cruce' as tipo, 'plata_alumnos' as objeto, 'carrera_nombre' as columna,
       'plata_carreras' as referencia,
       count(*) as filas, count(*) filter (where carrera_id is null) as huerfanos
from {{ ref('entrada_alumnos') }}
where carrera_nombre is not null

union all

select 'cruce', 'plata_facturas', 'legajo', 'plata_alumnos',
       count(*), count(*) filter (where a.legajo is null)
from {{ ref('entrada_facturas') }} f
left join (select distinct legajo from {{ ref('entrada_alumnos') }}) a using (legajo)
where f.legajo is not null

union all

select 'cruce', 'plata_pagos', 'nro_factura', 'plata_facturas',
       count(*), count(*) filter (where f.nro_factura is null)
from {{ ref('entrada_pagos') }} p
left join (select distinct nro_factura from {{ ref('entrada_facturas') }}) f using (nro_factura)
where p.nro_factura is not null
