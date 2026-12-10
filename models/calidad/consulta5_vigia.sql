{#
  La planilla de la Consulta 5 de Vigía datos, armada por dbt.
  gobierno/exportar_calidad.py la pasa a Excel para cargarla en Vigía con
  "Cargar archivo". Solo conteos: ningún valor de ninguna fila.
#}
select tipo, objeto, columna, referencia, clave, filas, vacios, distintos, ilegibles,
       cast(null as bigint) as huerfanos, cast(null as integer) as dias_sin_carga,
       cast(null as bigint) as fallan
from {{ ref('calidad_columnas') }}
union all
select tipo, objeto, columna, referencia, 0, filas, 0, 0, 0, huerfanos, null, null
from {{ ref('calidad_cruces') }}
union all
select tipo, objeto, columna, '', 0, filas, 0, 0, 0, null, dias_sin_carga, null
from {{ ref('calidad_tablas') }}
union all
select tipo, objeto, columna, referencia, 0, filas, 0, 0, 0, null, null, fallan
from {{ ref('calidad_reglas') }}
