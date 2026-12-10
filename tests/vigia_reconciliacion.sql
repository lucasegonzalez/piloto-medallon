{#
  RECONCILIACIÓN: Spark (spark/plata.py) y dbt traducen cada regla por separado.
  Si cuentan lo mismo, las filas que dbt ve fallar en lo que llega son
  exactamente las que Spark marcó en cuarentena con el código de esa regla.
  Devuelve una fila por regla en la que no coinciden.
#}
with spark as (
    {% for vista in columnas_medidas().keys() %}
    select '{{ vista }}' as objeto, codigo, count(*) as en_cuarentena
    from (select unnest(dq_errors) as codigo
          from {{ source('cuarentena', vista | replace('plata_', 'cuarentena_')) }})
    group by codigo
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)
select r.objeto, r.referencia, r.codigo, r.fallan as segun_dbt,
       coalesce(s.en_cuarentena, 0) as segun_spark
from {{ ref('calidad_reglas') }} r
left join spark s on s.objeto = r.objeto and s.codigo = r.codigo
where r.fallan <> coalesce(s.en_cuarentena, 0)
