{# Cuándo midió dbt por última vez y con qué reglas (lo lee estado.py). #}
select current_timestamp as medido_en, '{{ huella_reglas_vigia() | trim }}' as huella_reglas
