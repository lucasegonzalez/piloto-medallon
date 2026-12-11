{#
  HISTORIA del número certificado: cada corrida de dbt AGREGA una fila con lo
  que dio la métrica en ese momento, sin pisar las anteriores. Así se puede
  responder "¿qué deuda informamos en noviembre?" aunque los datos cambien, y el
  tablero puede graficar la evolución.
  Ojo: `dbt run --full-refresh` la vacía. No usarlo en este modelo.
#}
{{ config(materialized='incremental') }}

select
    current_timestamp                          as medido_en,
    fecha_corte,
    deuda_vencida_total,
    alumnos_con_deuda,
    alumnos_validados,
    facturas_vencidas_impagas,
    deuda_fuera_de_la_metrica,
    estado_en_glosario,
    huella_glosario,
    '{{ huella_reglas_vigia() | trim }}'       as huella_reglas
from {{ ref('oro_metrica_deuda_vencida') }}
