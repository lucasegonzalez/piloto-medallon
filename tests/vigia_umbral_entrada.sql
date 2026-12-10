{#
  UMBRAL: de lo que llega, cumple cada regla al menos el % que pidió el área en
  Vigía. Si no, el origen viene peor de lo aceptado y el pipeline frena antes
  de oro (aunque plata esté limpia, faltarían demasiadas filas).
  Devuelve una fila por regla debajo de su umbral.
#}
select objeto, columna, referencia, umbral, filas, fallan,
       round(100 - fallan * 100.0 / filas, 1) as pct_cumple
from {{ ref('calidad_reglas') }}
where filas > 0 and round(100 - fallan * 100.0 / filas, 1) < umbral
