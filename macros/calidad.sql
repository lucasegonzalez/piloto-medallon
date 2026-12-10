{#
  Qué se mide de cada tabla para Vigía datos (Consulta 5, solo conteos).
  Cada columna: [nombre, clave (1 si debería ser única), columna de texto
  original para contar ilegibles o none].
#}
{% macro columnas_medidas() -%}
    {{ return({
        "plata_carreras": [
            ["carrera_id", 1, "texto_carrera_id"], ["nombre", 1, none], ["facultad", 0, none],
            ["duracion_anios", 0, "texto_duracion_anios"], ["cuota_mensual", 0, "texto_cuota_mensual"],
        ],
        "plata_alumnos": [
            ["legajo", 1, none], ["dni", 1, none], ["nombre", 0, none], ["apellido", 0, none],
            ["email", 0, none], ["fecha_nacimiento", 0, "texto_fecha_nacimiento"],
            ["carrera_nombre", 0, none], ["sede", 0, none], ["fecha_ingreso", 0, "texto_fecha_ingreso"],
        ],
        "plata_facturas": [
            ["nro_factura", 1, none], ["legajo", 0, none], ["periodo", 0, none],
            ["fecha_emision", 0, "texto_fecha_emision"], ["vencimiento", 0, "texto_vencimiento"],
            ["monto", 0, "texto_monto"],
        ],
        "plata_pagos": [
            ["nro_pago", 1, none], ["nro_factura", 0, none], ["fecha", 0, "texto_fecha"],
            ["monto", 0, "texto_monto"], ["medio_pago", 0, none],
        ],
    }) }}
{%- endmacro %}

{# Columnas de la planilla de la Consulta 5, en el orden que la arma Vigía. #}
{% macro columnas_consulta5() -%}
    tipo, objeto, columna, referencia, clave, filas, vacios, distintos,
    ilegibles, huerfanos, dias_sin_carga, fallan
{%- endmacro %}
