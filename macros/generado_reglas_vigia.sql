{# GENERADO por gobierno/generar_dbt.py desde gobierno/reglas_plata.json. NO EDITAR A MANO. #}
{# Para cambiar una regla: cambiarla en Vigía datos y correr gobierno/leer_reglas.py. #}

{% macro huella_reglas_vigia() %}5f7c0ac3d29876b92e208cecfe943f60381fd8754a7cf9a4040552f744c34bd7{% endmacro %}

{% macro reglas_vigia() %}
{{ return([
    {"vista": "plata_alumnos", "columna": "apellido", "id": "r-76d072", "tipo": "condicion", "umbral": 95, "descripcion": "Condición: apellido IS NOT NULL AND apellido <> ''", "condicion": "apellido IS NOT NULL AND apellido <> ''"},
    {"vista": "plata_alumnos", "columna": "dni", "id": "r-286775", "tipo": "formato", "umbral": 98, "descripcion": "Formato: dni", "formato": "dni"},
    {"vista": "plata_alumnos", "columna": "email", "id": "r-f82bb4", "tipo": "formato", "umbral": 98, "descripcion": "Formato: email", "formato": "email"},
    {"vista": "plata_alumnos", "columna": "fecha_ingreso", "id": "r-4c1c75", "tipo": "rango", "umbral": 99, "descripcion": "Rango: desde 1900-01-01; no puede ser una fecha futura", "min": "1900-01-01", "max": none, "sin_futuro": true, "es_fecha": true},
    {"vista": "plata_alumnos", "columna": "fecha_nacimiento", "id": "r-8c65eb", "tipo": "rango", "umbral": 99, "descripcion": "Rango: desde 1900-01-01; no puede ser una fecha futura", "min": "1900-01-01", "max": none, "sin_futuro": true, "es_fecha": true},
    {"vista": "plata_facturas", "columna": "fecha_emision", "id": "r-d1b7e7", "tipo": "rango", "umbral": 99, "descripcion": "Rango: desde 1900-01-01; no puede ser una fecha futura", "min": "1900-01-01", "max": none, "sin_futuro": true, "es_fecha": true},
    {"vista": "plata_facturas", "columna": "monto", "id": "r-2af84a", "tipo": "condicion", "umbral": 95, "descripcion": "Condición: monto > 0", "condicion": "monto > 0"},
    {"vista": "plata_facturas", "columna": "vencimiento", "id": "r-f8dcf3", "tipo": "rango", "umbral": 99, "descripcion": "Rango: desde 1900-01-01", "min": "1900-01-01", "max": none, "sin_futuro": false, "es_fecha": true},
    {"vista": "plata_pagos", "columna": "fecha", "id": "r-eb061b", "tipo": "rango", "umbral": 99, "descripcion": "Rango: desde 1900-01-01; no puede ser una fecha futura", "min": "1900-01-01", "max": none, "sin_futuro": true, "es_fecha": true},
    {"vista": "plata_pagos", "columna": "monto", "id": "r-d3e620", "tipo": "condicion", "umbral": 95, "descripcion": "Condición: monto > 0", "condicion": "monto > 0"},
]) }}
{% endmacro %}
