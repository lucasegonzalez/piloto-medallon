{# GENERADO por gobierno/leer_glosario.py desde el glosario de Vigía. NO EDITAR A MANO. #}

{% macro huella_metricas_vigia() %}acea505642a8d5f16c84fb4f41f1dc526280395f6244c7f922e1401b53284e12{% endmacro %}

{% macro metricas_vigia() %}
{{ return({
    "deuda-vencida-por-alumno": {"nombre": "Deuda vencida por alumno", "estado": "acordado", "area": "Tesorería", "referente": "Cobranzas", "custodio": "Equipo de datos", "definicion": "Saldo impago de las cuotas facturadas a un alumno cuyo vencimiento ya pasó a la fecha de corte. Saldo = monto de la factura menos lo pagado hasta la fecha de corte (cuentan los pagos parciales). Solo facturas y pagos validados en plata, de alumnos validados. Las facturas de alumnos en cuarentena y los pagos de facturas en cuarentena no entran: se informan aparte. Mientras no se resuelvan los alumnos duplicados, se cuenta por legajo.", "formula": "Por legajo: suma de máx(monto − pagado hasta el corte, 0) de sus facturas con vencimiento anterior a la fecha de corte. Fecha de corte por defecto: 31/12/2025.", "grano": "Un alumno (legajo) a una fecha de corte", "aditividad": "semi", "columnas": [["plata_facturas", "legajo"], ["plata_facturas", "monto"], ["plata_facturas", "nro_factura"], ["plata_facturas", "vencimiento"], ["plata_pagos", "fecha"], ["plata_pagos", "monto"], ["plata_pagos", "nro_factura"]]},
}) }}
{% endmacro %}

{# La métrica pedida, o un error claro si no está en el glosario. #}
{% macro metrica_vigia(id) %}
{% set m = metricas_vigia().get(id) %}
{% if m is none %}{{ exceptions.raise_compiler_error(
    'La métrica ' ~ id ~ ' no está en el glosario de Vigía: cargala y corré gobierno/leer_glosario.py') }}{% endif %}
{{ return(m) }}
{% endmacro %}
